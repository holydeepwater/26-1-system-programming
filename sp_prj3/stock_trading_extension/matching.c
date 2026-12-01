
#include "matching.h"
#include "transaction.h"

#include <stdio.h>
#include <string.h>
#include <limits.h>
#include <stdarg.h>
#include <stdlib.h>


static int is_open(const Order *order)
{
    return order != NULL &&
           order->remaining > 0 &&
           (order->status == ORDER_OPEN ||
            order->status == ORDER_PARTIAL);
}


static const char *status_name(OrderStatus status)
{
    switch (status) {
        case ORDER_OPEN:
            return "OPEN";

        case ORDER_PARTIAL:
            return "PARTIAL";

        case ORDER_FILLED:
            return "FILLED";

        case ORDER_CANCELLED:
            return "CANCELLED";

        default:
            return "UNKNOWN";
    }
}


// 응답 버퍼에 안전하게 문자열 추가
static int append_response(
    char *res,
    size_t size,
    const char *format,
    ...)
{
    size_t used = strlen(res);

    if (used >= size - 1)
        return 0;

    va_list args;

    va_start(args, format);

    int written = vsnprintf(
        res + used,
        size - used,
        format,
        args
    );

    va_end(args);

    return written >= 0 &&
           (size_t)written < size - used;
}

static int execute_trade(
    Order *buy,
    Order *sell,
    int quantity,
    int price,
    int *log_warning)
{
    Account *buyer = find_account(buy->username);
    Account *seller = find_account(sell->username);

    if (buyer == NULL ||
        seller == NULL ||
        buyer == seller ||
        quantity <= 0 ||
        !is_open(buy) ||
        !is_open(sell) ||
        buy->stock_id != sell->stock_id ||
        quantity > buy->remaining ||
        quantity > sell->remaining ||
        price > buy->price ||
        price < sell->price)
        return 0;

    // 계좌 Lock 획득 순서 통일
    Account *first;
    Account *second;

    if (strcmp(buyer->username,
               seller->username) < 0) {

        first = buyer;
        second = seller;
    }
    else {
        first = seller;
        second = buyer;
    }

    pthread_mutex_lock(&first->lock);
    pthread_mutex_lock(&second->lock);

    int success = 0;

    long long amount =
        (long long)quantity * price;

    long long reserved_amount =
        (long long)quantity * buy->price;

    Holding *bh =
        find_holding(buyer, buy->stock_id);

    Holding *sh =
        find_holding(seller, sell->stock_id);

    // 매수자 및 매도자 자산 검증
    if (buyer->cash < amount ||
        buyer->reserved_cash < reserved_amount ||
        sh == NULL ||
        sh->quantity < quantity ||
        sh->reserved_quantity < quantity)
        goto done;

    // 매도자 예수금 범위 검증
    if (amount > LLONG_MAX - seller->cash)
        goto done;

    // 매수자 보유 종목 한도 검증
    if (bh == NULL &&
        buyer->holding_count >= MAX_HOLDINGS)
        goto done;

    // 보유 수량 및 원가 범위 검증
    if (bh != NULL &&
        (quantity > INT_MAX - bh->quantity ||
         amount > LLONG_MAX - bh->cost_basis))
        goto done;

    // 매도 주식의 매입원가 계산
    long long sold_cost = (long long)(
        (__int128)sh->cost_basis * quantity
        / sh->quantity
    );

    long long profit = amount - sold_cost;

    __int128 new_pnl =
        (__int128)seller->realized_pnl + profit;

    if (new_pnl > LLONG_MAX ||
        new_pnl < LLONG_MIN)
        goto done;

    // 신규 보유 종목 생성
    if (bh == NULL) {

        bh = &buyer->holdings[
            buyer->holding_count++
        ];

        memset(bh, 0, sizeof(Holding));

        bh->stock_id = buy->stock_id;
    }

    // 매수자 자산 갱신
    buyer->cash -= amount;

    buyer->reserved_cash -= reserved_amount;

    bh->quantity += quantity;
    bh->cost_basis += amount;

    // 매도자 자산 갱신
    seller->cash += amount;

    seller->realized_pnl = (long long)new_pnl;

    sh->quantity -= quantity;
    sh->reserved_quantity -= quantity;
    sh->cost_basis -= sold_cost;

    if (sh->quantity == 0)
        sh->cost_basis = 0;

    // 양측 주문 잔량 및 상태 갱신
    fill_order(buy, quantity);
    fill_order(sell, quantity);

    // 매수 체결 이력
    if (!log_transaction(
            buyer->username,
            "BUY",
            buy->stock_id,
            quantity,
            price,
            0,
            buyer->cash)) {

        *log_warning = 1;
    }

    // 매도 체결 이력
    if (!log_transaction(
            seller->username,
            "SELL",
            sell->stock_id,
            quantity,
            price,
            profit,
            seller->cash)) {

        *log_warning = 1;
    }

    success = 1;

done:
    pthread_mutex_unlock(&second->lock);
    pthread_mutex_unlock(&first->lock);

    return success;
}

int cancel_limit_order(
    Account *account,
    long long order_id)
{
    if (account == NULL)
        return 0;

    Order *order = find_order(order_id);

    if (!is_open(order))
        return 0;

    if (strcmp(order->username,
               account->username) != 0)
        return 0;

    // 미체결 잔량에 해당하는 자산 반환
    int released;

    if (order->side == ORDER_BUY) {

        long long amount =
            (long long)order->remaining *
            order->price;

        released = release_cash(account, amount);
    }
    else {
        released = release_stock(
            account,
            order->stock_id,
            order->remaining
        );
    }

    if (!released)
        return 0;

    return cancel_order(
        order_id,
        account->username
    );
}

void submit_limit_order(
    Account *account,
    int stock_id,
    OrderSide side,
    int quantity,
    int price,
    char *res,
    size_t res_size)
{
    if (account == NULL ||
        stock_id <= 0 ||
        quantity <= 0 ||
        price <= 0 ||
        (side != ORDER_BUY &&
         side != ORDER_SELL)) {

        snprintf(res, res_size,
                 "[ERROR] Invalid order\n");

        return;
    }

    long long required_cash =
        (long long)quantity * price;

    int reserved;

    // 주문에 필요한 자산 동결
    if (side == ORDER_BUY) {

        reserved = reserve_cash(
            account,
            required_cash
        );
    }
    else {
        reserved = reserve_stock(
            account,
            stock_id,
            quantity
        );
    }

    if (!reserved) {

        snprintf(res, res_size,
                 "[ERROR] Insufficient available assets\n");

        return;
    }

    // 신규 주문 생성
    Order *incoming = add_order(
        account->username,
        stock_id,
        side,
        quantity,
        price
    );

    // 주문 등록 실패 시 동결 자산 반환
    if (incoming == NULL) {

        if (side == ORDER_BUY)
            release_cash(account, required_cash);
        else
            release_stock(
                account,
                stock_id,
                quantity
            );

        snprintf(res, res_size,
                 "[ERROR] Order registration failed\n");

        return;
    }

    int filled = 0;
    int log_warning = 0;
    int settlement_failed = 0;

    long long total_amount = 0;

    // 체결 가능한 주문이 존재하는 동안 반복
    while (incoming->remaining > 0) {

        Order *matched =
            find_best_match(incoming);

        if (matched == NULL)
            break;

        int trade_qty =
            incoming->remaining < matched->remaining
            ? incoming->remaining
            : matched->remaining;

        // 기존 상대 주문의 가격으로 체결
        int trade_price = matched->price;

        Order *buy;
        Order *sell;

        if (incoming->side == ORDER_BUY) {
            buy = incoming;
            sell = matched;
        }
        else {
            buy = matched;
            sell = incoming;
        }

        if (!execute_trade(
                buy,
                sell,
                trade_qty,
                trade_price,
                &log_warning)) {

            settlement_failed = 1;

            // 체결 불가능한 신규 주문의 잔량 취소
            cancel_limit_order(
                account,
                incoming->order_id
            );

            break;
        }

        filled += trade_qty;

        total_amount +=
            (long long)trade_qty * trade_price;
    }

    // 최종 주문 처리 결과
    snprintf(res, res_size,
        "[order] accepted\n"
        "Order ID: %lld\n"
        "Filled: %d\n"
        "Remaining: %d\n"
        "Status: %s\n"
        "Trade Amount: %lld\n",
        incoming->order_id,
        filled,
        incoming->remaining,
        status_name(incoming->status),
        total_amount
    );

    if (filled > 0) {

        append_response(res, res_size,
            "Average Fill Price: %.2Lf\n",
            (long double)total_amount / filled);
    }

    if (settlement_failed) {

        append_response(res, res_size,
            "[WARNING] Settlement failed\n");
    }

    if (log_warning) {

        append_response(res, res_size,
            "[WARNING] Transaction log failed\n");
    }
}

static int compare_orders(
    const void *a,
    const void *b)
{
    const Order *x = *(Order *const *)a;
    const Order *y = *(Order *const *)b;

    if (x->price != y->price) {

        if (x->side == ORDER_BUY)
            return x->price > y->price ? -1 : 1;

        return x->price < y->price ? -1 : 1;
    }

    if (x->order_id < y->order_id)
        return -1;

    if (x->order_id > y->order_id)
        return 1;

    return 0;
}

void show_orderbook(
    int stock_id,
    char *res,
    size_t res_size)
{
    Order *bids[MAX_ORDERS];
    Order *asks[MAX_ORDERS];

    int bid_count = 0;
    int ask_count = 0;

    snprintf(res, res_size,
             "--- Order Book: Stock %d ---\n",
             stock_id);

    for (int i = 0; i < get_order_count(); i++) {

        Order *order = get_order_at(i);

        if (!is_open(order) ||
            order->stock_id != stock_id)
            continue;

        if (order->side == ORDER_BUY)
            bids[bid_count++] = order;
        else
            asks[ask_count++] = order;
    }

    qsort(bids, bid_count,
          sizeof(Order *), compare_orders);

    qsort(asks, ask_count,
          sizeof(Order *), compare_orders);

    append_response(res, res_size,
                    "\n--- ASKS ---\n");

    if (ask_count == 0)
        append_response(res, res_size,
                        "No sell orders.\n");

    for (int i = 0; i < ask_count; i++) {

        if (!append_response(
                res, res_size,
                "#%lld | Price: %d | Qty: %d\n",
                asks[i]->order_id,
                asks[i]->price,
                asks[i]->remaining))
            return;
    }

    append_response(res, res_size,
                    "\n--- BIDS ---\n");

    if (bid_count == 0)
        append_response(res, res_size,
                        "No buy orders.\n");

    for (int i = 0; i < bid_count; i++) {

        if (!append_response(
                res, res_size,
                "#%lld | Price: %d | Qty: %d\n",
                bids[i]->order_id,
                bids[i]->price,
                bids[i]->remaining))
            return;
    }
}

void show_user_orders(
    const char *username,
    char *res,
    size_t res_size)
{
    snprintf(res, res_size,
             "--- My Orders ---\n");

    int count = 0;

    for (int i = 0; i < get_order_count(); i++) {

        Order *order = get_order_at(i);

        if (order == NULL ||
            strcmp(order->username,
                   username) != 0)
            continue;

        if (!append_response(
            res, res_size,
            "#%lld | %s | Stock: %d\n"
            "Price: %d | Quantity: %d\n"
            "Filled: %d | Remaining: %d\n"
            "Status: %s\n\n",
            order->order_id,
            order->side == ORDER_BUY
                ? "BUY" : "SELL",
            order->stock_id,
            order->price,
            order->quantity,
            order->quantity - order->remaining,
            order->remaining,
            status_name(order->status)))
            return;

        count++;
    }

    if (count == 0)
        append_response(res, res_size,
                        "No orders.\n");
}

int restore_order_reservations(void)
{
    for (int i = 0; i < get_order_count(); i++) {

        Order *order = get_order_at(i);

        if (order == NULL)
            return 0;

        Account *account =
            find_account(order->username);

        if (account == NULL)
            return 0;

        // 체결 완료 및 취소 주문은 제외
        if (!is_open(order))
            continue;

        if (order->side == ORDER_BUY) {

            long long amount =
                (long long)order->remaining *
                order->price;

            if (!reserve_cash(account, amount))
                return 0;
        }
        else {

            if (!reserve_stock(
                    account,
                    order->stock_id,
                    order->remaining))
                return 0;
        }
    }

    return 1;
}

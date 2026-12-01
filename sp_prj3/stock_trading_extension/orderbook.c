
#include "orderbook.h"
#include <string.h>
#include <limits.h>

static Order orders[MAX_ORDERS];
static int order_count = 0;

static long long next_order_id = 1;


// 활성 주문 여부 확인
static int is_active(const Order *order)
{
    return order != NULL &&
           order->remaining > 0 &&
           (order->status == ORDER_OPEN ||
            order->status == ORDER_PARTIAL);
}


// 신규 주문 등록
Order *add_order(
    const char *username,
    int stock_id,
    OrderSide side,
    int quantity,
    int price)
{
    if (username == NULL ||
        strlen(username) == 0 ||
        strlen(username) >= MAX_USERNAME)
        return NULL;

    if (stock_id <= 0 ||
        quantity <= 0 ||
        price <= 0)
        return NULL;

    if (side != ORDER_BUY &&
        side != ORDER_SELL)
        return NULL;

    if (order_count >= MAX_ORDERS ||
        next_order_id == LLONG_MAX)
        return NULL;

    Order *order = &orders[order_count++];

    memset(order, 0, sizeof(Order));

    order->order_id = next_order_id++;

    strcpy(order->username, username);

    order->stock_id = stock_id;
    order->side = side;

    order->price = price;
    order->quantity = quantity;
    order->remaining = quantity;

    order->status = ORDER_OPEN;

    return order;
}


// 주문 번호로 검색
Order *find_order(long long order_id)
{
    for (int i = 0; i < order_count; i++) {

        if (orders[i].order_id == order_id)
            return &orders[i];
    }

    return NULL;
}


// 가격 및 시간 우선순위 비교
static int is_better(
    const Order *candidate,
    const Order *best)
{
    if (best == NULL)
        return 1;

    if (candidate->price != best->price) {

        // 매수 주문: 높은 가격 우선
        if (candidate->side == ORDER_BUY)
            return candidate->price > best->price;

        // 매도 주문: 낮은 가격 우선
        return candidate->price < best->price;
    }

    // 동일 가격: 먼저 접수된 주문 우선
    return candidate->order_id < best->order_id;
}


// 체결 가능한 최우선 상대 주문 검색
Order *find_best_match(const Order *incoming)
{
    if (!is_active(incoming))
        return NULL;

    Order *best = NULL;

    for (int i = 0; i < order_count; i++) {

        Order *candidate = &orders[i];

        if (!is_active(candidate))
            continue;

        if (candidate->stock_id !=
            incoming->stock_id)
            continue;

        // 반대 방향 주문만 거래 가능
        if (candidate->side == incoming->side)
            continue;

        // 자기 계좌와 거래 방지
        if (strcmp(candidate->username,
                   incoming->username) == 0)
            continue;

        // 매수 지정가보다 매도 가격이 높으면
        // 체결 불가능
        if (incoming->side == ORDER_BUY &&
            incoming->price < candidate->price)
            continue;

        // 매도 지정가보다 매수 가격이 낮으면
        // 체결 불가능
        if (incoming->side == ORDER_SELL &&
            incoming->price > candidate->price)
            continue;

        if (is_better(candidate, best))
            best = candidate;
    }

    return best;
}


// 주문 체결 수량 반영
int fill_order(Order *order, int quantity)
{
    if (!is_active(order) ||
        quantity <= 0 ||
        quantity > order->remaining)
        return 0;

    order->remaining -= quantity;

    if (order->remaining == 0)
        order->status = ORDER_FILLED;
    else
        order->status = ORDER_PARTIAL;

    return 1;
}


// 주문 취소
int cancel_order(long long order_id,
                 const char *username)
{
    Order *order = find_order(order_id);

    if (!is_active(order) || username == NULL)
        return 0;

    // 주문 소유자만 취소 가능
    if (strcmp(order->username, username) != 0)
        return 0;

    order->status = ORDER_CANCELLED;

    return 1;
}

int get_order_count(void){
    return order_count;
}

Order *get_order_at(int index){
    if (index < 0 || index >= order_count)
        return NULL;

    return &orders[index];
}

int save_orders(FILE *fp)
{
    fprintf(fp, "ORDERS_V1\n");

    for (int i = 0; i < order_count; i++) {

        Order *o = &orders[i];

        fprintf(fp,
            "%lld %s %d %d %d %d %d %d\n",
            o->order_id,
            o->username,
            o->stock_id,
            (int)o->side,
            o->price,
            o->quantity,
            o->remaining,
            (int)o->status);
    }

    fprintf(fp, "END_ORDERS\n");

    return ferror(fp) ? 0 : 1;
}

int load_orders(FILE *fp)
{
    char token[64];

    int result = fscanf(fp, "%63s", token);

    // 이전 버전 저장 파일과의 호환성 유지
    if (result == EOF)
        return feof(fp) && !ferror(fp);

    if (result != 1 ||
        strcmp(token, "ORDERS_V1") != 0)
        return 0;

    while (fscanf(fp, "%63s", token) == 1) {

        if (strcmp(token, "END_ORDERS") == 0)
            return 1;

        long long id;
        char username[MAX_USERNAME];

        int stock_id, side, price;
        int quantity, remaining, status;
        char extra;

        if (sscanf(token, "%lld%c",
                   &id, &extra) != 1)
            return 0;

        if (fscanf(fp,
                "%31s %d %d %d %d %d %d",
                username,
                &stock_id,
                &side,
                &price,
                &quantity,
                &remaining,
                &status) != 7)
            return 0;

        // 주문 번호 및 기본 데이터 검증
        if (id != next_order_id ||
            id == LLONG_MAX ||
            stock_id <= 0 ||
            price <= 0 ||
            quantity <= 0 ||
            remaining < 0 ||
            remaining > quantity)
            return 0;

        if (side != ORDER_BUY &&
            side != ORDER_SELL)
            return 0;

        if (status < ORDER_OPEN ||
            status > ORDER_CANCELLED)
            return 0;

        // 주문 상태와 잔량의 일관성 검증
        if (status == ORDER_OPEN &&
            remaining != quantity)
            return 0;

        if (status == ORDER_PARTIAL &&
            (remaining <= 0 ||
             remaining >= quantity))
            return 0;

        if (status == ORDER_FILLED &&
            remaining != 0)
            return 0;

        if (status == ORDER_CANCELLED &&
            remaining <= 0)
            return 0;

        Order *order = add_order(
            username,
            stock_id,
            (OrderSide)side,
            quantity,
            price
        );

        if (order == NULL)
            return 0;

        order->remaining = remaining;
        order->status = (OrderStatus)status;
    }

    return 0;
}

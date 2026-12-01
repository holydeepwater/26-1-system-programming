
#include "orderbook.h"

#include <stdio.h>
#include <assert.h>

int main(void)
{
    Order *sell1 = add_order(
        "seller1", 1, ORDER_SELL, 20, 1020
    );

    Order *sell2 = add_order(
        "seller2", 1, ORDER_SELL, 10, 1000
    );

    Order *sell3 = add_order(
        "seller3", 1, ORDER_SELL, 15, 1000
    );

    Order *buy = add_order(
        "buyer1", 1, ORDER_BUY, 35, 1020
    );

    assert(sell1 && sell2 && sell3 && buy);

    printf("[PASS] Order registration\n");


    // 가격 우선 및 시간 우선 검증
    Order *best = find_best_match(buy);

    assert(best == sell2);

    printf("[PASS] Price-time priority\n");


    // 첫 번째 주문 체결
    assert(fill_order(sell2, 10));
    assert(fill_order(buy, 10));

    assert(sell2->status == ORDER_FILLED);
    assert(buy->remaining == 25);

    printf("[PASS] Full fill\n");


    // 두 번째 주문 체결
    best = find_best_match(buy);

    assert(best == sell3);

    assert(fill_order(sell3, 15));
    assert(fill_order(buy, 15));

    assert(buy->remaining == 10);

    printf("[PASS] Time priority\n");


    // 마지막 주문 부분 체결
    best = find_best_match(buy);

    assert(best == sell1);

    assert(fill_order(sell1, 10));
    assert(fill_order(buy, 10));

    assert(sell1->remaining == 10);
    assert(sell1->status == ORDER_PARTIAL);

    assert(buy->status == ORDER_FILLED);

    printf("[PASS] Partial fill\n");


    // 체결 완료 주문 재체결 방지
    assert(!fill_order(buy, 1));

    printf("[PASS] Overfill prevention\n");


    // 다른 사용자 주문 취소 방지
    assert(!cancel_order(
        sell1->order_id, "buyer1"
    ));

    printf("[PASS] Order ownership\n");


    // 미체결 잔량 취소
    assert(cancel_order(
        sell1->order_id, "seller1"
    ));

    assert(sell1->status == ORDER_CANCELLED);

    printf("[PASS] Order cancellation\n");


    // 취소된 주문 재체결 방지
    assert(!fill_order(sell1, 1));

    printf("[PASS] Cancelled order protection\n");


    // 체결 가능한 가격이 없는 경우
    Order *sell4 = add_order(
        "seller4", 1, ORDER_SELL, 5, 1200
    );

    Order *buy2 = add_order(
        "buyer2", 1, ORDER_BUY, 5, 1000
    );

    assert(sell4 && buy2);
    assert(find_best_match(buy2) == NULL);

    printf("[PASS] Price constraint\n");


    // 잘못된 주문 거부
    assert(add_order(
        "buyer3", 1, ORDER_BUY, -5, 1000
    ) == NULL);

    printf("[PASS] Invalid order rejection\n");


    printf("\nAll orderbook tests passed.\n");

    return 0;
}

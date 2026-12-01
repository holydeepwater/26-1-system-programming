
#ifndef MATCHING_H
#define MATCHING_H

#include "account.h"
#include "orderbook.h"
#include <stddef.h>

// 지정가 주문 접수 및 체결
void submit_limit_order(
    Account *account,
    int stock_id,
    OrderSide side,
    int quantity,
    int price,
    char *res,
    size_t res_size
);

// 주문 취소 및 동결 자산 반환
int cancel_limit_order(
    Account *account,
    long long order_id
);

// 종목별 호가창 조회
void show_orderbook(
    int stock_id,
    char *res,
    size_t res_size
);

// 사용자별 주문 조회
void show_user_orders(
    const char *username,
    char *res,
    size_t res_size
);

int restore_order_reservations(void);

#endif
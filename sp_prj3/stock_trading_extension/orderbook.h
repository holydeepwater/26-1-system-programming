#include <stdio.h>

#ifndef ORDERBOOK_H
#define ORDERBOOK_H

#include "account.h"

#define MAX_ORDERS 10000

typedef enum {
    ORDER_BUY,
    ORDER_SELL
} OrderSide;

typedef enum {
    ORDER_OPEN,
    ORDER_PARTIAL,
    ORDER_FILLED,
    ORDER_CANCELLED
} OrderStatus;

typedef struct {
    long long order_id;

    char username[MAX_USERNAME];

    int stock_id;
    OrderSide side;

    int price;
    int quantity;
    int remaining;

    OrderStatus status;
} Order;

// 신규 주문 등록
Order *add_order(
    const char *username,
    int stock_id,
    OrderSide side,
    int quantity,
    int price
);

// 주문 번호로 검색
Order *find_order(long long order_id);

// 가장 우선순위가 높은 상대 주문 검색
Order *find_best_match(const Order *incoming);

// 체결 수량 반영
int fill_order(Order *order, int quantity);

// 주문 취소
int cancel_order(long long order_id,
                 const char *username);

int get_order_count(void);
Order *get_order_at(int index);

int save_orders(FILE *fp);
int load_orders(FILE *fp);

#endif

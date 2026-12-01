

#ifndef ACCOUNT_H
#define ACCOUNT_H

#include <pthread.h>
#include <stdio.h>

#define MAX_USERS 100
#define MAX_HOLDINGS 100
#define MAX_USERNAME 32

typedef struct {
    int stock_id;
    int quantity;
    long long cost_basis;

    int reserved_quantity;
} Holding;

typedef struct {
    char username[MAX_USERNAME];
    long long cash;
    long long realized_pnl;
    long long reserved_cash;

    Holding holdings[MAX_HOLDINGS];
    int holding_count;

    pthread_mutex_t lock;
} Account;

// 계좌 생성 및 검색
Account *create_account(const char *username);
Account *find_account(const char *username);

// 예수금 관리
int deposit(Account *account, long long amount);
int withdraw(Account *account, long long amount);

// 보유 종목 검색
Holding *find_holding(Account *account, int stock_id);

int save_accounts(FILE *fp);
int load_accounts(FILE *fp);

// 주문 가능 자산 조회
long long available_cash(Account *account);

int available_quantity(Account *account,
                       int stock_id);

// 예수금 동결 및 반환
int reserve_cash(Account *account,
                 long long amount);

int release_cash(Account *account,
                 long long amount);

// 보유 주식 동결 및 반환
int reserve_stock(Account *account,
                  int stock_id,
                  int quantity);

int release_stock(Account *account,
                  int stock_id,
                  int quantity);

#endif

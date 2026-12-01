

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
} Holding;

typedef struct {
    char username[MAX_USERNAME];
    long long cash;
    long long realized_pnl;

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

#endif

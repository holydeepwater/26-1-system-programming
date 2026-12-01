#include "account.h"
#include <ctype.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>

static Account accounts[MAX_USERS];
static int account_count = 0;

// 전체 계좌 목록에 대한 동시 접근 제어
static pthread_mutex_t accounts_lock =
    PTHREAD_MUTEX_INITIALIZER;

// 사용자 계좌 생성
Account *create_account(const char *username){
    if (username == NULL ||
        strlen(username) == 0 ||
        strlen(username) >= MAX_USERNAME)
        return NULL;

    for (const char *p = username; *p; p++) {
        if (!isalnum((unsigned char)*p) &&
            *p != '_' && *p != '-') {

            return NULL;
        }
    }

    pthread_mutex_lock(&accounts_lock);

    // 중복 사용자 확인
    for (int i = 0; i < account_count; i++) {
        if (strcmp(accounts[i].username, username) == 0) {
            pthread_mutex_unlock(&accounts_lock);
            return NULL;
        }
    }

    // 최대 계좌 수 확인
    if (account_count >= MAX_USERS) {
        pthread_mutex_unlock(&accounts_lock);
        return NULL;
    }

    Account *account = &accounts[account_count];

    memset(account, 0, sizeof(Account));

    strcpy(account->username, username);
    account->cash = 0;
    account->holding_count = 0;

    if (pthread_mutex_init(&account->lock, NULL) != 0) {
        pthread_mutex_unlock(&accounts_lock);
        return NULL;
    }

    account_count++;

    pthread_mutex_unlock(&accounts_lock);

    return account;
}

// 사용자 계좌 검색
Account *find_account(const char *username){
    Account *result = NULL;

    pthread_mutex_lock(&accounts_lock);

    for (int i = 0; i < account_count; i++) {
        if (strcmp(accounts[i].username, username) == 0) {
            result = &accounts[i];
            break;
        }
    }

    pthread_mutex_unlock(&accounts_lock);

    return result;
}

// 예수금 입금
int deposit(Account *account, long long amount){
    if (account == NULL || amount <= 0)
        return 0;

    pthread_mutex_lock(&account->lock);

    if (amount > LLONG_MAX - account->cash) {
        pthread_mutex_unlock(&account->lock);
        return 0;
    }

    account->cash += amount;

    pthread_mutex_unlock(&account->lock);

    return 1;
}

// 예수금 출금
int withdraw(Account *account, long long amount){
    if (account == NULL || amount <= 0)
        return 0;

    pthread_mutex_lock(&account->lock);

    if (account->cash - account->reserved_cash < amount) {
        pthread_mutex_unlock(&account->lock);
        return 0;
    }

    account->cash -= amount;

    pthread_mutex_unlock(&account->lock);

    return 1;
}

// 보유 종목 검색
// 호출하는 쪽에서 계좌 lock을 획득해야 함
Holding *find_holding(Account *account, int stock_id){
    if (account == NULL)
        return NULL;

    for (int i = 0; i < account->holding_count; i++) {
        if (account->holdings[i].stock_id == stock_id)
            return &account->holdings[i];
    }

    return NULL;
}

int save_accounts(FILE *fp){
    fprintf(fp, "ACCOUNTS_V2\n");

    for (int i = 0; i < account_count; i++) {

        Account *a = &accounts[i];

        fprintf(fp, "USER %s %lld %lld %d\n",
                a->username,
                a->cash,
                a->realized_pnl,
                a->holding_count);

        for (int j = 0; j < a->holding_count; j++) {

            Holding *h = &a->holdings[j];

            fprintf(fp, "%d %d %lld\n",
                    h->stock_id,
                    h->quantity,
                    h->cost_basis);
        }
    }

    fprintf(fp, "END_ACCOUNTS\n");

    return ferror(fp) ? 0 : 1;
}

int load_accounts(FILE *fp){
    char type[32];
    char username[MAX_USERNAME];

    long long cash, realized_pnl;
    int count;

    if (fscanf(fp, "%31s", type) != 1 ||
        strcmp(type, "ACCOUNTS_V2") != 0)
        return 0;

    while (fscanf(fp, "%31s", type) == 1) {

        if (strcmp(type, "END_ACCOUNTS") == 0)
            return 1;

        if (strcmp(type, "USER") != 0)
            return 0;

        if (fscanf(fp, "%31s %lld %lld %d",
                   username, &cash,
                   &realized_pnl, &count) != 4)
            return 0;

        if (cash < 0 || count < 0 ||
            count > MAX_HOLDINGS)
            return 0;

        Account *a = create_account(username);

        if (a == NULL)
            return 0;

        a->cash = cash;
        a->realized_pnl = realized_pnl;

        for (int i = 0; i < count; i++) {

            int id, quantity;
            long long cost_basis;

            if (fscanf(fp, "%d %d %lld",
                       &id, &quantity, &cost_basis) != 3)
                return 0;

            if (id <= 0 || quantity < 0 ||
                cost_basis < 0 ||
                (quantity == 0 && cost_basis != 0) ||
                find_holding(a, id) != NULL)
                return 0;

            a->holdings[i].stock_id = id;
            a->holdings[i].quantity = quantity;
            a->holdings[i].cost_basis = cost_basis;

            a->holding_count++;
        }
    }

    return 0;
}

long long available_cash(Account *account)
{
    if (account == NULL)
        return 0;

    pthread_mutex_lock(&account->lock);

    long long available =
        account->cash - account->reserved_cash;

    pthread_mutex_unlock(&account->lock);

    return available;
}


int available_quantity(Account *account,
                       int stock_id)
{
    if (account == NULL)
        return 0;

    pthread_mutex_lock(&account->lock);

    Holding *holding =
        find_holding(account, stock_id);

    int available = 0;

    if (holding != NULL) {
        available = holding->quantity
                  - holding->reserved_quantity;
    }

    pthread_mutex_unlock(&account->lock);

    return available;
}

int reserve_cash(Account *account,
                 long long amount)
{
    if (account == NULL || amount <= 0)
        return 0;

    pthread_mutex_lock(&account->lock);

    long long available =
        account->cash - account->reserved_cash;

    if (available < amount) {
        pthread_mutex_unlock(&account->lock);
        return 0;
    }

    account->reserved_cash += amount;

    pthread_mutex_unlock(&account->lock);

    return 1;
}


int release_cash(Account *account,
                 long long amount)
{
    if (account == NULL || amount <= 0)
        return 0;

    pthread_mutex_lock(&account->lock);

    if (account->reserved_cash < amount) {
        pthread_mutex_unlock(&account->lock);
        return 0;
    }

    account->reserved_cash -= amount;

    pthread_mutex_unlock(&account->lock);

    return 1;
}


int reserve_stock(Account *account,
                  int stock_id,
                  int quantity)
{
    if (account == NULL || quantity <= 0)
        return 0;

    pthread_mutex_lock(&account->lock);

    Holding *holding =
        find_holding(account, stock_id);

    if (holding == NULL ||
        holding->quantity -
        holding->reserved_quantity < quantity) {

        pthread_mutex_unlock(&account->lock);
        return 0;
    }

    holding->reserved_quantity += quantity;

    pthread_mutex_unlock(&account->lock);

    return 1;
}


int release_stock(Account *account,
                  int stock_id,
                  int quantity)
{
    if (account == NULL || quantity <= 0)
        return 0;

    pthread_mutex_lock(&account->lock);

    Holding *holding =
        find_holding(account, stock_id);

    if (holding == NULL ||
        holding->reserved_quantity < quantity) {

        pthread_mutex_unlock(&account->lock);
        return 0;
    }

    holding->reserved_quantity -= quantity;

    pthread_mutex_unlock(&account->lock);

    return 1;
}

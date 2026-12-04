
#include "csapp.h"
#include "account.h"
#include "transaction.h"
#include "orderbook.h"
#include "matching.h"

#include <time.h>
#include <stdlib.h>
#include <unistd.h>
#include <limits.h>
#include <pthread.h>
#include <errno.h>

#define NTHREADS 8
#define SBUFSIZE 32

typedef struct node{
    int id;
    int left_stock;
    int price;
    int readcnt;
    sem_t mutex;
    sem_t w;
    struct node *left;
    struct node *right;
} node; 

node *root = NULL;

static pthread_mutex_t state_lock = PTHREAD_MUTEX_INITIALIZER;

#define MARKET_INTERVAL 5
#define MARKET_MAX_CHANGE 200

static int market_running = 0;

void stock_handle(int connfd);
void show_stock(node *cur, char *res);
//void sigint_handler(int sig);

node *insert_node(node *root, int id, int left_stock, int price){
    if (root == NULL){
        node *new_node = (node *)malloc(sizeof(node));
        new_node->id = id;
        new_node->left_stock = left_stock;
        new_node->price = price;
        new_node->readcnt = 0;
        Sem_init(&new_node->mutex, 0, 1);
        Sem_init(&new_node->w, 0, 1);
        new_node->left = NULL;
        new_node->right = NULL;
        return new_node;
    }

    if(id < root->id){
        root->left = insert_node(root->left, id, left_stock, price);
    }
    else if(id > root->id){
        root->right = insert_node(root->right, id, left_stock, price);
    }

    return root;
}

node *find_node(node *root, int id)
{
    if (root == NULL) return NULL;

    if (id == root->id) return root;
    else if (id < root->id) return find_node(root->left, id);
    else return find_node(root->right, id);
}

int read_stock(void){
    //테이블 읽어서 메모리에 적재
    FILE *fd = fopen("stock.txt", "r");
    
    if(fd == NULL){
        fprintf(stderr, "stock.txt open err\n");
        exit(0);
    }
    
    char line[MAXLINE];
    int id, left_stock, price;
    while(fgets(line, sizeof(line), fd) != NULL){
        sscanf(line, "%d %d %d", &id, &left_stock, &price);
        root = insert_node(root, id, left_stock, price);
    }
    
    fclose(fd);
    return 0;
}

void save_stock(node *root, FILE *fd){ 
    //재고 정보를 stock.txt에 저장하기 위해 binary tree 순회
    if(root == NULL) return;

    save_stock(root->left, fd);
    fprintf(fd, "%d %d %d\n", root->id, root->left_stock, root->price);
    save_stock(root->right, fd);
}

int update_stock(void){ //stock.txt에 최신 재고 저장
    FILE *fd = fopen("stock.txt", "w");

    if(fd == NULL){
        fprintf(stderr, "stock.txt open err\n");
        exit(0);
    }

    save_stock(root, fd);

    fclose(fd);
    return 0;
}


int save_state(void)
{
    FILE *fp = fopen("state.tmp", "w");

    if (fp == NULL) {
        perror("state.tmp");
        return 0;
    }

    fprintf(fp, "STOCKS\n");

    save_stock(root, fp);

    fprintf(fp, "END_STOCKS\n");

    int success = save_accounts(fp);
    if (success)
    success = save_orders(fp);

    if (fflush(fp) != 0)
        success = 0;

    if (fsync(fileno(fp)) != 0)
        success = 0;

    if (fclose(fp) != 0)
        success = 0;

    if (!success) {
        remove("state.tmp");
        return 0;
    }

    if (rename("state.tmp", "state.txt") != 0) {
        perror("rename");
        return 0;
    }

    return 1;
}


int load_state(void)
{
    FILE *fp = fopen("state.txt", "r");

    if (fp == NULL)
        return errno == ENOENT ? 0 : -1;

    char line[MAXLINE];
    int id, quantity, price;
    char extra;
    int success = 0;

    if (fgets(line, sizeof(line), fp) == NULL ||
        strcmp(line, "STOCKS\n") != 0)
        goto done;

    while (fgets(line, sizeof(line), fp) != NULL) {


        if (strcmp(line, "END_STOCKS\n") == 0) {

            success = load_accounts(fp);

            if (success)
                success = load_orders(fp);

            // 저장된 주문의 종목 유효성 검증
            if (success) {

                for (int i = 0;
                    i < get_order_count(); i++) {

                    Order *order = get_order_at(i);

                    if (order == NULL ||
                        find_node(root,
                                order->stock_id) == NULL) {

                        success = 0;
                        break;
                    }
                }
            }

            if (success)
                success = restore_order_reservations();

            break;
        }

        if (sscanf(line, "%d %d %d %c",
                   &id, &quantity, &price, &extra) != 3)
            break;

        if (id <= 0 || quantity < 0 || price <= 0 ||
            find_node(root, id) != NULL)
            break;

        root = insert_node(root, id, quantity, price);
    }

done:
    fclose(fp);

    return success ? 1 : -1;
}


void show_stock(node *cur, char *res){
    char line[MAXLINE];
    if(cur == NULL) return;

    show_stock(cur->left, res);

    P(&cur->mutex);
    cur->readcnt++;
    if(cur->readcnt == 1) P(&cur->w);
    V(&cur->mutex);

    sprintf(line, "%d %d %d\n", cur->id, cur->left_stock, cur->price);
    strcat(res, line);

    P(&cur->mutex);
    cur->readcnt--;
    if(cur->readcnt == 0) V(&cur->w);
    V(&cur->mutex);

    show_stock(cur->right, res);
}

typedef struct {
    int *buf; //connfd 저장 배열
    int n; //buffer 크기
    int front; //remove 위치 -> queue 처럼 동작
    int rear; //insert 위치 
    sem_t mutex; 
    sem_t slots; //빈칸 개수
    sem_t items; //들어있는 item 개수 == connfd 개수
} sbuf_t;

sbuf_t sbuf;

void sbuf_init(sbuf_t *sp, int n){
    sp->buf = calloc(n, sizeof(int));
    sp->n = n;
    sp->front = sp->rear = 0;
    Sem_init(&sp->mutex, 0, 1);
    Sem_init(&sp->slots, 0, n);
    Sem_init(&sp->items, 0, 0);
}

void sbuf_deinit(sbuf_t *sp){
    Free(sp->buf);
}

void sbuf_insert(sbuf_t *sp, int item){
    P(&sp->slots);                    /* Wait for available slot */
    P(&sp->mutex);                    /* Lock the buffer */
    sp->buf[(++sp->rear)%(sp->n)] = item;                        /* Insert the item */
    V(&sp->mutex);                    /* Unlock the buffer */
    V(&sp->items);                    /* Announce available item */
}

int sbuf_remove(sbuf_t *sp){
    int item;
    P(&sp->items);
    P(&sp->mutex);
    item = sp->buf[(++sp->front)%(sp->n)];
    V(&sp->mutex);
    V(&sp->slots);
    return item;
}

void *thread(void *vargp){
    Pthread_detach(pthread_self());
    while (1) {
        int connfd = sbuf_remove(&sbuf);
        stock_handle(connfd);
        Close(connfd);
    }
    return NULL;
}



void buy_stock(Account *account, node *target,
               int amount, char *res)
{
    pthread_mutex_lock(&account->lock);
    P(&target->w);

    long long cost = (long long)target->price * amount;

    Holding *holding = find_holding(account, target->id);

    if (target->left_stock < amount) {
        strcpy(res, "Not enough left stocks\n");
    }
    else if (account->cash -
            account->reserved_cash < cost) {

        strcpy(res, "[ERROR] Insufficient available cash\n");
    }
    else if (holding != NULL &&
             amount > INT_MAX - holding->quantity) {
        strcpy(res, "[ERROR] Holding quantity overflow\n");
    }
    else if (holding != NULL &&
             cost > LLONG_MAX - holding->cost_basis) {
        strcpy(res, "[ERROR] Cost basis overflow\n");
    }
    else if (holding == NULL &&
             account->holding_count >= MAX_HOLDINGS) {
        strcpy(res, "[ERROR] Holding limit reached\n");
    }
    else {
        if (holding == NULL) {
            holding = &account->holdings[account->holding_count++];
            holding->stock_id = target->id;
            holding->quantity = 0;
            holding->cost_basis = 0;
            holding->reserved_quantity = 0;

        }

        target->left_stock -= amount;
        account->cash -= cost;

        holding->quantity += amount;
        holding->cost_basis += cost;

        if (log_transaction(account->username, "BUY", target->id, amount, target->price, 0, account->cash)) {
            strcpy(res, "[buy] success\n");
        }
        else {
            strcpy(res,
                "[buy] success\n"
                "[WARNING] Transaction log failed\n");
        }
    }

    V(&target->w);
    pthread_mutex_unlock(&account->lock);
}



void sell_stock(Account *account, node *target,
                int amount, char *res)
{
    pthread_mutex_lock(&account->lock);
    P(&target->w);

    long long revenue = (long long)target->price * amount;

    Holding *holding = find_holding(account, target->id);

    if (holding == NULL || holding->quantity - holding->reserved_quantity < amount) {
        strcpy(res, "[ERROR] Insufficient available holdings\n");
    }
    else if (amount > INT_MAX - target->left_stock) {
        strcpy(res, "[ERROR] Stock quantity overflow\n");
    }
    else if (revenue > LLONG_MAX - account->cash) {
        strcpy(res, "[ERROR] Cash overflow\n");
    }
    else {
        // 매도 수량에 해당하는 매입원가
        long long sold_cost = (long long)(
            (__int128)holding->cost_basis * amount
            / holding->quantity
        );

        long long profit = revenue - sold_cost;

        // 누적 실현손익 범위 검증
        __int128 new_pnl =
            (__int128)account->realized_pnl + profit;

        if (new_pnl > LLONG_MAX || new_pnl < LLONG_MIN) {
            strcpy(res, "[ERROR] P&L overflow\n");
        }
        else {
            target->left_stock += amount;
            account->cash += revenue;
            account->realized_pnl = (long long)new_pnl;

            holding->quantity -= amount;
            holding->cost_basis -= sold_cost;

            if (holding->quantity == 0) holding->cost_basis = 0;

        int logged = log_transaction(
            account->username,
            "SELL",
            target->id,
            amount,
            target->price,
            profit,
            account->cash
        );

        snprintf(res, MAXLINE,
                "[sell] success\n"
                "Realized P&L: %lld\n%s",
                profit,
                logged ? "" :
                "[WARNING] Transaction log failed\n");
                }
            }

    V(&target->w);
    pthread_mutex_unlock(&account->lock);
}


int parse_positive(const char *str, long long *value)
{
    char *end;

    if (str == NULL || *str == '\0')
        return 0;

    for (const char *p = str; *p != '\0'; p++) {
        if (*p < '0' || *p > '9')
            return 0;
    }

    errno = 0;
    long long result = strtoll(str, &end, 10);

    if (errno == ERANGE || *end != '\0' || result <= 0)
        return 0;

    *value = result;

    return 1;
}

void show_portfolio(Account *account, char *res)
{
    pthread_mutex_lock(&account->lock);

    long double total_market_value = 0;
    long double total_cost = 0;

    // 전체 주식 평가금액 계산
    for (int i = 0; i < account->holding_count; i++) {

        Holding *h = &account->holdings[i];

        if (h->quantity <= 0)
            continue;

        node *stock = find_node(root, h->stock_id);

        if (stock == NULL)
            continue;

        total_market_value +=
            (long double)stock->price * h->quantity;

        total_cost += h->cost_basis;
    }

    long double equity =
        account->cash + total_market_value;

    long double unrealized =
        total_market_value - total_cost;

    int offset = snprintf(res, MAXLINE,
        "Account: %s\n"
        "Cash: %lld\n"
        "Market Value: %.0Lf\n"
        "Total Equity: %.0Lf\n"
        "Realized P&L: %lld\n"
        "Unrealized P&L: %.0Lf\n"
        "\n--- Holdings ---\n",
        account->username,
        account->cash,
        total_market_value,
        equity,
        account->realized_pnl,
        unrealized);

    // 종목별 투자 성과 계산
    for (int i = 0; i < account->holding_count; i++) {

        if (total_market_value == 0) {
            snprintf(res + offset, MAXLINE - offset,
                    "No holdings.\n");

            pthread_mutex_unlock(&account->lock);
            return;
        }

        Holding *h = &account->holdings[i];

        if (h->quantity <= 0)
            continue;

        node *stock = find_node(root, h->stock_id);

        if (stock == NULL)
            continue;

        long double avg_cost =
            (long double)h->cost_basis / h->quantity;

        long double value =
            (long double)stock->price * h->quantity;

        long double pnl = value - h->cost_basis;

        long double ret = h->cost_basis > 0
            ? pnl / h->cost_basis * 100 : 0;

        long double weight = equity > 0
            ? value / equity * 100 : 0;

        int remaining = MAXLINE - offset;

        if (remaining <= 1)
            break;

        int written = snprintf(res + offset, remaining,
            "Stock %d | Qty: %d\n"
            "Reserved: %d | Available: %d\n"
            "Avg Cost: %.2Lf | Price: %d\n"
            "Value: %.0Lf | P&L: %.0Lf\n"
            "Return: %.2Lf%% | Weight: %.2Lf%%\n\n",
            h->stock_id,
            h->quantity,
            h->reserved_quantity,
            h->quantity - h->reserved_quantity,
            avg_cost,
            stock->price,
            value,
            pnl,
            ret,
            weight);

        if (written < 0 || written >= remaining)
            break;

        offset += written;
    }

    pthread_mutex_unlock(&account->lock);
}

void log_price(int stock_id, int old_price,
               int new_price, const char *source)
{
    FILE *fp = fopen("market_history.csv", "a+");

    if (fp == NULL) {
        perror("market_history.csv");
        return;
    }

    fseek(fp, 0, SEEK_END);

    if (ftell(fp) == 0) {
        fprintf(fp,
            "timestamp,stock_id,old_price,new_price,source\n");
    }

    time_t now = time(NULL);

    struct tm time_info;
    localtime_r(&now, &time_info);

    char timestamp[32];

    strftime(timestamp, sizeof(timestamp),
             "%Y-%m-%d %H:%M:%S", &time_info);

    fprintf(fp, "%s,%d,%d,%d,%s\n",
            timestamp,
            stock_id,
            old_price,
            new_price,
            source);

    fclose(fp);
}

void change_price(node *stock, int new_price, const char *source){
    if (stock == NULL || new_price <= 0)
        return;

    P(&stock->w);

    int old_price = stock->price;

    stock->price = new_price;

    V(&stock->w);

    log_price(stock->id, old_price,
              new_price, source);
}

void simulate_market(node *cur)
{
    if (cur == NULL)
        return;

    simulate_market(cur->left);

    // -200bp ~ +200bp
    int change_bp =
        rand() % (2 * MARKET_MAX_CHANGE + 1)
        - MARKET_MAX_CHANGE;

    long long new_price =
        (long long)cur->price *
        (10000 + change_bp) / 10000;

    if (new_price < 1)
        new_price = 1;

    if (new_price > INT_MAX)
        new_price = INT_MAX;

    change_price(cur, (int)new_price,
                 "simulation");

    simulate_market(cur->right);
}

void *market_thread(void *arg)
{
    while (1) {

        sleep(MARKET_INTERVAL);

        pthread_mutex_lock(&state_lock);

        if (market_running) {
            simulate_market(root);
        }

        pthread_mutex_unlock(&state_lock);
    }

    return NULL;
}

void stock_handle(int connfd)
{
    char buf[MAXLINE], res[MAXLINE];
    rio_t rio;

    // 현재 클라이언트가 접속한 계좌
    Account *current = NULL;

    Rio_readinitb(&rio, connfd);

    while (Rio_readlineb(&rio, buf, MAXLINE) > 0) {

        memset(res, 0, sizeof(res));

        // 너무 긴 명령어는 연결 종료
        if (strchr(buf, '\n') == NULL) {
            strcpy(res, "[ERROR] Command too long\n");
            Rio_writen(connfd, res, MAXLINE);
            break;
        }
        
        pthread_mutex_lock(&state_lock);
        
        // 명령어 분리
        char *saveptr;
        char *cmd = strtok_r(buf, " \t\r\n", &saveptr);
        char *arg1 = strtok_r(NULL, " \t\r\n", &saveptr);
        char *arg2 = strtok_r(NULL, " \t\r\n", &saveptr);
        char *arg3 = strtok_r(NULL, " \t\r\n", &saveptr);
        char *arg4 = strtok_r(NULL, " \t\r\n", &saveptr);

        if (cmd == NULL) {
            strcpy(res, "[ERROR] Empty command\n");
        }

        // 연결 종료
        else if (strcmp(cmd, "exit") == 0 && !arg1) {
            pthread_mutex_unlock(&state_lock);
            break;
        }

        // 전체 종목 조회
        else if (strcmp(cmd, "show") == 0 && !arg1) {
            show_stock(root, res);
        }

        // 계좌 생성
        else if (strcmp(cmd, "register") == 0 &&
                 arg1 && !arg2) {

            if (create_account(arg1) != NULL)
                strcpy(res, "[register] success\n");
            else
                strcpy(res, "[ERROR] Registration failed\n");
        }

        // 로그인
        else if (strcmp(cmd, "login") == 0 &&
                 arg1 && !arg2) {

            Account *account = find_account(arg1);

            if (account != NULL) {
                current = account;
                strcpy(res, "[login] success\n");
            }
            else {
                strcpy(res, "[ERROR] Account not found\n");
            }
        }

        // 로그아웃
        else if (strcmp(cmd, "logout") == 0 && !arg1) {
            current = NULL;
            strcpy(res, "[logout] success\n");
        }

        // 현재가 조회
        else if (strcmp(cmd, "price") == 0 &&
                arg1 && !arg2) {

            long long id;

            if (!parse_positive(arg1, &id) ||
                id > INT_MAX) {

                strcpy(res, "[ERROR] Invalid stock ID\n");
            }
            else {
                node *stock = find_node(root, (int)id);

                if (stock == NULL) {
                    strcpy(res, "[ERROR] Stock not found\n");
                }
                else {
                    snprintf(res, MAXLINE,
                            "Stock %d | Price: %d\n",
                            stock->id, stock->price);
                }
            }
        }

        // Explicit registration in a stopped, local paper market.
        // Never replace an existing stock or alter account balances.
        else if (strcmp(cmd, "addstock") == 0 &&
                 arg1 && arg2 && arg3 && !arg4) {
            long long id, quantity, price;
            if (current == NULL || market_running ||
                !parse_positive(arg1, &id) ||
                !parse_positive(arg2, &quantity) ||
                !parse_positive(arg3, &price) ||
                id > 100 || quantity > 1000000 || price > INT_MAX) {
                strcpy(res, "[ERROR] Login, stopped market and valid stock required\n");
            } else if (find_node(root, (int)id) != NULL) {
                strcpy(res, "[addstock] exists\n");
            } else {
                root = insert_node(root, (int)id, (int)quantity, (int)price);
                strcpy(res, "[addstock] success\n");
            }
        }

        // 수동 주가 변경
        else if (strcmp(cmd, "setprice") == 0 &&
                arg1 && arg2 && !arg3) {

            long long id, price;

            if (!parse_positive(arg1, &id) ||
                !parse_positive(arg2, &price) ||
                id > INT_MAX || price > INT_MAX) {

                strcpy(res, "[ERROR] Invalid ID or price\n");
            }
            else {
                node *stock = find_node(root, (int)id);

                if (stock == NULL) {
                    strcpy(res, "[ERROR] Stock not found\n");
                }
                else {
                    change_price(stock, (int)price,
                                "manual");

                    snprintf(res, MAXLINE,
                            "[setprice] success\n"
                            "Stock %d | Price: %d\n",
                            stock->id, stock->price);
                }
            }
        }

        // 시장 시뮬레이션 제어
        else if (strcmp(cmd, "market") == 0 &&
                arg1 && !arg2) {

            if (strcmp(arg1, "start") == 0) {

                market_running = 1;

                strcpy(res, "[market] started\n");
            }
            else if (strcmp(arg1, "stop") == 0) {

                market_running = 0;

                strcpy(res, "[market] stopped\n");
            }
            else if (strcmp(arg1, "status") == 0) {

                snprintf(res, MAXLINE,
                        "Market: %s\n",
                        market_running ? "RUNNING" : "STOPPED");
            }
            else {
                strcpy(res, "[ERROR] Invalid market command\n");
            }
        }

        else if (strcmp(cmd, "orderbook") == 0 && arg1 && !arg2) {

            long long id;

            if (!parse_positive(arg1, &id) ||
                id > INT_MAX) {

                strcpy(res, "[ERROR] Invalid stock ID\n");
            }
            else if (find_node(root, (int)id) == NULL) {

                strcpy(res, "[ERROR] Stock not found\n");
            }
            else {
                show_orderbook(
                    (int)id,
                    res,
                    sizeof(res)
                );
            }
        }

        // 로그인 여부 확인
        else if (current == NULL) {
            strcpy(res, "[ERROR] Login required\n");
        }

        // 예수금 조회
        else if (strcmp(cmd, "balance") == 0 && !arg1) {

            pthread_mutex_lock(&current->lock);

        snprintf(res, sizeof(res),
                "Cash: %lld\n"
                "Reserved Cash: %lld\n"
                "Available Cash: %lld\n",
                current->cash,
                current->reserved_cash,
                current->cash - current->reserved_cash);

            pthread_mutex_unlock(&current->lock);
        }

        // 입금
        else if (strcmp(cmd, "deposit") == 0 &&
                 arg1 && !arg2) {

            long long amount;

            if (!parse_positive(arg1, &amount))
                strcpy(res, "[ERROR] Invalid amount\n");
            else if (deposit(current, amount))
                strcpy(res, "[deposit] success\n");
            else
                strcpy(res, "[ERROR] Deposit failed\n");
        }

        // 출금
        else if (strcmp(cmd, "withdraw") == 0 &&
                 arg1 && !arg2) {

            long long amount;

            if (!parse_positive(arg1, &amount))
                strcpy(res, "[ERROR] Invalid amount\n");
            else if (withdraw(current, amount))
                strcpy(res, "[withdraw] success\n");
            else
                strcpy(res, "[ERROR] Insufficient cash\n");
        }

        // 보유 종목 조회
        else if (strcmp(cmd, "portfolio") == 0 && !arg1) {
            show_portfolio(current, res);
        }

        // 거래 체결 이력 조회
        else if (strcmp(cmd, "history") == 0 && !arg2) {

            if (arg1 == NULL) {

                show_transactions(
                    current->username,
                    0,
                    res,
                    sizeof(res)
                );
            }
            else {

                long long id;

                if (!parse_positive(arg1, &id) ||
                    id > INT_MAX) {

                    strcpy(res, "[ERROR] Invalid stock ID\n");
                }
                else {
                    show_transactions(
                        current->username,
                        (int)id,
                        res,
                        sizeof(res)
                    );
                }
            }
        }

        // 지정가 매수 및 매도
        else if ((strcmp(cmd, "limitbuy") == 0 ||
                strcmp(cmd, "limitsell") == 0) &&
                arg1 && arg2 && arg3 && !arg4) {

            long long id, quantity, price;

            if (!parse_positive(arg1, &id) ||
                !parse_positive(arg2, &quantity) ||
                !parse_positive(arg3, &price) ||
                id > INT_MAX ||
                quantity > INT_MAX ||
                price > INT_MAX) {

                strcpy(res, "[ERROR] Invalid order\n");
            }
            else if (find_node(root, (int)id) == NULL) {

                strcpy(res, "[ERROR] Stock not found\n");
            }
            else {

                OrderSide side =
                    strcmp(cmd, "limitbuy") == 0
                    ? ORDER_BUY
                    : ORDER_SELL;

                submit_limit_order(
                    current,
                    (int)id,
                    side,
                    (int)quantity,
                    (int)price,
                    res,
                    sizeof(res)
                );
            }
        }

        // 사용자 주문 목록 조회
        else if (strcmp(cmd, "orders") == 0 && !arg1) {

            show_user_orders(
                current->username,
                res,
                sizeof(res)
            );
        }

        // 주문 취소
        else if (strcmp(cmd, "cancel") == 0 &&
                arg1 && !arg2) {

            long long order_id;

            if (!parse_positive(arg1, &order_id)) {

                strcpy(res, "[ERROR] Invalid order ID\n");
            }
            else if (cancel_limit_order(
                        current, order_id)) {

                strcpy(res, "[cancel] success\n");
            }
            else {
                strcpy(res, "[ERROR] Cancellation failed\n");
            }
        }

        // 주식 매수 및 매도
        else if ((strcmp(cmd, "buy") == 0 ||
                  strcmp(cmd, "sell") == 0) &&
                 arg1 && arg2 && !arg3) {

            long long id, amount;

            if (!parse_positive(arg1, &id) ||
                !parse_positive(arg2, &amount) ||
                id > INT_MAX || amount > INT_MAX) {

                strcpy(res, "[ERROR] Invalid ID or quantity\n");
            }
            else {

                node *target = find_node(root, (int)id);

                if (target == NULL) {
                    strcpy(res, "[ERROR] Stock not found\n");
                }
                else if (strcmp(cmd, "buy") == 0) {
                    buy_stock(current, target,
                              (int)amount, res);
                }
                else {
                    sell_stock(current, target,
                               (int)amount, res);
                }
            }
        }

        // 잘못된 명령어
        else {
            strcpy(res, "[ERROR] Invalid command\n");
        }

        pthread_mutex_unlock(&state_lock);
        Rio_writen(connfd, res, MAXLINE);
    }
}


void *shutdown_thread(void *arg)
{
    sigset_t signals;
    int sig;

    sigemptyset(&signals);
    sigaddset(&signals, SIGINT);

    if (sigwait(&signals, &sig) != 0)
        return NULL;

    pthread_mutex_lock(&state_lock);

    if (save_state()) {
        fprintf(stderr, "\nServer state saved.\n");
        _exit(0);
    }

    fprintf(stderr, "\nFailed to save server state.\n");

    _exit(1);

    return NULL;
}



int main(int argc, char **argv)
{
    int listenfd, connfd;
    socklen_t clientlen;
    struct sockaddr_storage clientaddr;

    pthread_t tid;
    pthread_t shutdown_tid;
    pthread_t market_tid;

    if (argc != 2) {
        fprintf(stderr, "usage: %s <port>\n", argv[0]);
        exit(1);
    }

    srand((unsigned int)time(NULL));

    // SIGINT를 별도 종료 스레드에서 처리
    sigset_t signals;

    sigemptyset(&signals);
    sigaddset(&signals, SIGINT);

    if (pthread_sigmask(SIG_BLOCK, &signals, NULL) != 0)
        exit(1);

    // 저장된 데이터 복구
    int result = load_state();

    if (result == 0) {
        read_stock();
        printf("Initial stock data loaded.\n");
    }
    else if (result == 1) {
        printf("Server state restored.\n");
    }
    else {
        fprintf(stderr, "Failed to load server state.\n");
        exit(1);
    }

    if (!init_transactions()) {
        fprintf(stderr, "Failed to initialize transaction history.\n");
        exit(1);
    }

    listenfd = Open_listenfd(argv[1]);

    sbuf_init(&sbuf, SBUFSIZE);
    
    // 종료 관리 스레드 생성
    Pthread_create(&shutdown_tid, NULL,
                   shutdown_thread, NULL);

    //시장 시뮬레이션 스레드 생성                
    Pthread_create(&market_tid, NULL,
               market_thread, NULL);               

    // 거래 처리 스레드 생성
    for (int i = 0; i < NTHREADS; i++) {
        Pthread_create(&tid, NULL, thread, NULL);
    }

    while (1) {
        clientlen = sizeof(struct sockaddr_storage);

        connfd = Accept(listenfd,
                        (SA *)&clientaddr,
                        &clientlen);

        sbuf_insert(&sbuf, connfd);
    }
}


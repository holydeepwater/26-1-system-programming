
#include "csapp.h"
#include "account.h"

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

void stock_handle(int connfd);
void show_stock(node *cur, char *res);
void sigint_handler(int sig);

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
    else if (account->cash < cost) {
        strcpy(res, "[ERROR] Insufficient cash\n");
    }
    else if (holding != NULL &&
             amount > INT_MAX - holding->quantity) {
        strcpy(res, "[ERROR] Holding quantity overflow\n");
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
        }

        target->left_stock -= amount;
        account->cash -= cost;
        holding->quantity += amount;

        strcpy(res, "[buy] success\n");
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

    if (holding == NULL || holding->quantity < amount) {
        strcpy(res, "[ERROR] Insufficient holdings\n");
    }
    else if (amount > INT_MAX - target->left_stock) {
        strcpy(res, "[ERROR] Stock quantity overflow\n");
    }
    else if (revenue > LLONG_MAX - account->cash) {
        strcpy(res, "[ERROR] Cash overflow\n");
    }
    else {
        target->left_stock += amount;
        account->cash += revenue;
        holding->quantity -= amount;

        strcpy(res, "[sell] success\n");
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

        // 명령어 분리
        char *saveptr;
        char *cmd = strtok_r(buf, " \t\r\n", &saveptr);
        char *arg1 = strtok_r(NULL, " \t\r\n", &saveptr);
        char *arg2 = strtok_r(NULL, " \t\r\n", &saveptr);
        char *arg3 = strtok_r(NULL, " \t\r\n", &saveptr);

        if (cmd == NULL) {
            strcpy(res, "[ERROR] Empty command\n");
        }

        // 연결 종료
        else if (strcmp(cmd, "exit") == 0 && !arg1) {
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

        // 로그인 여부 확인
        else if (current == NULL) {
            strcpy(res, "[ERROR] Login required\n");
        }

        // 예수금 조회
        else if (strcmp(cmd, "balance") == 0 && !arg1) {

            pthread_mutex_lock(&current->lock);

            snprintf(res, sizeof(res),
                     "Cash: %lld\n", current->cash);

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

            pthread_mutex_lock(&current->lock);

            int offset = snprintf(res, sizeof(res),
                "Account: %s\nCash: %lld\n",
                current->username, current->cash);

            for (int i = 0; i < current->holding_count; i++) {

                Holding *h = &current->holdings[i];

                if (h->quantity > 0 &&
                    offset < (int)sizeof(res) - 1) {

                    int remaining = sizeof(res) - offset;

                    int written = snprintf(res + offset,
                        remaining,
                        "Stock %d | Quantity: %d\n",
                        h->stock_id, h->quantity);

                    if (written < 0 || written >= remaining)
                        break;

                    offset += written;
                }
            }

            pthread_mutex_unlock(&current->lock);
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

        Rio_writen(connfd, res, MAXLINE);
    }
}

void sigint_handler(int sig) {
    update_stock();
    exit(0);
}

int main(int argc, char **argv)  //인자 개수, 문자열 배열
{  
    Signal(SIGINT, sigint_handler);

    int listenfd, connfd;
    socklen_t clientlen;
    struct sockaddr_storage clientaddr;
    pthread_t tid; //thread id 저장할 변수

    if (argc != 2) { //인자 개수 체크
	    fprintf(stderr, "usage: %s <port>\n", argv[0]);
	    exit(0);
    }

    read_stock();
    //printf("stock loaded\n");

    listenfd = Open_listenfd(argv[1]);
    sbuf_init(&sbuf, SBUFSIZE);

    for(int i = 0; i<NTHREADS; i++){
        Pthread_create(&tid, NULL, thread, NULL);
    }
    
    while(1){
        clientlen = sizeof(struct sockaddr_storage);
        connfd = Accept(listenfd, (SA *)&clientaddr, &clientlen);
        sbuf_insert(&sbuf, connfd);
    }

}

#include <limits.h>
#include "csapp.h"
#include <pthread.h>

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


void stock_handle(int connfd){
    int id, amount;
    char buf[MAXLINE], res[MAXLINE];
    char command[MAXLINE], extra;
    rio_t rio;
    node *target;

    Rio_readinitb(&rio, connfd);

    while (Rio_readlineb(&rio, buf, MAXLINE) > 0) {

        memset(res, 0, sizeof(res));

        // Remove newline characters
        buf[strcspn(buf, "\r\n")] = '\0';

        // Show all stocks
        if (strcmp(buf, "show") == 0) {
            show_stock(root, res);
        }

        // Disconnect
        else if (strcmp(buf, "exit") == 0) {
            break;
        }

        // Validate command format
        else if (sscanf(buf, "%8191s %d %d %c",
                        command, &id, &amount, &extra) != 3) {
            strcpy(res, "[ERROR] Invalid command format\n");
        }

        // Validate stock ID and quantity
        else if (id <= 0 || amount <= 0) {
            strcpy(res, "[ERROR] ID and quantity must be positive\n");
        }

        // Validate command type
        else if (strcmp(command, "buy") != 0 &&
                 strcmp(command, "sell") != 0) {
            strcpy(res, "[ERROR] Unknown command\n");
        }

        // Find stock
        else if ((target = find_node(root, id)) == NULL) {
            strcpy(res, "[ERROR] Stock not found\n");
        }

        // Buy
        else if (strcmp(command, "buy") == 0) {

            P(&target->w);

            if (target->left_stock >= amount) {
                target->left_stock -= amount;
                strcpy(res, "[buy] success\n");
            }
            else {
                strcpy(res, "Not enough left stocks\n");
            }

            V(&target->w);
        }

        // Sell
        else if (strcmp(command, "sell") == 0) {

            P(&target->w);

            if (amount > INT_MAX - target->left_stock) {
                strcpy(res, "[ERROR] Stock quantity overflow\n");
            }
            else {
                target->left_stock += amount;
                strcpy(res, "[sell] success\n");
            }

            V(&target->w);
        }

        Rio_writen(connfd, res, MAXLINE);
    }
}


void sigint_handler(int sig){ 
    //SIGINT 시그널 받으면 stock.txt에 최신 재고 저장하고 종료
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

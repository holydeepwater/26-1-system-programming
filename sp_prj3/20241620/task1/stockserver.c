/* 
 * echoserveri.c - An iterative echo server 
 */ 
/* $begin echoserverimain */
#include "csapp.h"
#include <string.h>

// 1. 서버 시작 시 stock.txt 읽기
// 2. 주식 정보를 binary tree에 저장
// 3. 여러 client가 fd를 select로 관리
// 4. client가 show/buy/sell/exit 보내면 처리
// 5. 서버 종료 시 stock.txt에 최신 재고 저장

//binary tree node
typedef struct node{
    int id;
    int left_stock;
    int price;
    int readcnt;
    sem_t mutex;
    struct node *left;
    struct node *right;
} node; 

node *root = NULL;

node *insert_node(node *root, int id, int left_stock, int price){
    if (root == NULL){
        node *new_node = (node *)malloc(sizeof(node));
        new_node->id = id;
        new_node->left_stock = left_stock;
        new_node->price = price;
        new_node->readcnt = 0;
        Sem_init(&new_node->mutex, 0, 1);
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

rio_t *clientrio = NULL;
void sigint_handler(int sig){ 
    //SIGINT 시그널 받으면 stock.txt에 최신 재고 저장하고 종료
    update_stock();

    if (clientrio != NULL){
        Free(clientrio);
        clientrio = NULL;
    }
    exit(0);
}

void show_stock(node *root, char *buf){
    char line[MAXLINE];

    if(root == NULL) return;

    show_stock(root->left, buf);
    sprintf(line, "%d %d %d\n", root->id, root->left_stock, root->price);
    strcat(buf, line);
    show_stock(root->right, buf);
}

int handle_command(int fd, char *buf){ 
    char cmd[20];
    char res[MAXLINE] = ""; //res: client한테 보낼 응답, 처음 초기화
    int id, amount;
    sscanf(buf, "%s %d %d", cmd, &id, &amount); //buf: 받은 명령어 쪼개기

    if(strcmp(cmd, "show") == 0){
        show_stock(root, res);
        Rio_writen(fd, res, MAXLINE);
        return 1;
    }
    else if(strcmp(cmd, "buy") == 0){
        node *target = find_node(root, id);
        if (target->left_stock < amount) {
            strcpy(res, "Not enough left stocks\n");
        }
        else {
            target->left_stock -= amount;
            strcpy(res, "[buy] success\n");
        }
        Rio_writen(fd, res, MAXLINE);
        return 1;
    }
    else if(strcmp(cmd, "sell") == 0){
        node *target = find_node(root, id);
        target->left_stock += amount;
        strcpy(res, "[sell] success\n");
        Rio_writen(fd, res, MAXLINE);
        return 1;
    }
    else if(strcmp(cmd, "exit") == 0){
        update_stock();
        return 0;
    }
    return 1;
}

//echo server main
int main(int argc, char **argv)  //인자 개수, 문자열 배열
{   
    Signal(SIGINT, sigint_handler); //핸들러 등록햇음

    int listenfd, connfd;
    int maxfd; // 현재 감시중인 fd 중에서 가장 큰 fd 번호, 새 client 들어올 때마다 갱신해야
    
    //client 주소 구조체 크기 저장
    socklen_t clientlen; 

    // client 주소 정보 저장, 크기를 clientlen으로 관리 -> Accept에서 사용
    struct sockaddr_storage clientaddr;  

    fd_set ready_set;// select가 바꾸는 이벤트 목록
    fd_set read_set; // 안바뀌게 유지할 전체 감시 목록 -> while에서 항상 복사
    
    //client fd 마다 RIO buffer을 따로 저장. connfd 번호를 배열 index로 사용.
    //rio_t는 Robust I/O 상태 구조체. 
    //Rio_readlineb() 쓰려면 fd 마다 초기화된 rio_t 필요.
    clientrio = calloc(FD_SETSIZE, sizeof(rio_t));

    read_stock(); //read stock.txt and build binary tree
    //printf("stock loaded\n");
    
    if (argc != 2) { //인자 개수 체크
	    fprintf(stderr, "usage: %s <port>\n", argv[0]);
	    exit(0);
    }

    listenfd = Open_listenfd(argv[1]); //client 접속 받을 준비
    
    FD_ZERO(&read_set); //clear read set
    FD_SET(listenfd, &read_set); //add listenfd to read set, 지금은 listenfd만 있음
    
    maxfd = listenfd;

    while (1) { 
        ready_set = read_set; 
        Select(maxfd + 1, &ready_set, NULL, NULL, NULL); //몇번 fd까지 검사할지
        
        if(FD_ISSET(listenfd, &ready_set)) { //새로운 client 접속
            clientlen = sizeof(clientaddr);
            connfd = Accept(listenfd, (SA *)&clientaddr, &clientlen); //접속 받기
            FD_SET(connfd, &read_set); //감시목록에 fd 추가
            Rio_readinitb(&clientrio[connfd], connfd); //client fd마다 RIO buffer 초기화
            if(connfd > maxfd) maxfd = connfd; //maxfd 갱신
        }

        for(int fd = 0; fd <= maxfd; fd++){ //기존 client 중 이벤트 검사
            if(fd != listenfd && FD_ISSET(fd, &ready_set)){
                char buf[MAXLINE];
                //파일이나 소켓에서 한줄 단위로 데이터를 읽어올 때 사용
                //client로부터 명령 읽기, client가 연결 끊으면 n=0
                int n = Rio_readlineb(&clientrio[fd], buf, MAXLINE);
                
                if(n <= 0){
                    FD_CLR(fd, &read_set);
                    Close(fd);
                    continue;
                }
                
                int client_res = handle_command(fd, buf); //client 명령 처리, show/buy/sell/exit

                if(client_res == 0) {
                    FD_CLR(fd, &read_set);
                    Close(fd);
                }
            }
        }
    }
}

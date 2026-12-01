
#include "transaction.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <limits.h>
#include <errno.h>
#include <ctype.h>

static long long next_transaction_id = 1;


// 기존 거래 ID 복구
int init_transactions(void)
{
    FILE *fp = fopen(TRANSACTION_FILE, "r");

    if (fp == NULL)
        return errno == ENOENT;

    char line[1024];
    long long id;
    long long max_id = 0;

    while (fgets(line, sizeof(line), fp)) {

        if (sscanf(line, "%lld,", &id) == 1) {
            if (id > max_id)
                max_id = id;
        }
    }

    if (ferror(fp)) {
        fclose(fp);
        return 0;
    }

    fclose(fp);

    if (max_id == LLONG_MAX)
        return 0;

    next_transaction_id = max_id + 1;

    return 1;
}


// 거래 이력 저장
int log_transaction(
    const char *username,
    const char *side,
    int stock_id,
    int quantity,
    int price,
    long long realized_pnl,
    long long cash_after)
{
    if (next_transaction_id == LLONG_MAX)
        return 0;

    FILE *fp = fopen(TRANSACTION_FILE, "a+");

    if (fp == NULL) {
        perror(TRANSACTION_FILE);
        return 0;
    }

    if (fseek(fp, 0, SEEK_END) != 0) {
        fclose(fp);
        return 0;
    }

    long size = ftell(fp);

    if (size < 0) {
        fclose(fp);
        return 0;
    }

    if (size == 0) {
        fprintf(fp,
            "transaction_id,timestamp,username,"
            "side,stock_id,quantity,price,"
            "amount,realized_pnl,cash_after\n");
    }

    time_t now = time(NULL);
    struct tm time_info;
    char timestamp[32];

    localtime_r(&now, &time_info);

    strftime(timestamp, sizeof(timestamp),
             "%Y-%m-%d %H:%M:%S", &time_info);

    long long amount =
        (long long)quantity * price;

    int success = fprintf(fp,
        "%lld,%s,%s,%s,%d,%d,%d,%lld,%lld,%lld\n",
        next_transaction_id,
        timestamp,
        username,
        side,
        stock_id,
        quantity,
        price,
        amount,
        realized_pnl,
        cash_after
    ) >= 0;

    if (fclose(fp) != 0)
        success = 0;

    // 기록 시도마다 ID 증가
    next_transaction_id++;

    return success;
}


// 사용자별 거래 이력 조회
void show_transactions(
    const char *username,
    int stock_id,
    char *res,
    size_t res_size)
{
    FILE *fp = fopen(TRANSACTION_FILE, "r");

    if (fp == NULL) {

        snprintf(res, res_size,
            errno == ENOENT
            ? "No transaction history.\n"
            : "[ERROR] Cannot read history\n");

        return;
    }

    char line[1024];
    char timestamp[32];
    char user[32];
    char side[8];

    long long id, amount, pnl, cash;

    int sid, quantity, price;
    int count = 0;

    size_t offset = snprintf(
        res, res_size,
        "--- Transaction History ---\n"
    );

    while (fgets(line, sizeof(line), fp)) {

        int fields = sscanf(line,
            "%lld,%31[^,],%31[^,],%7[^,],"
            "%d,%d,%d,%lld,%lld,%lld",
            &id,
            timestamp,
            user,
            side,
            &sid,
            &quantity,
            &price,
            &amount,
            &pnl,
            &cash
        );

        if (fields != 10)
            continue;

        if (strcmp(user, username) != 0)
            continue;

        if (stock_id != 0 && sid != stock_id)
            continue;

        if (offset >= res_size)
            break;

        int written = snprintf(
            res + offset,
            res_size - offset,
            "#%lld | %s | %s\n"
            "Stock: %d | Qty: %d | Price: %d\n"
            "Amount: %lld | P&L: %lld\n"
            "Cash after: %lld\n\n",
            id, timestamp, side,
            sid, quantity, price,
            amount, pnl, cash
        );

        if (written < 0 ||
            (size_t)written >= res_size - offset) {

            snprintf(res + offset,
                     res_size - offset,
                     "History truncated.\n");

            break;
        }

        offset += written;
        count++;
    }

    if (count == 0 && offset < res_size) {
        snprintf(res + offset,
                 res_size - offset,
                 "No matching transactions.\n");
    }

    fclose(fp);
}

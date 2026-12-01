
#ifndef TRANSACTION_H
#define TRANSACTION_H

#include <stddef.h>

#define TRANSACTION_FILE "transactions.csv"

int init_transactions(void);

int log_transaction(
    const char *username,
    const char *side,
    int stock_id,
    int quantity,
    int price,
    long long realized_pnl,
    long long cash_after
);

void show_transactions(
    const char *username,
    int stock_id,
    char *res,
    size_t res_size
);

#endif

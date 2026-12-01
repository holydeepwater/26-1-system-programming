
#include "account.h"
#include <stdio.h>
#include <assert.h>

int main(void)
{
    Account *account =
        create_account("reservation_test");

    assert(account != NULL);

    assert(deposit(account, 100000));

    printf("[PASS] Account initialization\n");


    // 예수금 동결
    assert(reserve_cash(account, 30000));

    assert(account->cash == 100000);
    assert(account->reserved_cash == 30000);
    assert(available_cash(account) == 70000);

    printf("[PASS] Cash reservation\n");


    // 예수금 중복 사용 방지
    assert(!reserve_cash(account, 80000));

    printf("[PASS] Excess cash reservation prevention\n");


    // 동결 예수금 출금 방지
    assert(!withdraw(account, 80000));

    printf("[PASS] Reserved cash withdrawal prevention\n");


    // 정상 출금
    assert(withdraw(account, 20000));

    assert(account->cash == 80000);
    assert(available_cash(account) == 50000);

    printf("[PASS] Available cash withdrawal\n");


    // 예수금 반환
    assert(release_cash(account, 30000));

    assert(account->reserved_cash == 0);
    assert(available_cash(account) == 80000);

    printf("[PASS] Cash release\n");


    // 과도한 반환 방지
    assert(!release_cash(account, 1));

    printf("[PASS] Excess cash release prevention\n");


    // 테스트용 보유 종목 생성
    account->holdings[0].stock_id = 1;
    account->holdings[0].quantity = 20;
    account->holdings[0].cost_basis = 20000;
    account->holdings[0].reserved_quantity = 0;

    account->holding_count = 1;


    // 주식 수량 동결
    assert(reserve_stock(account, 1, 15));

    assert(account->holdings[0].quantity == 20);

    assert(account->holdings[0]
                  .reserved_quantity == 15);

    assert(available_quantity(account, 1) == 5);

    printf("[PASS] Stock reservation\n");


    // 중복 매도 방지
    assert(!reserve_stock(account, 1, 6));

    printf("[PASS] Excess stock reservation prevention\n");


    // 동결 주식 반환
    assert(release_stock(account, 1, 10));

    assert(available_quantity(account, 1) == 15);

    printf("[PASS] Partial stock release\n");


    // 과도한 반환 방지
    assert(!release_stock(account, 1, 6));

    printf("[PASS] Excess stock release prevention\n");


    // 남은 동결 수량 반환
    assert(release_stock(account, 1, 5));

    assert(available_quantity(account, 1) == 20);

    printf("[PASS] Full stock release\n");


    // 잘못된 입력 검증
    assert(!reserve_cash(account, -1000));
    assert(!reserve_stock(account, 1, -5));
    assert(!reserve_stock(account, 999, 1));

    printf("[PASS] Invalid reservation rejection\n");


    printf("\nAll reservation tests passed.\n");

    return 0;
}

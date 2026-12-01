CC = gcc
CFLAGS=-O2 -Wall
LDLIBS = -lpthread

all: multiclient stockclient stockserver

multiclient: multiclient.c csapp.c csapp.h
stockclient: stockclient.c csapp.c csapp.h
stockserver: stockserver.c echo.c csapp.c csapp.h account.c account.h transaction.c transaction.h orderbook.c orderbook.h matching.c matching.h
clean:
	rm -rf *~ multiclient stockclient stockserver *.o

test_orderbook: test_orderbook.c orderbook.c orderbook.h account.h
	$(CC) $(CFLAGS) test_orderbook.c orderbook.c -o test_orderbook $(LDLIBS)
test_reservation: test_reservation.c account.c account.h
	$(CC) $(CFLAGS) test_reservation.c account.c -o test_reservation $(LDLIBS)
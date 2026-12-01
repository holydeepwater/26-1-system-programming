CC = gcc
CFLAGS=-O2 -Wall
LDLIBS = -lpthread

all: multiclient stockclient stockserver

multiclient: multiclient.c csapp.c csapp.h
stockclient: stockclient.c csapp.c csapp.h
stockserver: stockserver.c echo.c csapp.c csapp.h account.c account.h transaction.c transaction.h
test_orderbook: test_orderbook.c orderbook.c orderbook.h account.h
	$(CC) $(CFLAGS) test_orderbook.c orderbook.c -o test_orderbook $(LDLIBS)

clean:
	rm -rf *~ multiclient stockclient stockserver *.o

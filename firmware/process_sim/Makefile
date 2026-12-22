MATIEC ?= /opt/matiec
OUT ?= ../../build/process
.PHONY: test
test:
	mkdir -p $(OUT)
	$(MATIEC)/iec2c -I $(MATIEC)/lib -T $(OUT) process.st
	$(CC) -std=gnu11 -O2 -I$(MATIEC)/lib/C -I$(OUT) trial.c -lm -o $(OUT)/trial
	$(OUT)/trial > $(OUT)/trials.csv

.PHONY: replay
replay: test
	$(CC) -std=gnu11 -O2 -I$(MATIEC)/lib/C -I$(OUT) replay.c -lm -o $(OUT)/replay

.PHONY: peer
peer: replay
	$(CC) -std=gnu11 -O2 -I$(MATIEC)/lib/C -I$(OUT) peer.c -lm -o $(OUT)/peer
	$(CC) -std=gnu11 -O2 -I$(MATIEC)/lib/C -I$(OUT) variable.c -lm -o $(OUT)/variable

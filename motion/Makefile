CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -std=c11
UPSTREAM = ../third_party/linuxcnc
BUILD = ../build/motion
.PHONY: all test
all: $(BUILD)/gantry
$(BUILD)/%: sim/%.c $(wildcard components/*.h) $(wildcard sim/shim/*.h) $(wildcard $(UPSTREAM)/*.[ch])
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -Isim/shim -Icomponents -I$(UPSTREAM) $< $(UPSTREAM)/simple_tp.c -lm -o $@
test: all
	$(CC) $(CFLAGS) -Icomponents sim/test_seam.c -lm -o $(BUILD)/test_seam
	$(BUILD)/test_seam

CC ?= cc
CFLAGS ?= -O2 -Wall -Wextra -std=c11
UPSTREAM = ../third_party/linuxcnc
BUILD = ../build/motion
.PHONY: all test
all: $(BUILD)/stream $(BUILD)/replay $(BUILD)/feedback $(BUILD)/metric $(BUILD)/shadow $(BUILD)/station $(BUILD)/gantry
$(BUILD)/%: sim/%.c $(wildcard linuxcnc/*.h) $(wildcard sim/shim/*.h) $(wildcard $(UPSTREAM)/*.[ch])
	mkdir -p $(BUILD)
	$(CC) $(CFLAGS) -Isim/shim -Ilinuxcnc -I$(UPSTREAM) $< $(UPSTREAM)/simple_tp.c -lm -o $@
test: all
	$(CC) $(CFLAGS) -Ilinuxcnc sim/test_offset.c -o $(BUILD)/test_offset
	$(BUILD)/test_offset
	$(CC) $(CFLAGS) -Ilinuxcnc sim/test_feedback.c -o $(BUILD)/test_feedback
	$(BUILD)/test_feedback
	$(CC) $(CFLAGS) -Ilinuxcnc sim/test_seam.c -lm -o $(BUILD)/test_seam
	$(BUILD)/test_seam

# Optional build-only check. No install or HAL connection.
HALCOMPILE ?= halcompile
LCNC_INCLUDE ?= /usr/include/linuxcnc
.PHONY: hal-check
hal-check:
	mkdir -p $(BUILD)
	$(HALCOMPILE) --preprocess --outfile=$(BUILD)/ow_track.c linuxcnc/ow_track.comp
	$(CC) -std=gnu11 -I$(LCNC_INCLUDE) -Ilinuxcnc -DRTAPI -D_GNU_SOURCE -DUSPACE -fPIC -shared $(BUILD)/ow_track.c -o $(BUILD)/ow_track.so -lm
	$(HALCOMPILE) --preprocess --outfile=$(BUILD)/ow_shadow.c linuxcnc/ow_shadow.comp
	$(CC) -std=gnu11 -I$(LCNC_INCLUDE) -Ilinuxcnc -DRTAPI -D_GNU_SOURCE -DUSPACE -fPIC -shared $(BUILD)/ow_shadow.c -o $(BUILD)/ow_shadow.so -lm

.PHONY: bench-check
bench-check: hal-check
	cd .. && python3 -m tools.hal_events > $(abspath $(BUILD))/ow_events.h
	$(HALCOMPILE) --preprocess --outfile=$(BUILD)/ow_fixture.c bench/ow_fixture.comp
	$(CC) -std=gnu11 -I$(LCNC_INCLUDE) -I$(BUILD) -DRTAPI -D_GNU_SOURCE -DUSPACE -fPIC -shared $(BUILD)/ow_fixture.c -o $(BUILD)/ow_fixture.so -lm

# SPDX-License-Identifier: Apache-2.0
# Host build of the Weld I/O Supervisor logic (no Arduino toolchain needed).
#
#   make test       build + run the unit tests (incl. 10k-sequence fuzz)
#   make sim        build test/wis_host_sim (used by tests/test_supervisor_client.py)
#   make ino-smoke  compile the real .ino against test/stub/Arduino.h and run
#                   setup()/loop() on the PC (glue + pin polarity check)
#   make sanitize   run the tests under AddressSanitizer + UBSan
#   make clean
#
# The core is additionally compiled with -Wconversion -Wshadow -Wpedantic,
# because silent integer conversions are a classic source of timer bugs.
CXX      ?= g++
CXXFLAGS ?= -std=c++17 -Wall -Wextra -Werror -O2
STRICT   := -Wpedantic -Wshadow -Wconversion -Wsign-conversion
BUILD    := build

CORE_SRC := src/wis_core.cpp
CORE_HDR := src/wis_core.h src/wis_analog.h

.PHONY: all test sim ino-smoke sanitize clean

all: test sim

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/wis_core.o: $(CORE_SRC) $(CORE_HDR) | $(BUILD)
	$(CXX) $(CXXFLAGS) $(STRICT) -c $(CORE_SRC) -o $@

$(BUILD)/test_wis_core: $(BUILD)/wis_core.o test/test_wis_core.cpp $(CORE_HDR)
	$(CXX) $(CXXFLAGS) -o $@ $(BUILD)/wis_core.o test/test_wis_core.cpp

test/wis_host_sim: $(BUILD)/wis_core.o test/wis_host_sim.cpp $(CORE_HDR)
	$(CXX) $(CXXFLAGS) -o $@ $(BUILD)/wis_core.o test/wis_host_sim.cpp

$(BUILD)/ino_smoke: weld_supervisor.ino test/ino_smoke.cpp test/stub/Arduino.h $(CORE_SRC) $(CORE_HDR) | $(BUILD)
	$(CXX) $(CXXFLAGS) -x c++ -Itest/stub -include test/stub/Arduino.h -o $@ \
	    test/ino_smoke.cpp $(CORE_SRC)

test: $(BUILD)/test_wis_core test/wis_host_sim $(BUILD)/ino_smoke
	./$(BUILD)/test_wis_core
	./$(BUILD)/ino_smoke

ino-smoke: $(BUILD)/ino_smoke
	./$(BUILD)/ino_smoke

sim: test/wis_host_sim

sanitize: | $(BUILD)
	$(CXX) -std=c++17 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined \
	    -fno-sanitize-recover=all -o $(BUILD)/test_wis_core_san $(CORE_SRC) test/test_wis_core.cpp
	./$(BUILD)/test_wis_core_san

clean:
	rm -rf $(BUILD) test/wis_host_sim

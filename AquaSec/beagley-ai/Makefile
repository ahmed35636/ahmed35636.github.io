CC ?= cc
CFLAGS ?= -O2 -g
WARN = -std=c11 -Wall -Wextra -Wpedantic -Werror -Wconversion
BUILD = build
LIB = $(BUILD)/libaquasec.so

.PHONY: all test clean
all: $(LIB)

$(BUILD):
	mkdir -p $@

$(LIB): hal/station.c hal/station.h | $(BUILD)
	$(CC) $(CFLAGS) $(WARN) -fPIC -shared -Wl,-z,relro,-z,now -o $@ $<

$(BUILD)/test_hal: tests/test_hal.c hal/station.c hal/station.h | $(BUILD)
	$(CC) $(CFLAGS) $(WARN) -Ihal tests/test_hal.c hal/station.c -o $@

$(BUILD)/test_io: tests/test_io.c hal/station.c hal/station.h | $(BUILD)
	$(CC) $(CFLAGS) $(WARN) -Ihal tests/test_io.c hal/station.c -o $@ \
	    -Wl,--wrap=open,--wrap=close,--wrap=glob,--wrap=globfree,--wrap=ioctl

test: $(LIB) $(BUILD)/test_hal $(BUILD)/test_io
	./$(BUILD)/test_io
	./$(BUILD)/test_hal
	cd .. && python3 -m unittest discover -s beagley-ai/tests -v

clean:
	rm -f $(LIB) $(BUILD)/test_hal $(BUILD)/test_io

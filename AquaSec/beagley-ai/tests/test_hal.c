#include "station.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>

int main(void)
{
    uint8_t tx[3];
    for (unsigned c = 0; c < 8; ++c) {
        assert(aq_command(c, tx) == 0);
        assert(tx[0] == (c < 4 ? 6 : 7));
        assert(tx[1] == (c % 4) * 64 && tx[2] == 0);
    }
    assert(aq_command(8, tx) == -EINVAL);
    for (unsigned n = 0; n < 4096; ++n) {
        uint8_t rx[] = {0xff, (uint8_t)(0xf0 | (n >> 8)), (uint8_t)n};
        assert(aq_decode(rx) == n);
    }
    uint16_t a = 41, b = 42, mask = 43;
    assert(aq_sample(&a, &b, &mask) == -ENODEV);
    assert(a == 41 && b == 42 && mask == 43);
    assert(aq_lamp(1) == -ENODEV);
    assert(aq_open("/dev/null") == -ENOTTY);
    assert(aq_open("/dev/null") == -ENOTTY);
    assert(aq_close() == 0);
    puts("PASS: 8 SPI commands, 4096 ADC values, device failure and cleanup");
    return 0;
}

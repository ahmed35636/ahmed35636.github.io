/* Exercise the compiled Linux driver against a fake kernel boundary.
 * No device nodes, hardware access or elevated privileges are needed. */
#define _GNU_SOURCE
#include "station.h"
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <linux/gpio.h>
#include <linux/spi/spidev.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>

static const char *const names[] = {
    "GPIO27", "GPIO25", "GPIO24", "GPIO23", "GPIO22", "GPIO17"
};
enum { SPI = 10, CHIP = 11, BASE = 20 };
static bool used[32];
static unsigned gpio, lamp;
static int fail_line = -1;
static bool short_spi, duplicate;

int __wrap_open(const char *path, int flags, ...)
{
    assert(flags & O_CLOEXEC);
    int fd = !strcmp(path, "/dev/spidev0.0") ? SPI : CHIP;
    if (fd == CHIP) assert(!strcmp(path, "/dev/gpiochip3"));
    assert(!used[fd]);
    used[fd] = true;
    return fd;
}

int __wrap_close(int fd)
{
    assert(used[fd]);
    used[fd] = false;
    return 0;
}

int __wrap_glob(const char *pattern, int flags, int (*err)(const char *, int), glob_t *out)
{
    (void)pattern; (void)flags; (void)err;
    static char *paths[] = {"/dev/gpiochip3", NULL};
    out->gl_pathv = paths;
    out->gl_pathc = 1;
    return 0;
}

void __wrap_globfree(glob_t *list) { (void)list; }

int __wrap_ioctl(int fd, unsigned long op, ...)
{
    va_list ap;
    va_start(ap, op);
    void *ptr = va_arg(ap, void *);
    va_end(ap);
    assert(used[fd]);
    if (fd == SPI) {
        if (op == SPI_IOC_WR_MODE) { assert(*(uint8_t *)ptr == SPI_MODE_0); return 0; }
        if (op == SPI_IOC_WR_BITS_PER_WORD) { assert(*(uint8_t *)ptr == 8); return 0; }
        if (op == SPI_IOC_WR_MAX_SPEED_HZ) { assert(*(uint32_t *)ptr == 500000); return 0; }
        assert(op == SPI_IOC_MESSAGE(1));
        struct spi_ioc_transfer *tr = ptr;
        assert(tr->len == 3 && tr->bits_per_word == 8 && tr->speed_hz == 500000);
        const uint8_t *tx = (const uint8_t *)(uintptr_t)tr->tx_buf;
        uint8_t *rx = (uint8_t *)(uintptr_t)tr->rx_buf;
        assert(tx[0] == 6 && (tx[1] == 0 || tx[1] == 64) && tx[2] == 0);
        unsigned value = tx[1] == 0 ? 0x321u : 0xabcu;
        rx[1] = (uint8_t)(value >> 8);
        rx[2] = (uint8_t)value;
        return short_spi ? 2 : 3;
    }
    if (fd == CHIP) {
        if (op == GPIO_GET_CHIPINFO_IOCTL) {
            ((struct gpiochip_info *)ptr)->lines = duplicate ? 7u : 6u;
            return 0;
        }
        if (op == GPIO_V2_GET_LINEINFO_IOCTL) {
            struct gpio_v2_line_info *info = ptr;
            strcpy(info->name, names[info->offset % 6]);
            return 0;
        }
        assert(op == GPIO_V2_GET_LINE_IOCTL);
        struct gpio_v2_line_request *r = ptr;
        int k = (int)r->offsets[0];
        assert(r->num_lines == 1 && k >= 0 && k < 6);
        if (fail_line == k) { errno = EBUSY; return -1; }
        if (k == 5) {
            assert(r->config.flags == GPIO_V2_LINE_FLAG_OUTPUT);
            assert(r->config.num_attrs == 1 && r->config.attrs[0].attr.values == 0);
            lamp = 0;
        } else {
            assert(r->config.flags == (GPIO_V2_LINE_FLAG_INPUT |
                   (k ? GPIO_V2_LINE_FLAG_ACTIVE_LOW : 0)));
        }
        r->fd = BASE + k;
        used[r->fd] = true;
        return 0;
    }
    struct gpio_v2_line_values *v = ptr;
    assert(v->mask == 1);
    if (fd == BASE + 5) {
        assert(op == GPIO_V2_LINE_SET_VALUES_IOCTL);
        lamp = (unsigned)v->bits;
    } else {
        assert(op == GPIO_V2_LINE_GET_VALUES_IOCTL);
        v->bits = (gpio >> (fd - BASE)) & 1u;
    }
    return 0;
}

static void closed(void)
{
    for (int i = 0; i < 32; ++i) assert(!used[i]);
}

int main(void)
{
    const char *device = "/dev/spidev0.0";
    duplicate = true;
    assert(aq_open(device) == -EEXIST);
    closed();
    duplicate = false;
    for (fail_line = 0; fail_line < 6; ++fail_line) {
        assert(aq_open(device) == -EBUSY);
        closed();
    }
    fail_line = -1;
    assert(aq_open(device) == 0 && lamp == 0);
    assert(aq_open(device) == -EBUSY);
    uint16_t a, b, contacts;
    for (gpio = 0; gpio < 32; ++gpio) {
        assert(aq_sample(&a, &b, &contacts) == 0);
        assert(a == 0x321 && b == 0xabc && contacts == gpio);
    }
    assert(aq_lamp(1) == 0 && lamp == 1);
    short_spi = true;
    a = 9; b = 10; contacts = 11;
    assert(aq_sample(&a, &b, &contacts) == -EIO && lamp == 0);
    assert(a == 9 && b == 10 && contacts == 11);
    assert(aq_lamp(1) == 0 && aq_close() == 0 && lamp == 0);
    closed();
    puts("PASS: mocked GPIO/SPI, 32 contact masks, short transfer, duplicate/busy lines, teardown");
}

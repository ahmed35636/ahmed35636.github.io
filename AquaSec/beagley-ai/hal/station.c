/* BeagleY-AI bench only. The sole digital output is the P-101 indicator. */
#define _GNU_SOURCE
#include "station.h"
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <linux/gpio.h>
#include <linux/spi/spidev.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

enum { PROOF, HIGH, STOP, RESET, START, LAMP, COUNT };
static const char *const names[COUNT] = {
    "GPIO27", "GPIO25", "GPIO24", "GPIO23", "GPIO22", "GPIO17"
};
static int lines[COUNT] = {-1, -1, -1, -1, -1, -1};
static int spi = -1;
static const uint32_t speed = 500000;

int aq_command(unsigned channel, uint8_t bytes[3])
{
    if (channel > 7 || !bytes) return -EINVAL;
    bytes[0] = (uint8_t)(0x06u | (channel >> 2));
    bytes[1] = (uint8_t)((channel & 3u) << 6);
    bytes[2] = 0;
    return 0;
}

uint16_t aq_decode(const uint8_t bytes[3])
{
    return (uint16_t)(((bytes[1] & 0x0fu) << 8) | bytes[2]);
}

static int adc(unsigned channel, uint16_t *value)
{
    uint8_t tx[3], rx[3] = {0};
    int rc = aq_command(channel, tx);
    if (rc) return rc;
    /* One SPI message keeps CS asserted across the command and data. */
    struct spi_ioc_transfer tr = {
        .tx_buf = (uintptr_t)tx, .rx_buf = (uintptr_t)rx,
        .len = sizeof(tx), .speed_hz = speed, .bits_per_word = 8
    };
    rc = ioctl(spi, SPI_IOC_MESSAGE(1), &tr);
    if (rc < 0) return -errno;
    if (rc != 3) return -EIO;
    *value = aq_decode(rx);
    return 0;
}

struct location { const char *device; unsigned offset; };

/* Resolve HAT line names, never legacy global GPIO numbers. */
static int find_lines(const glob_t *chips, struct location loc[COUNT])
{
    for (size_t i = 0; i < chips->gl_pathc; ++i) {
        const char *path = chips->gl_pathv[i];
        int fd = open(path, O_RDONLY | O_CLOEXEC);
        if (fd < 0) return -errno;
        struct gpiochip_info chip = {0};
        int rc = ioctl(fd, GPIO_GET_CHIPINFO_IOCTL, &chip) < 0 ? -errno : 0;
        for (unsigned j = 0; !rc && j < chip.lines; ++j) {
            struct gpio_v2_line_info info = {.offset = j};
            if (ioctl(fd, GPIO_V2_GET_LINEINFO_IOCTL, &info) < 0) {
                rc = -errno;
                break;
            }
            for (int k = 0; k < COUNT; ++k) {
                if (strncmp(info.name, names[k], sizeof(info.name))) continue;
                if (loc[k].device) { rc = -EEXIST; break; }
                loc[k] = (struct location){path, j};
            }
        }
        close(fd);
        if (rc) return rc;
    }
    for (int k = 0; k < COUNT; ++k)
        if (!loc[k].device) return -ENODEV;
    return 0;
}

static int request_lines(void)
{
    glob_t chips = {0};
    struct location loc[COUNT] = {0};
    int rc = glob("/dev/gpiochip[0-9]*", 0, NULL, &chips) ? -ENODEV : 0;
    if (!rc) rc = find_lines(&chips, loc);
    for (int k = 0; !rc && k < COUNT; ++k) {
        int fd = open(loc[k].device, O_RDONLY | O_CLOEXEC);
        if (fd < 0) { rc = -errno; break; }
        struct gpio_v2_line_request req = {0};
        req.offsets[0] = loc[k].offset;
        req.num_lines = 1;
        snprintf(req.consumer, sizeof(req.consumer), "aquasec-%s", names[k]);
        if (k == LAMP) {
            req.config.flags = GPIO_V2_LINE_FLAG_OUTPUT;
            req.config.num_attrs = 1;
            req.config.attrs[0].attr.id = GPIO_V2_LINE_ATTR_ID_OUTPUT_VALUES;
            req.config.attrs[0].attr.values = 0;
            req.config.attrs[0].mask = 1;
        } else {
            req.config.flags = GPIO_V2_LINE_FLAG_INPUT;
            if (k != PROOF) req.config.flags |= GPIO_V2_LINE_FLAG_ACTIVE_LOW;
        }
        if (ioctl(fd, GPIO_V2_GET_LINE_IOCTL, &req) < 0) rc = -errno;
        else lines[k] = req.fd;
        close(fd);
    }
    globfree(&chips);
    return rc;
}

int aq_lamp(int on)
{
    if (lines[LAMP] < 0) return -ENODEV;
    if (on != 0 && on != 1) return -EINVAL;
    struct gpio_v2_line_values v = {.bits = (unsigned)on, .mask = 1};
    return ioctl(lines[LAMP], GPIO_V2_LINE_SET_VALUES_IOCTL, &v) < 0 ? -errno : 0;
}

int aq_close(void)
{
    int rc = lines[LAMP] >= 0 ? aq_lamp(0) : 0;
    for (int k = COUNT - 1; k >= 0; --k) {
        if (lines[k] >= 0) close(lines[k]);
        lines[k] = -1;
    }
    if (spi >= 0) close(spi);
    spi = -1;
    return rc;
}

int aq_open(const char *device)
{
    if (spi >= 0) return -EBUSY;
    if (!device || !*device) return -EINVAL;
    spi = open(device, O_RDWR | O_CLOEXEC);
    if (spi < 0) return -errno;
    uint8_t mode = SPI_MODE_0, bits = 8;
    int rc = 0;
    if (ioctl(spi, SPI_IOC_WR_MODE, &mode) < 0 ||
        ioctl(spi, SPI_IOC_WR_BITS_PER_WORD, &bits) < 0 ||
        ioctl(spi, SPI_IOC_WR_MAX_SPEED_HZ, &speed) < 0) rc = -errno;
    if (!rc) rc = request_lines();
    if (rc) aq_close();
    return rc;
}

int aq_sample(uint16_t *level_raw, uint16_t *source_raw, uint16_t *contacts)
{
    if (spi < 0 || lines[LAMP] < 0) return -ENODEV;
    if (!level_raw || !source_raw || !contacts) return -EINVAL;
    uint16_t level = 0, source = 0, mask = 0;
    int rc = adc(0, &level);
    if (!rc) rc = adc(1, &source);
    for (int k = 0; !rc && k < LAMP; ++k) {
        struct gpio_v2_line_values v = {.mask = 1};
        if (ioctl(lines[k], GPIO_V2_LINE_GET_VALUES_IOCTL, &v) < 0) rc = -errno;
        else if (v.bits & 1u) mask |= (uint16_t)(1u << k);
    }
    if (rc) {
        (void)aq_lamp(0);
        return rc;
    }
    *level_raw = level;
    *source_raw = source;
    *contacts = mask;
    return 0;
}

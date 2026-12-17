#ifndef AQUASEC_STATION_H
#define AQUASEC_STATION_H

#include <stdint.h>

/* One owner per process. All operations return 0 or a negative errno. */
int aq_open(const char *spi_device);
int aq_sample(uint16_t *level_raw, uint16_t *source_raw, uint16_t *contacts);
int aq_lamp(int on);
int aq_close(void);

/* Pure functions used by both the SPI path and the host test harness. */
int aq_command(unsigned channel, uint8_t bytes[3]);
uint16_t aq_decode(const uint8_t bytes[3]);
#endif

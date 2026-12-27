// Radio beacon, version 1. ground/beacon.py documents every field.
#ifndef BEACON_H
#define BEACON_H
#include <stdint.h>

#define BEACON_SIZE 45
enum { BEACON_FIX = 1, BEACON_OUTSIDE = 2, BEACON_BOARD = 4, BEACON_PRESSURE = 8,
       BEACON_BATTERY = 16, BEACON_FPGA = 32,
       BEACON_CARD = 64 };                    // the memory card is taking data

typedef struct {
    uint8_t valid;
    uint32_t counter, time;
    int32_t lat_e7, lon_e7, alt_cm;
    int16_t outside_cc, board_cc;
    uint32_t pressure_pa;
    uint16_t battery_mv;
    uint8_t fpga_flags, fpga_resets;         // 0 to 15 each. The resets are always sent
    uint32_t fpga_seq, fpga_interval;
} beacon_t;

#ifdef __cplusplus
extern "C" {
#endif
uint16_t beacon_crc16(const uint8_t *p, int n);
// Fields whose valid bit is clear are sent as zero, whatever they hold.
void beacon_encode(const beacon_t *b, uint8_t out[BEACON_SIZE]);
#ifdef __cplusplus
}
#endif
#endif

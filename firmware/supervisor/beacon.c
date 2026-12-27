#include "beacon.h"

static uint8_t *put(uint8_t *p, uint32_t v, int bytes) {
    while (bytes--) *p++ = (uint8_t)(v >> (8 * bytes));
    return p;
}

uint16_t beacon_crc16(const uint8_t *p, int n) {
    uint16_t crc = 0xFFFF;
    while (n--) {
        crc ^= (uint16_t)(*p++ << 8);
        for (int i = 0; i < 8; i++)
            crc = (uint16_t)((crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1);
    }
    return crc;
}

void beacon_encode(const beacon_t *b, uint8_t out[BEACON_SIZE]) {
#define IF(bit, value) ((b->valid & (bit)) ? (uint32_t)(value) : 0u)
    uint8_t *p = out;
    p = put(p, 0xA55B01, 3);
    p = put(p, b->valid, 1);
    p = put(p, b->counter, 4);
    p = put(p, IF(BEACON_FIX, b->time), 4);
    p = put(p, IF(BEACON_FIX, b->lat_e7), 4);
    p = put(p, IF(BEACON_FIX, b->lon_e7), 4);
    p = put(p, IF(BEACON_FIX, b->alt_cm), 4);
    p = put(p, IF(BEACON_OUTSIDE, b->outside_cc), 2);
    p = put(p, IF(BEACON_BOARD, b->board_cc), 2);
    p = put(p, IF(BEACON_PRESSURE, b->pressure_pa), 4);
    p = put(p, IF(BEACON_BATTERY, b->battery_mv), 2);
    p = put(p, (uint32_t)(b->fpga_resets < 15 ? b->fpga_resets : 15) << 4 | IF(BEACON_FPGA, b->fpga_flags & 15), 1);
    p = put(p, IF(BEACON_FPGA, b->fpga_seq), 4);
    p = put(p, IF(BEACON_FPGA, b->fpga_interval), 4);
    put(p, beacon_crc16(out, BEACON_SIZE - 2), 2);
#undef IF
}

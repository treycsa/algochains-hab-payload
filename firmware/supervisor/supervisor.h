// Flight supervisor logic, free of any board code so that it can be tested on a
// computer. The board program feeds it bytes, readings and a millisecond clock.
#ifndef SUPERVISOR_H
#define SUPERVISOR_H
#include "beacon.h"

#define BEACON_EVERY_MS   10000u
#define FPGA_SILENT_MS    30000u   // three missed 10 s heartbeats, plan section 3.5
#define STALE_MS          30000u   // older readings are left out of the beacon

enum { SUPERVISOR_BEACON = 1, SUPERVISOR_RESET_FPGA = 2 };

typedef struct { uint32_t at; uint8_t seen; } supervisor_age_t;

typedef struct {
    beacon_t now;
    supervisor_age_t fix, outside, board, pressure, battery, fpga;
    uint32_t last_beacon, fpga_watch, fpga_resets;
    uint8_t fpga_buf[20], fpga_len;
    uint8_t gps_buf[100], gps_len;
} supervisor_t;

#ifdef __cplusplus
extern "C" {
#endif
void supervisor_init(supervisor_t *s, uint32_t now_ms);
void supervisor_fpga_byte(supervisor_t *s, uint8_t byte, uint32_t now_ms);
void supervisor_gps_byte(supervisor_t *s, uint8_t byte, uint32_t now_ms);   // UBX NAV-PVT
// Readings outside the sensor's rated range are ignored, not sent.
void supervisor_outside(supervisor_t *s, float celsius, uint32_t now_ms);
void supervisor_board(supervisor_t *s, float celsius, uint32_t now_ms);
void supervisor_pressure(supervisor_t *s, float pascal, uint32_t now_ms);
void supervisor_battery(supervisor_t *s, float volts, uint32_t now_ms);
// Call often. Returns SUPERVISOR_ bits; with SUPERVISOR_BEACON, out holds a beacon.
int supervisor_poll(supervisor_t *s, uint32_t now_ms, uint8_t out[BEACON_SIZE]);
// Message that puts a u-blox M10 in its airborne (<4 g) mode. Without it the
// receiver assumes ground use and can stop reporting at altitude. Send it at
// every power-up and check for the receiver's UBX-ACK-ACK. Returns the length.
int supervisor_gps_airborne(uint8_t out[17]);
#ifdef __cplusplus
}
#endif
#endif

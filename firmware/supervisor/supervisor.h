// Flight supervisor logic, free of any board code so that it can be tested on a
// computer. The board program feeds it bytes, readings and a millisecond clock.
#ifndef SUPERVISOR_H
#define SUPERVISOR_H
#include "beacon.h"

#define BEACON_EVERY_MS   10000u
#define FPGA_SILENT_MS    30000u   // three missed 10 s heartbeats, plan section 3.5
#define FPGA_TRIES        10u      // resets in a row without an answer. Then its data wire is
                                   // the likelier fault, and it is left on
#define WIRES_SILENT_MS   60000u   // nothing on the shared Qwiic wires has answered, or no
                                   // report has come from the GPS receiver
#define GPS_DOUBLINGS     3u       // each reset for the GPS receiver alone that brings no position
                                   // doubles the wait for the next one, up to 8 minutes
#define GPS_SETUP_EVERY_MS 5000u  // until the receiver confirms and reports
#define STALE_MS          30000u   // older readings are left out of the beacon

enum { SUPERVISOR_BEACON = 1, SUPERVISOR_RESET_FPGA = 2, SUPERVISOR_SETUP_GPS = 4, SUPERVISOR_RESET_WIRES = 8 };

typedef struct { uint32_t at; uint8_t seen; } supervisor_age_t;

typedef struct {
    beacon_t now;
    supervisor_age_t fix, outside, board, pressure, battery, fpga, gps_report;
    uint32_t last_beacon, fpga_watch, wires_watch, gps_watch, gps_setup_at;
    uint8_t fpga_tries, gps_tries, card;
    uint8_t fpga_buf[20], fpga_len;
    uint8_t gps_buf[100], gps_len;
    uint8_t gps_tail[10], gps_set_up;
} supervisor_t;

#ifdef __cplusplus
extern "C" {
#endif
void supervisor_init(supervisor_t *s, uint32_t now_ms);
void supervisor_fpga_byte(supervisor_t *s, uint8_t byte, uint32_t now_ms);
void supervisor_gps_byte(supervisor_t *s, uint8_t byte, uint32_t now_ms);   // UBX NAV-PVT
// Readings outside the sensor's rated range are ignored, not sent. The outside
// probe is allowed down to -120 C. A BME280 stops at -40 C: check before calling.
void supervisor_outside(supervisor_t *s, float celsius, uint32_t now_ms);
void supervisor_board(supervisor_t *s, float celsius, uint32_t now_ms);
void supervisor_pressure(supervisor_t *s, float pascal, uint32_t now_ms);
void supervisor_battery(supervisor_t *s, float volts, uint32_t now_ms);
void supervisor_wires(supervisor_t *s, uint32_t now_ms);     // something on the Qwiic wires answered
void supervisor_card(supervisor_t *s, uint8_t working);
// Call often. Returns SUPERVISOR_ bits; with SUPERVISOR_BEACON, out holds a beacon.
int supervisor_poll(supervisor_t *s, uint32_t now_ms, uint8_t out[BEACON_SIZE]);
#define GPS_SETUP_SIZE 32
// Message to send to the u-blox M10 (I2C) on SUPERVISOR_SETUP_GPS: airborne
// (<4 g) mode, NAV-PVT reports on, NMEA off. Without airborne mode the receiver
// assumes ground use and can stop reporting at altitude. The setting is lost
// when the receiver loses power, so it is asked for again when reports stop.
void supervisor_gps_setup(uint8_t out[GPS_SETUP_SIZE]);
#ifdef __cplusplus
}
#endif
#endif

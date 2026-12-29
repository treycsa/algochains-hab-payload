// Sends radio beacons through a RockBLOCK 9603 satellite modem. No board code,
// so that it can be tested on a computer. Commands and limits are from
// https://docs.groundcontrol.com/iot/rockblock/user-manual/at-commands
//
// Every message costs credits, so the number sent is limited. A restart starts
// the count again.
#ifndef SATELLITE_H
#define SATELLITE_H
#include "seal.h"

#define SATELLITE_OUT        (SEAL_BEACON + 2)
#if BEACON_SIZE != 45 || SEAL_SIZE != 5
#error "satellite.c asks the modem for 45 or 50 bytes"
#endif
#define SATELLITE_EVERY_MS   300000u    // plan section 3.2: one message per 5 minutes,
#define SATELLITE_HIGH_MS    120000u    // or per 2 minutes above 25 km
#define SATELLITE_HIGH_CM    2500000
#define SATELLITE_SLOW_AFTER 100u       // then one per 30 minutes, to help recovery
#define SATELLITE_SLOW_MS    1800000u
#define SATELLITE_MOST       150u
#define SATELLITE_FIX_MS     30000u     // the first message of a start waits so much longer for a position
#define SATELLITE_AGAIN_MS   60000u     // after it, if it had none

typedef struct {
    uint8_t state, ready, len, failures, placed, size;
    char line[64];
    uint32_t since, wait_from, wait_ms, random;
    uint32_t sent, sent_again;      // messages delivered, counted twice
    uint32_t failed;                // attempts that failed
    int last_status;                // last +SBDIX status, or -1 when there was none
} satellite_t;

#ifdef __cplusplus
extern "C" {
#endif
void satellite_init(satellite_t *s, uint32_t now_ms);
void satellite_byte(satellite_t *s, uint8_t byte, uint32_t now_ms);   // from the modem
// Call often with the newest beacon, or null before the first. Returns how many
// bytes of out to write to the modem.
int satellite_poll(satellite_t *s, const uint8_t *beacon, uint32_t now_ms, uint8_t out[SATELLITE_OUT]);
#ifdef __cplusplus
}
#endif
#endif

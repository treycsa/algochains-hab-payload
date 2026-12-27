// Timer for a second, independent payload cut-down. No board code, so that it can
// be tested on a computer. It shares nothing with the flight computer.
//
// A pull pin keeps it safe. When the pin has been out for 10 s the time starts, and
// putting the pin back no longer stops it. Progress is kept in permanent memory, so
// a restart in flight (cold cells, or the load of the hot wire) carries on where it
// was, at most 15 s behind. To start over on the ground: pin in, switch on, and wait
// 60 s until the light gives single blinks. Two blinks mean that it still holds the
// old time: never launch like that.
#ifndef CUTTER_H
#define CUTTER_H
#include <stdint.h>

#define CUTTER_MAX_MINUTES 240
#define CUTTER_TICKS_A_MINUTE 4         // one byte of memory for each tick, then one for each pulse
#define CUTTER_TICK_MS     (60000u / CUTTER_TICKS_A_MINUTE)
#define CUTTER_PULSES      6
#define CUTTER_ON_MS       10000u       // a guess until the wire has been tested cold
#define CUTTER_OFF_MS      20000u
#define CUTTER_PIN_MS      10000u
#define CUTTER_CLEAR_MS    60000u       // long, so that a pin wire that shorts as the board restarts does not clear a flight
#define CUTTER_MEMORY      (1 + CUTTER_MAX_MINUTES * CUTTER_TICKS_A_MINUTE + CUTTER_PULSES)

enum { CUTTER_SAFE, CUTTER_COUNTING, CUTTER_CUTTING, CUTTER_DONE };

typedef struct {
    uint8_t (*get)(uint16_t address);
    void (*set)(uint16_t address, uint8_t value);
    uint32_t at, pin_at;
    uint16_t ticks, cut_after;
    uint8_t pulses, state, pin_was, wire, started_up;
} cutter_t;

#ifdef __cplusplus
extern "C" {
#endif
// cut_after: minutes from pulling the pin to the cut, 1 to CUTTER_MAX_MINUTES.
// Returns 0, and never cuts, if it is out of range.
int cutter_init(cutter_t *c, uint8_t (*get)(uint16_t), void (*set)(uint16_t, uint8_t), uint16_t cut_after, uint8_t pin_in, uint32_t now_ms);
// Call often. Returns 1 while the wire must be on.
int cutter_poll(cutter_t *c, uint8_t pin_in, uint32_t now_ms);
#ifdef __cplusplus
}
#endif
#endif

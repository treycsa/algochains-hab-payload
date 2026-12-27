#include "cutter.h"

// Each byte is written once per flight: 0xFF is empty, 0 is used. Counting the used
// ones gives the progress, and one write cut short loses a minute at most.
static uint8_t used(cutter_t *c, uint16_t from, uint16_t size) {
    uint8_t n = 0;
    for (uint16_t i = 0; i < size; i++) n = (uint8_t)(n + (c->get((uint16_t)(from + i)) == 0));
    return n;
}

static void mark(cutter_t *c, uint16_t from, uint16_t size) {
    for (uint16_t i = 0; i < size; i++)
        if (c->get((uint16_t)(from + i)) != 0) { c->set((uint16_t)(from + i), 0); return; }
}

static void clear(cutter_t *c) {
    for (uint16_t i = 0; i < CUTTER_MAX_MINUTES + 1 + CUTTER_PULSES; i++)
        if (c->get(i) != 0xFF) c->set(i, 0xFF);
}

// Memory: byte 0 says that the time has started, then the minutes, then the pulses.
int cutter_init(cutter_t *c, uint8_t (*get)(uint16_t), void (*set)(uint16_t, uint8_t), uint16_t cut_after, uint8_t pin_in, uint32_t now) {
    c->get = get;
    c->set = set;
    c->at = now;
    c->wire = 0;
    c->pin_was = pin_in;
    c->started_up = pin_in;             // only a pin that is in from the start can clear a flight
    c->cut_after = (uint8_t)cut_after;
    c->state = CUTTER_DONE;
    c->minutes = c->pulses = 0;
    if (cut_after < 1 || cut_after > CUTTER_MAX_MINUTES) return 0;
    c->minutes = used(c, 1, CUTTER_MAX_MINUTES);
    c->pulses = used(c, 1 + CUTTER_MAX_MINUTES, CUTTER_PULSES);
    c->state = get(0) == 0 ? CUTTER_COUNTING : CUTTER_SAFE;
    return 1;
}

int cutter_poll(cutter_t *c, uint8_t pin_in, uint32_t now) {
    if (c->state == CUTTER_DONE) return 0;
    if (c->started_up || c->state == CUTTER_SAFE) {
        if (pin_in != c->pin_was) {
            c->pin_was = pin_in;
            c->at = now;
            c->started_up = 0;
        }
        if (now - c->at < CUTTER_PIN_MS) return 0;
        if (pin_in) {                   // held in since power-up, or never pulled
            if (c->started_up) clear(c);
            c->minutes = c->pulses = c->started_up = 0;
            c->state = CUTTER_SAFE;
            return 0;
        }
        if (c->state == CUTTER_SAFE) {
            clear(c);
            c->set(0, 0);
            c->minutes = c->pulses = 0;
            c->state = CUTTER_COUNTING;
            c->at = now;
        }
        return 0;
    }
    if (c->state == CUTTER_COUNTING) {
        if (c->minutes >= c->cut_after) {
            c->state = CUTTER_CUTTING;
            c->at = now - CUTTER_OFF_MS;
        } else {
            if (now - c->at >= 60000u) {
                c->at += 60000u;
                c->minutes++;
                mark(c, 1, CUTTER_MAX_MINUTES);
            }
            return 0;
        }
    }
    if (c->wire) {
        if (now - c->at >= CUTTER_ON_MS) { c->wire = 0; c->at = now; }
    } else if (c->pulses >= CUTTER_PULSES) {
        c->state = CUTTER_DONE;
    } else if (now - c->at >= CUTTER_OFF_MS) {
        c->pulses++;                    // counted first: a wire that resets the board cannot do so forever
        mark(c, 1 + CUTTER_MAX_MINUTES, CUTTER_PULSES);
        c->wire = 1;
        c->at = now;
    }
    return c->wire;
}

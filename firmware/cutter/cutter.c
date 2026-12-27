#include "cutter.h"

// Each byte is written once per flight: 0xFF is empty, 0 is used. Counting the used
// ones gives the progress, and one write cut short loses one tick at most.
enum { TICKS = CUTTER_MAX_MINUTES * CUTTER_TICKS_A_MINUTE };

static uint16_t used(cutter_t *c, uint16_t from, uint16_t size) {
    uint16_t n = 0;
    for (uint16_t i = 0; i < size; i++) n = (uint16_t)(n + (c->get((uint16_t)(from + i)) == 0));
    return n;
}

static void mark(cutter_t *c, uint16_t from, uint16_t size) {
    for (uint16_t i = 0; i < size; i++)
        if (c->get((uint16_t)(from + i)) != 0) { c->set((uint16_t)(from + i), 0); return; }
}

static void clear(cutter_t *c) {
    for (uint16_t i = 0; i < CUTTER_MEMORY; i++)
        if (c->get(i) != 0xFF) c->set(i, 0xFF);
    c->ticks = c->pulses = 0;
}

// Memory: byte 0 says that the time has started, then the ticks, then the pulses.
int cutter_init(cutter_t *c, uint8_t (*get)(uint16_t), void (*set)(uint16_t, uint8_t), uint16_t cut_after, uint8_t pin_in, uint32_t now) {
    c->get = get;
    c->set = set;
    c->at = c->pin_at = now;
    c->wire = 0;
    c->pin_was = pin_in;
    c->started_up = pin_in;             // only a pin that is in from the start can clear a flight
    c->state = CUTTER_DONE;
    c->ticks = c->pulses = c->cut_after = 0;
    if (cut_after < 1 || cut_after > CUTTER_MAX_MINUTES) return 0;
    c->cut_after = (uint16_t)(cut_after * CUTTER_TICKS_A_MINUTE);
    c->ticks = used(c, 1, TICKS);
    c->pulses = (uint8_t)used(c, 1 + TICKS, CUTTER_PULSES);
    c->state = get(0) == 0 ? CUTTER_COUNTING : CUTTER_SAFE;
    return 1;
}

int cutter_poll(cutter_t *c, uint8_t pin_in, uint32_t now) {
    if (c->state == CUTTER_DONE) return 0;
    if (pin_in != c->pin_was) {
        c->pin_was = pin_in;
        c->pin_at = now;
        c->started_up = 0;
    }
    if (c->started_up && now - c->pin_at >= CUTTER_CLEAR_MS) {
        clear(c);
        c->started_up = 0;
        c->state = CUTTER_SAFE;
    }
    if (c->state == CUTTER_SAFE) {
        if (pin_in || now - c->pin_at < CUTTER_PIN_MS) return 0;
        clear(c);
        c->set(0, 0);
        c->state = CUTTER_COUNTING;
        c->at = now;
        return 0;
    }
    if (c->state == CUTTER_COUNTING) {
        if (now - c->at >= CUTTER_TICK_MS && c->ticks < c->cut_after) {
            c->at += CUTTER_TICK_MS;
            c->ticks++;
            mark(c, 1, TICKS);
        }
        // A pin that has been in since power-up may be a crew clearing it: count on, but do not cut.
        if (c->ticks < c->cut_after || c->started_up) return 0;
        c->state = CUTTER_CUTTING;
        c->at = now - CUTTER_OFF_MS;
    }
    if (c->wire) {
        if (now - c->at >= CUTTER_ON_MS) { c->wire = 0; c->at = now; }
    } else if (c->pulses >= CUTTER_PULSES) {
        c->state = CUTTER_DONE;
    } else if (now - c->at >= CUTTER_OFF_MS) {
        c->pulses++;                    // counted first: a wire that resets the board cannot do so forever
        mark(c, 1 + TICKS, CUTTER_PULSES);
        c->wire = 1;
        c->at = now;
    }
    return c->wire;
}

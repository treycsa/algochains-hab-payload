#include "radio.h"
#include <string.h>

// Each beacon starts with a reset and the full setup, so a chip that lost its
// settings is wrong for one beacon at most.
enum { IDLE, STANDBY, TCXO, CLEAR, CALIBRATE, IMAGE, SWITCH, LORA, FREQUENCY, AMPLIFIER, POWER,
       READ_CLAMP, WRITE_CLAMP, MODULATION, READ_500K, WRITE_500K, PACKET, EVENTS, BASE,
       WRITE_DATA, READ_DATA, ERRORS, SEND, WAIT };
enum { BUSY_MS = 100, POLL_MS = 20, SEND_MS = 2000 };

int radio_init(radio_t *r, const radio_config_t *c) {
    memset(r, 0, sizeof *r);
    r->config = *c;
    r->usable = c->hz >= RADIO_LOW_HZ && c->hz <= RADIO_HIGH_HZ && c->dbm >= -9 && c->dbm <= RADIO_MOST_DBM
             && (c->tcxo <= 7 || c->tcxo == RADIO_NO_TCXO) && c->dio2_switch <= 1;
    return r->usable;
}

static void fail(radio_t *r) {
    r->failed++;
    r->step = IDLE;
}

#define COMMAND(...) do { static const uint8_t c[] = {__VA_ARGS__}; memcpy(out, c, n = sizeof c); } while (0)

int radio_poll(radio_t *r, const uint8_t *beacon, int busy, uint32_t now, uint8_t out[RADIO_OUT]) {
    size_t n = 0;
    if (!r->usable) return 0;
    if (r->step == IDLE) {
        if (!beacon || (r->tried && now - r->started < RADIO_EVERY_MS)) return 0;
        size_t size = (size_t)seal_length(beacon);
        if (r->tried && !memcmp(beacon, r->beacon, size)) return 0;
        memcpy(r->beacon, beacon, size);
        r->tried = 1;
        r->started = r->since = now;
        r->step = STANDBY;
        r->asked = 0;
        return RADIO_RESET;
    }
    if (r->asked) { fail(r); return 0; }                                // the last reply never came
    if (r->step == WAIT) {
        if (now - r->since >= SEND_MS) { fail(r); return 0; }           // the chip should have stopped by itself
        if (busy || (now - r->since) % POLL_MS) return 0;
    } else if (busy || now == r->since) {                               // 1 ms for BUSY to rise
        if (now - r->since >= BUSY_MS) fail(r);
        return 0;
    }
    if (r->step == TCXO && r->config.tcxo == RADIO_NO_TCXO) r->step = CLEAR;
    if (r->step == SWITCH && !r->config.dio2_switch) r->step = LORA;
    size_t size = (size_t)seal_length(r->beacon);
    switch (r->step) {
    case STANDBY:    COMMAND(0x80, 0); break;
    case TCXO:       COMMAND(0x97, 0, 0, 0x01, 0x40); out[1] = r->config.tcxo; break;   // 5 ms to settle
    case CLEAR:      COMMAND(0x07, 0, 0); break;                        // the clock fault that a TCXO causes at reset
    case CALIBRATE:  COMMAND(0x89, 0x7F); break;
    case IMAGE:      COMMAND(0x98, 0xE1, 0xE9); break;                  // 902 to 928 MHz
    case SWITCH:     COMMAND(0x9D, 1); break;
    case LORA:       COMMAND(0x8A, 1); break;
    case FREQUENCY: {
        uint32_t f = (uint32_t)(((uint64_t)r->config.hz << 14) / 15625);   // steps of 32 MHz / 2^25
        COMMAND(0x86, 0, 0, 0, 0);
        for (int i = 0; i < 4; i++) out[1 + i] = (uint8_t)(f >> (24 - 8 * i));
        break;
    }
    case AMPLIFIER:  COMMAND(0x95, 4, 7, 0, 1); break;
    case POWER:      COMMAND(0x8E, 0, 4); out[1] = (uint8_t)r->config.dbm; break;
    case READ_CLAMP: COMMAND(0x1D, 0x08, 0xD8, 0, 0); break;            // datasheet 15.2: antenna mismatch
    case WRITE_CLAMP: COMMAND(0x0D, 0x08, 0xD8, 0); out[3] = r->value | 0x1E; break;
    case MODULATION: COMMAND(0x8B, 12, 6, 1, 0); break;                 // SF12, 500 kHz, 4/5
    case READ_500K:  COMMAND(0x1D, 0x08, 0x89, 0, 0); break;            // datasheet 15.1: 500 kHz
    case WRITE_500K: COMMAND(0x0D, 0x08, 0x89, 0); out[3] = r->value & 0xFB; break;
    case PACKET:     COMMAND(0x8C, 0, 8, 0, 0, 1, 0); out[4] = (uint8_t)size; break;       // 8 symbols, header, bytes, checksum
    case EVENTS:     COMMAND(0x08, 0x02, 0x01, 0, 0, 0, 0, 0, 0); break;   // sent, timed out
    case BASE:       COMMAND(0x8F, 0, 0); break;
    case WRITE_DATA: COMMAND(0x0E, 0); memcpy(out + 2, r->beacon, size); n += size; break;
    case READ_DATA:  memset(out, 0, n = size + 3); out[0] = 0x1E; break;
    case ERRORS:     COMMAND(0x17, 0, 0, 0); break;
    case SEND:       COMMAND(0x83, 0, 0xFA, 0); break;                  // the chip stops after 1 s
    default:         COMMAND(0x12, 0, 0, 0); break;
    }
    r->asked = (uint8_t)n;
    return (int)n;
}

void radio_reply(radio_t *r, const uint8_t *in, int size, uint32_t now) {
    if (!r->asked) return;
    int right = size == r->asked, mode = in[1] >> 4 & 7, result = in[1] >> 1 & 7;
    r->asked = 0;
    // The chip's status: mode 2 to 6, and results 3 to 5 are failures.
    if (!right || mode < 2 || mode > 6 || (result >= 3 && result <= 5)) { fail(r); return; }
    switch (r->step) {
    case READ_CLAMP: case READ_500K: r->value = in[4]; break;
    case READ_DATA: if (memcmp(in + 3, r->beacon, (size_t)size - 3)) { fail(r); return; } break;
    case ERRORS: if (in[2] | in[3]) { fail(r); return; } break;
    case WAIT:
        if (in[2] & 2) fail(r);
        else if (in[3] & 1) { r->sent++; r->step = IDLE; }
        return;
    }
    r->since = now;
    r->step++;
}

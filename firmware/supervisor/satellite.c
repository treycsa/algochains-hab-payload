#include "satellite.h"
#include <stdlib.h>
#include <string.h>

enum { IDLE, SETUP, QUIET, WRITE, DATA, SESSION };
enum { REPLY_MS = 5000, DATA_MS = 65000, SESSION_MS = 120000 };   // the modem gives up on data after 60 s
enum { NOTHING, GOOD, BAD };

void satellite_init(satellite_t *s, uint32_t now) {
    memset(s, 0, sizeof *s);
    s->wait_from = now;
    s->wait_ms = 30000;             // the modem charges for up to 30 s after power-on
    s->random = now ^ 0x9E3779B9u;
    s->last_status = -1;
}

static void line_done(satellite_t *s) {
    s->line[s->len] = 0;
    const char *l = s->line;
    if (strcmp(l, "ERROR") == 0) s->ready = BAD;
    else if (s->state == SETUP || s->state == QUIET) { if (strcmp(l, "OK") == 0) s->ready = GOOD; }
    else if (s->state == WRITE) {
        if (strcmp(l, "READY") == 0) s->ready = GOOD;
        else if (strcmp(l, "3") == 0) s->ready = BAD;
    } else if (s->state == DATA) {
        if (strcmp(l, "0") == 0) s->last_status = 0;                    // stored, OK follows
        else if (strcmp(l, "1") == 0 || strcmp(l, "2") == 0) s->ready = BAD;
        else if (strcmp(l, "OK") == 0) s->ready = s->last_status == 0 ? GOOD : BAD;
    } else if (s->state == SESSION) {
        if (strncmp(l, "+SBDIX:", 7) == 0) {
            char *end;
            long status = strtol(l + 7, &end, 10);
            if (end != l + 7 && *end == ',') s->last_status = (int)status;
        } else if (strcmp(l, "OK") == 0) s->ready = s->last_status >= 0 && s->last_status <= 4 ? GOOD : BAD;
    }
}

void satellite_byte(satellite_t *s, uint8_t byte, uint32_t now) {
    s->random = s->random * 1664525u + byte + now;
    if (byte == '\r' || byte == '\n') {
        if (s->len && s->len < sizeof s->line && !s->ready) line_done(s);
        s->len = 0;
    } else if (s->len < sizeof s->line - 1) s->line[s->len++] = (char)byte;
    else s->len = sizeof s->line;                                       // too long: skip this line
}

static int say(satellite_t *s, uint8_t state, const char *text, uint32_t now, uint8_t *out) {
    s->state = state;
    s->since = now;
    s->ready = NOTHING;
    s->len = 0;
    s->last_status = -1;
    int n = (int)strlen(text);
    memcpy(out, text, (size_t)n);
    return n;
}

static void rest(satellite_t *s, uint32_t ms, uint32_t now) {
    s->state = IDLE;
    s->wait_from = now;
    s->wait_ms = ms;
}

static void fail(satellite_t *s, uint32_t now) {
    s->failed++;
    if (s->failures < 255) s->failures++;
    s->random = s->random * 1664525u + 1013904223u;
    uint32_t ms = (s->failures <= 4 ? 30000u : 300000u) + (s->random >> 16) % 30000u;
    if (s->state == SESSION && s->last_status == 36 && ms < 180000u) ms += 180000u;   // asks for 3 minutes
    rest(s, ms, now);
}

static int32_t altitude_cm(const uint8_t *b) {
    if (!(b[3] & BEACON_FIX)) return 0;
    return (int32_t)((uint32_t)b[20] << 24 | (uint32_t)b[21] << 16 | (uint32_t)b[22] << 8 | b[23]);
}

int satellite_poll(satellite_t *s, const uint8_t *beacon, uint32_t now, uint8_t out[SATELLITE_OUT]) {
    // Only a flipped bit makes the two counts differ. One that is too high would slow down the messages of this flight or end them, so the
    // lower one counts, and the next message sets both. The same goes for a pause that is longer than any of ours.
    if (s->sent > s->sent_again) s->sent = s->sent_again;
    if (s->state == IDLE) {
        if (s->wait_ms > SATELLITE_SLOW_MS) s->wait_ms = SATELLITE_AGAIN_MS;
        uint32_t longer = beacon && !s->sent && !(beacon[3] & BEACON_FIX) ? SATELLITE_FIX_MS : 0;
        if (!beacon || s->sent >= SATELLITE_MOST || now - s->wait_from < s->wait_ms + longer) return 0;
        return say(s, SETUP, "AT&K0\r", now, out);                      // no flow control: three wires
    }
    uint32_t limit = s->state == DATA ? DATA_MS : s->state == SESSION ? SESSION_MS : REPLY_MS;
    if (s->ready == BAD || (!s->ready && now - s->since >= limit)) { fail(s, now); return 0; }
    if (!s->ready) return 0;
    switch (s->state) {
    case SETUP: return say(s, QUIET, "AT+SBDMTA=0\r", now, out);       // no ring alerts
    case QUIET:
        if (!beacon) { fail(s, now); return 0; }
        s->size = (uint8_t)seal_length(beacon);
        return say(s, WRITE, s->size == SEAL_BEACON ? "AT+SBDWB=50\r" : "AT+SBDWB=45\r", now, out);
    case WRITE: {
        // If the seals came or went since the modem was told how many bytes to wait for, it gets none, and there is another try.
        int size = beacon ? seal_length(beacon) : 0;
        if (!size || size != s->size) { fail(s, now); return 0; }
        uint16_t sum = 0;
        say(s, DATA, "", now, out);
        for (int i = 0; i < size; i++) sum = (uint16_t)(sum + (out[i] = beacon[i]));
        out[size] = (uint8_t)(sum >> 8);
        out[size + 1] = (uint8_t)sum;
        s->placed = beacon[3] & BEACON_FIX;
        return size + 2;
    }
    case DATA: return say(s, SESSION, "AT+SBDIX\r", now, out);
    default:
        s->sent_again = ++s->sent;
        s->failures = 0;
        rest(s, s->sent == 1 && !s->placed ? SATELLITE_AGAIN_MS : s->sent >= SATELLITE_SLOW_AFTER ? SATELLITE_SLOW_MS
             : beacon && altitude_cm(beacon) >= SATELLITE_HIGH_CM ? SATELLITE_HIGH_MS : SATELLITE_EVERY_MS, now);
        return 0;
    }
}

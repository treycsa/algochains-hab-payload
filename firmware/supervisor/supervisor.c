#include "supervisor.h"
#include <string.h>

static uint32_t be32(const uint8_t *p) {
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}
static uint32_t le32(const uint8_t *p) {
    return (uint32_t)p[3] << 24 | (uint32_t)p[2] << 16 | (uint32_t)p[1] << 8 | p[0];
}
static void mark(supervisor_age_t *a, uint32_t now) { a->at = now; a->seen = 1; }
static uint8_t fresh(supervisor_age_t *a, uint32_t now) {
    if (a->seen && now - a->at > STALE_MS) a->seen = 0;   // stays old after the clock wraps
    return a->seen;
}

void supervisor_init(supervisor_t *s, uint32_t now) {
    memset(s, 0, sizeof *s);
    s->last_beacon = now - BEACON_EVERY_MS;
    s->fpga_watch = s->wires_watch = s->gps_watch = now;
    s->gps_setup_at = now - GPS_SETUP_EVERY_MS;
}

// Drop the first byte and move on to the next one that could start a frame.
static uint8_t resync(uint8_t *buf, uint8_t len, uint8_t first) {
    uint8_t i = 1;
    while (i < len && buf[i] != first) i++;
    memmove(buf, buf + i, (size_t)(len - i));
    return (uint8_t)(len - i);
}

void supervisor_fpga_byte(supervisor_t *s, uint8_t byte, uint32_t now) {
    static const uint8_t head[3] = {0xA5, 0x5A, 0x01};
    uint8_t *b = s->fpga_buf;
    if (s->fpga_len >= sizeof s->fpga_buf) s->fpga_len = 0;    // only a flipped bit does that
    b[s->fpga_len++] = byte;
    while (s->fpga_len) {
        uint8_t n = s->fpga_len < 3 ? s->fpga_len : 3;
        int good = memcmp(b, head, n) == 0;
        if (good && s->fpga_len < 20) return;
        if (good && beacon_crc16(b, 18) == (uint16_t)(b[18] << 8 | b[19])) {
            s->now.fpga_flags = b[3];
            s->now.fpga_seq = be32(b + 4);
            s->now.fpga_interval = be32(b + 14);
            mark(&s->fpga, now);
            s->fpga_watch = now;
            s->fpga_tries = 0;
            s->fpga_len = 0;
            return;
        }
        s->fpga_len = resync(b, s->fpga_len, head[0]);
    }
}

static uint32_t unix_time(int y, int m, int d, int hh, int mm, int ss) {
    y -= m <= 2;
    int32_t era = y / 400, yoe = y - era * 400;
    int32_t doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    int32_t days = era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
    return (uint32_t)days * 86400u + (uint32_t)(hh * 3600 + mm * 60 + ss);
}

static void ubx_sum(const uint8_t *p, int n, uint8_t sum[2]) {
    sum[0] = sum[1] = 0;
    while (n--) { sum[0] = (uint8_t)(sum[0] + *p++); sum[1] = (uint8_t)(sum[1] + sum[0]); }
}

void supervisor_gps_byte(supervisor_t *s, uint8_t byte, uint32_t now) {
    // sync, class 1, id 7, length 92, payload, checksum: 100 bytes
    static const uint8_t head[6] = {0xB5, 0x62, 0x01, 0x07, 92, 0};
    uint8_t *b = s->gps_buf, sum[2];
    // UBX-ACK-ACK for the setup message (class 6, id 0x8A)
    static const uint8_t ack[10] = {0xB5, 0x62, 0x05, 0x01, 2, 0, 0x06, 0x8A, 0x98, 0xC1};
    memmove(s->gps_tail, s->gps_tail + 1, 9);
    s->gps_tail[9] = byte;
    if (memcmp(s->gps_tail, ack, 10) == 0) s->gps_set_up = 1;
    if (s->gps_len >= sizeof s->gps_buf) s->gps_len = 0;       // only a flipped bit does that
    b[s->gps_len++] = byte;
    while (s->gps_len) {
        uint8_t n = s->gps_len < 6 ? s->gps_len : 6;
        int good = memcmp(b, head, n) == 0;
        if (good && s->gps_len < 100) return;
        if (good) ubx_sum(b + 2, 96, sum);
        if (good && sum[0] == b[98] && sum[1] == b[99]) {
            const uint8_t *p = b + 6;
            mark(&s->gps_report, now);
            s->gps_watch = now;
            int time_ok = (p[11] & 0x07) == 0x07;                       // date, time, resolved
            int fix_ok = (p[20] == 3 || p[20] == 4) && (p[21] & 0x01)   // 3D, within limits,
                && !(p[78] & 0x01);                                     // position not marked invalid
            if (time_ok && fix_ok) {
                s->now.time = unix_time(p[4] | p[5] << 8, p[6], p[7], p[8], p[9], p[10]);
                s->now.lon_e7 = (int32_t)le32(p + 24);
                s->now.lat_e7 = (int32_t)le32(p + 28);
                s->now.alt_cm = (int32_t)le32(p + 36) / 10;             // above mean sea level
                mark(&s->fix, now);
                s->gps_tries = 0;
            }
            s->gps_len = 0;
            return;
        }
        s->gps_len = resync(b, s->gps_len, head[0]);
    }
}

static int32_t scaled(float v) { return (int32_t)(v < 0 ? v - 0.5f : v + 0.5f); }

// The comparisons are false for NaN, so a failed reading is dropped too.
void supervisor_outside(supervisor_t *s, float c, uint32_t now) {
    if (c >= -120 && c <= 85) { s->now.outside_cc = (int16_t)scaled(c * 100); mark(&s->outside, now); }
}
void supervisor_board(supervisor_t *s, float c, uint32_t now) {
    if (c >= -40 && c <= 85) { s->now.board_cc = (int16_t)scaled(c * 100); mark(&s->board, now); }
}
void supervisor_pressure(supervisor_t *s, float pa, uint32_t now) {
    if (pa >= 30000 && pa <= 110000) { s->now.pressure_pa = (uint32_t)scaled(pa); mark(&s->pressure, now); }
}
void supervisor_battery(supervisor_t *s, float v, uint32_t now) {
    if (v >= 0 && v <= 20) { s->now.battery_mv = (uint16_t)scaled(v * 1000); mark(&s->battery, now); }
}
void supervisor_wires(supervisor_t *s, uint32_t now) { s->wires_watch = now; }
void supervisor_card(supervisor_t *s, uint8_t working) { s->card = working; }

int supervisor_poll(supervisor_t *s, uint32_t now, uint8_t out[BEACON_SIZE]) {
    int todo = 0;
    uint8_t valid = (uint8_t)((fresh(&s->fix, now) ? BEACON_FIX : 0) | (fresh(&s->outside, now) ? BEACON_OUTSIDE : 0)
        | (fresh(&s->board, now) ? BEACON_BOARD : 0) | (fresh(&s->pressure, now) ? BEACON_PRESSURE : 0)
        | (fresh(&s->battery, now) ? BEACON_BATTERY : 0) | (fresh(&s->fpga, now) ? BEACON_FPGA : 0)
        | (s->card ? BEACON_CARD : 0));
    if (!fresh(&s->gps_report, now) && s->gps_set_up && now - s->gps_setup_at > STALE_MS) s->gps_set_up = 0;
    if (!s->gps_set_up && now - s->gps_setup_at >= GPS_SETUP_EVERY_MS) {
        s->gps_setup_at = now;
        todo |= SUPERVISOR_SETUP_GPS;
    }
    if (now - s->fpga_watch >= FPGA_SILENT_MS) {
        s->fpga_watch = now;               // give it a full window before the next reset
        s->fpga_len = 0;
        if (s->fpga_tries < FPGA_TRIES) {
            s->fpga_tries++;
            if (s->now.fpga_resets < 15) s->now.fpga_resets++;
            todo |= SUPERVISOR_RESET_FPGA;
        }
    }
    // Signed: an answer can carry a slightly later time than the pass that polls.
    int all = (int32_t)(now - s->wires_watch) >= (int32_t)WIRES_SILENT_MS;
    // A receiver that hangs needs its power cut too. One without a fix still reports. A satellite
    // message that is cut off by this can be sent, and paid, twice.
    if (s->gps_tries > GPS_DOUBLINGS) s->gps_tries = GPS_DOUBLINGS;      // only a flipped bit does that
    int gps = (int32_t)(now - s->gps_watch) >= (int32_t)(WIRES_SILENT_MS << s->gps_tries);
    if (all || gps) {
        s->wires_watch = s->gps_watch = now;
        if (!all && s->gps_tries < GPS_DOUBLINGS) s->gps_tries++;
        todo |= SUPERVISOR_RESET_WIRES;
    }
    if (now - s->last_beacon >= BEACON_EVERY_MS) {
        uint32_t late = now - s->last_beacon - BEACON_EVERY_MS;
        s->last_beacon = late < BEACON_EVERY_MS ? now - late : now;   // hold the rhythm, never burst
        s->now.valid = valid;
        beacon_encode(&s->now, out);
        s->now.counter++;
        todo |= SUPERVISOR_BEACON;
    }
    return todo;
}

void supervisor_gps_setup(uint8_t out[GPS_SETUP_SIZE]) {
    static const uint8_t m[GPS_SETUP_SIZE - 2] = {
        0xB5, 0x62, 0x06, 0x8A, 24, 0, 0, 0x01, 0, 0,    // UBX-CFG-VALSET, RAM layer
        0x21, 0x00, 0x11, 0x20, 8,                       // CFG-NAVSPG-DYNMODEL: airborne <4 g
        0x01, 0x00, 0x72, 0x10, 1,                       // CFG-I2COUTPROT-UBX: on
        0x02, 0x00, 0x72, 0x10, 0,                       // CFG-I2COUTPROT-NMEA: off
        0x06, 0x00, 0x91, 0x20, 1};                      // CFG-MSGOUT-UBX_NAV_PVT_I2C: every fix
    memcpy(out, m, sizeof m);
    ubx_sum(out + 2, (int)sizeof m - 2, out + sizeof m);
}

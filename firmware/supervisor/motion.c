#include "motion.h"
#include "beacon.h"

enum { RESET, SETUP, RUN };
enum { ID = 0x00, POWER = 0x06, DATA = 0x2D, BANK = 0x7F, AWAKE = 0x01, RESET_MS = 100 };

void motion_init(motion_t *m, int (*write)(uint8_t, uint8_t), int (*read)(uint8_t, uint8_t *, uint8_t), uint32_t now) {
    m->write = write;
    m->read = read;
    m->at = now - MOTION_RETRY_MS;
    m->starts = 0;
    m->step = RESET;
}

static int setup(motion_t *m) {
    // 16 g and 2000 degrees a second, so that the burst and the landing fit. The
    // filters pass up to about 6 Hz, which suits 10 readings a second.
    static const uint8_t list[][2] = {{POWER, AWAKE}, {0x07, 0}, {BANK, 0x20}, {0x01, 0x37}, {0x14, 0x37}, {BANK, 0}};
    uint8_t id = 0;
    if (!m->read(ID, &id, 1) || id != 0xEA) return 0;
    for (unsigned i = 0; i < sizeof list / sizeof *list; i++)
        if (!m->write(list[i][0], list[i][1])) return 0;
    return 1;
}

int motion_poll(motion_t *m, uint32_t now, uint8_t out[MOTION_SIZE]) {
    if (now - m->at < (m->step == RESET ? MOTION_RETRY_MS : m->step == SETUP ? (uint32_t)RESET_MS : MOTION_EVERY_MS)) return 0;
    uint32_t late = now - m->at - MOTION_EVERY_MS;
    m->at = now;
    if (m->step == RESET) {
        if (m->write(BANK, 0) && m->write(POWER, 0x80)) m->step = SETUP;
        return 0;
    }
    if (m->step == SETUP) {
        m->step = setup(m) ? RUN : RESET;
        m->starts += m->step == RUN;
        return 0;
    }
    if (late < MOTION_EVERY_MS) m->at = now - late;                     // hold the rhythm, never burst
    uint8_t power = 0;
    // A sensor that lost power comes back asleep and would repeat old numbers.
    if (!m->read(POWER, &power, 1) || power != AWAKE || !m->read(DATA, out + 6, 12)) {
        m->step = RESET;
        m->at = now;
        return 0;
    }
    out[0] = 0xA5;
    out[1] = 0x4D;
    for (int i = 0; i < 4; i++) out[2 + i] = (uint8_t)(now >> (24 - 8 * i));
    uint16_t crc = beacon_crc16(out, MOTION_SIZE - 2);
    out[18] = (uint8_t)(crc >> 8);
    out[19] = (uint8_t)crc;
    return 1;
}

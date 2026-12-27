#include "probe.h"

enum { HOT = 0x00, STATUS = 0x04, SENSOR = 0x05, DEVICE = 0x06, ID = 0x20 };
enum { FAULT = 0x30, FRESH = 0x40 };    // open or shorted wire; a new reading since the flag was cleared

void probe_init(probe_t *p, int (*write)(uint8_t, uint8_t), int (*read)(uint8_t, uint8_t *, uint8_t)) {
    p->write = write;
    p->read = read;
    p->found = 0;
}

int probe_poll(probe_t *p, float *celsius) {
    uint8_t id[2], sensor, device, status, t[2];
    if (!p->read(ID, id, 2) || id[0] != 0x41) return 0;
    p->found = 1;
    // Both settings 0: type K, no filter, finest steps, running. A changed setting
    // is put right, and the reading it spoiled is skipped.
    if (!p->read(SENSOR, &sensor, 1) || !p->read(DEVICE, &device, 1)) return 0;
    if (sensor || device) {
        if (p->write(SENSOR, 0) && p->write(DEVICE, 0)) p->write(STATUS, 0);
        return 0;
    }
    if (!p->read(STATUS, &status, 1) || status & FAULT || !(status & FRESH)) return 0;
    // Cleared before the reading, so that a number is never sent twice as new. A chip
    // that stops in the middle of its answer gives 0xFFFF: does it still answer?
    if (!p->write(STATUS, 0) || !p->read(HOT, t, 2) || !p->read(ID, id, 2) || id[0] != 0x41) return 0;
    float c = (float)(int16_t)((uint16_t)t[0] << 8 | t[1]) * 0.0625f;
    if (c < PROBE_COLDEST || c > PROBE_WARMEST) return 0;
    *celsius = c;
    return 1;
}

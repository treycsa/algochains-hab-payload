// Reads the outside air through an MCP9601 thermocouple amplifier (Qwiic) with a
// type K wire. No board code, so that it can be tested on a computer.
#ifndef PROBE_H
#define PROBE_H
#include <stdint.h>

#define PROBE_ADDRESS 0x67
#define PROBE_COLDEST (-120.0f)         // anything outside this range is a fault, not air
#define PROBE_WARMEST 60.0f

typedef struct {
    int (*write)(uint8_t reg, uint8_t value);              // both return 1 if the board answered
    int (*read)(uint8_t reg, uint8_t *data, uint8_t size);
    uint8_t found;                                         // set for good once the right chip has answered
} probe_t;

#ifdef __cplusplus
extern "C" {
#endif
void probe_init(probe_t *p, int (*write)(uint8_t, uint8_t), int (*read)(uint8_t, uint8_t *, uint8_t));
// Call once a second. Returns 1 when celsius holds a new, believable reading.
int probe_poll(probe_t *p, float *celsius);
#ifdef __cplusplus
}
#endif
#endif

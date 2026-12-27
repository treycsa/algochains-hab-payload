// Reads an ICM-20948 motion sensor (Qwiic) 10 times a second and makes one record
// per reading for the memory card. ground/motion.py reads the records. No board
// code, so that it can be tested on a computer.
#ifndef MOTION_H
#define MOTION_H
#include <stdint.h>

#define MOTION_SIZE     20
#define MOTION_EVERY_MS 100u
#define MOTION_RETRY_MS 5000u           // between tries when the sensor does not answer

typedef struct {
    int (*write)(uint8_t reg, uint8_t value);              // both return 1 if the sensor answered
    int (*read)(uint8_t reg, uint8_t *data, uint8_t size);
    uint32_t at, starts;
    uint8_t step;
} motion_t;

#ifdef __cplusplus
extern "C" {
#endif
void motion_init(motion_t *m, int (*write)(uint8_t, uint8_t), int (*read)(uint8_t, uint8_t *, uint8_t), uint32_t now_ms);
// Call often. Returns 1 when out holds a new record.
int motion_poll(motion_t *m, uint32_t now_ms, uint8_t out[MOTION_SIZE]);
#ifdef __cplusplus
}
#endif
#endif

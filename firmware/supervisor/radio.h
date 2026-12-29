// Sends radio beacons through an SX1262 LoRa chip. No board code, so that it can
// be tested on a computer. Commands are from Semtech's own driver and datasheet:
// https://github.com/Lora-net/sx126x_driver
//
// STUDY CODE. The flight program does not use it. It is for one module, the planned
// Wio-SX1262-1W. That one is not cleared, and no frequency has been picked, so the
// caller must give one.
#ifndef RADIO_H
#define RADIO_H
#include "seal.h"

#define RADIO_OUT       (SEAL_BEACON + 3)
#define RADIO_RESET     (-1)
#define RADIO_EVERY_MS  9000u           // never more often than this
#define RADIO_LOW_HZ    903000000u      // keeps a 500 kHz signal well inside 902 to 928 MHz
#define RADIO_HIGH_HZ   927000000u
// The chip's setting, not what leaves the module: that is 17 to 18 dB more. The module's
// data sheet (page 8) recommends 12 at most. Above 15 the module can break.
#define RADIO_MOST_DBM  12

typedef struct {
    uint32_t hz;
    int8_t dbm;
    uint8_t tcxo;                       // voltage code of pin DIO3, 1 to 7 (1.7 to 3.3 V). It feeds the module's
                                        // clock and switches its amplifier on. The bench has to find the right one
} radio_config_t;

typedef struct {
    radio_config_t config;
    uint8_t usable, step, asked, value, tried;
    uint8_t beacon[SEAL_BEACON];
    uint32_t since, started, sent, failed;
} radio_t;

#ifdef __cplusplus
extern "C" {
#endif
// Returns 0, and never sends, if the settings are outside the limits above.
// The chip's own current limit protects the chip, not the module's amplifier.
int radio_init(radio_t *r, const radio_config_t *config);
// Call often with the newest beacon, or null before the first, and the chip's BUSY pin.
// RADIO_RESET: pull the reset pin low for 1 ms. More than 0: exchange that many bytes
// of out in one SPI transfer, then give the bytes that came back to radio_reply.
int radio_poll(radio_t *r, const uint8_t *beacon, int busy, uint32_t now_ms, uint8_t out[RADIO_OUT]);
void radio_reply(radio_t *r, const uint8_t *in, int size, uint32_t now_ms);
#ifdef __cplusplus
}
#endif
#endif

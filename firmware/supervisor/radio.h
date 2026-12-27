// Sends radio beacons through an SX1262 LoRa chip. No board code, so that it can
// be tested on a computer. Commands are from Semtech's own driver and datasheet:
// https://github.com/Lora-net/sx126x_driver
//
// STUDY CODE. The flight program does not use it. No radio module has been chosen
// or cleared, and no frequency has been picked, so the caller must give one.
#ifndef RADIO_H
#define RADIO_H
#include "beacon.h"

#define RADIO_OUT       (BEACON_SIZE + 3)
#define RADIO_RESET     (-1)
#define RADIO_EVERY_MS  9000u           // never more often than this
#define RADIO_LOW_HZ    903000000u      // keeps a 500 kHz signal well inside 902 to 928 MHz
#define RADIO_HIGH_HZ   927000000u
#define RADIO_MOST_DBM  17              // out of the chip: a module with an amplifier sends more
#define RADIO_NO_TCXO   0xFFu

typedef struct {
    uint32_t hz;
    int8_t dbm;
    uint8_t tcxo;                       // voltage code 0 to 7 if pin DIO3 powers the module's clock
    uint8_t dio2_switch;                // 1 if pin DIO2 works the module's antenna switch
} radio_config_t;

typedef struct {
    radio_config_t config;
    uint8_t usable, step, asked, value, tried;
    uint8_t beacon[BEACON_SIZE];
    uint32_t since, started, sent, failed;
} radio_t;

#ifdef __cplusplus
extern "C" {
#endif
// Returns 0, and never sends, if the settings are outside the limits above.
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

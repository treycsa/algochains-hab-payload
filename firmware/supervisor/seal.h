// The seal on a beacon: the first five bytes of HMAC-SHA-256 over what it says, with the key of
// this flight. It says who made the beacon, and hides nothing. ground/seal.py makes the same
// seal, and test_seal.py compares the two. No board code, so that it can be tested on a computer.
#ifndef SEAL_H
#define SEAL_H
#include <stdint.h>
#include "beacon.h"

#define SEAL_SIZE 5
#define SEAL_BEACON (BEACON_SIZE + SEAL_SIZE)       // a beacon with its seal: 50 bytes
#define SEAL_KEY 16
#define SEAL_TEXT 37                    // a key file: 32 hex digits, a space, 4 hex digits of the key's CRC

typedef struct {
    uint8_t key[SEAL_KEY];
    uint16_t crc;                       // of the key, as its file gave it: a bit that flips in the key shows
    uint8_t there;                      // 0: this flight has no key, and its beacons go out without a seal
} seal_t;

#ifdef __cplusplus
extern "C" {
#endif
void seal_sha256(const uint8_t *data, uint32_t size, uint8_t out[32]);
void seal_hmac(const uint8_t *key, uint32_t key_size, const uint8_t *data, uint32_t size, uint8_t out[32]);
// Takes the key from the text of a key file. Returns 1 if the text is a whole key. Otherwise 0, and s holds no key.
int seal_load(seal_t *s, const char *text, uint32_t size);
// 1 while s holds a whole key. 0 without a key, or if a bit has flipped in it: then load it again.
int seal_whole(const seal_t *s);
// Writes the seal of these bytes to out and returns 1. Without a key, or with one that no longer
// fits its CRC, it returns 0 and leaves out alone: a beacon goes out unsealed rather than with a wrong seal.
int seal_make(const seal_t *s, const uint8_t *data, uint32_t size, uint8_t out[SEAL_SIZE]);
// Writes a finished beacon to out, sealed: version 02, the seal after its first 43 bytes, and the checksum of
// those 48 at the end. Returns the bytes to send: SEAL_BEACON, or BEACON_SIZE with the beacon as it was if there
// is no key, if the key no longer fits its CRC, or if this is no beacon of version 01 with a right checksum:
// damage that shows must not get a right seal. out has room for SEAL_BEACON bytes and is another buffer.
int seal_beacon(const seal_t *s, const uint8_t beacon[BEACON_SIZE], uint8_t out[SEAL_BEACON]);
// The bytes of a beacon that is sent: with its seal or without, as its version says.
static inline int seal_length(const uint8_t *beacon) { return beacon[2] == 2 ? SEAL_BEACON : BEACON_SIZE; }
#ifdef __cplusplus
}
#endif
#endif

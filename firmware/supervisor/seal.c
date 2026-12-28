#include "seal.h"
#include "beacon.h"

// SHA-256 as in FIPS 180-4, and HMAC as in RFC 2104. The numbers below are the first 32 bits of
// the fractions of the cube roots (K) and square roots (START) of the first primes.
static const uint32_t K[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
static const uint32_t START[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};

typedef struct {
    uint32_t h[8];
    uint8_t block[64];
    uint32_t waiting;                   // bytes in block
    uint64_t taken;                     // bytes so far
} sha_t;

#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void mix(uint32_t h[8], const uint8_t *p) {
    uint32_t w[64], s[8];
    for (int i = 0; i < 16; i++)
        w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | (uint32_t)p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
        uint32_t a = w[i - 15], b = w[i - 2];
        w[i] = w[i - 16] + (ROR(a, 7) ^ ROR(a, 18) ^ (a >> 3)) + w[i - 7] + (ROR(b, 17) ^ ROR(b, 19) ^ (b >> 10));
    }
    for (int i = 0; i < 8; i++) s[i] = h[i];
    for (int i = 0; i < 64; i++) {
        uint32_t t1 = s[7] + (ROR(s[4], 6) ^ ROR(s[4], 11) ^ ROR(s[4], 25)) + ((s[4] & s[5]) ^ (~s[4] & s[6])) + K[i] + w[i];
        uint32_t t2 = (ROR(s[0], 2) ^ ROR(s[0], 13) ^ ROR(s[0], 22)) + ((s[0] & s[1]) ^ (s[0] & s[2]) ^ (s[1] & s[2]));
        for (int k = 7; k > 0; k--) s[k] = s[k - 1];
        s[4] += t1;
        s[0] = t1 + t2;
    }
    for (int i = 0; i < 8; i++) h[i] += s[i];
}

static void sha_start(sha_t *s) {
    for (int i = 0; i < 8; i++) s->h[i] = START[i];
    s->waiting = 0;
    s->taken = 0;
}

static void sha_add(sha_t *s, const uint8_t *data, uint32_t size) {
    s->taken += size;
    while (size--) {
        s->block[s->waiting++] = *data++;
        if (s->waiting == 64) {
            mix(s->h, s->block);
            s->waiting = 0;
        }
    }
}

static void sha_end(sha_t *s, uint8_t out[32]) {
    uint64_t bits = s->taken * 8;
    uint8_t byte = 0x80;
    sha_add(s, &byte, 1);
    byte = 0;
    while (s->waiting != 56) sha_add(s, &byte, 1);
    for (int i = 7; i >= 0; i--) {
        byte = (uint8_t)(bits >> (8 * i));
        sha_add(s, &byte, 1);
    }
    for (int i = 0; i < 32; i++) out[i] = (uint8_t)(s->h[i / 4] >> (24 - 8 * (i % 4)));
}

void seal_sha256(const uint8_t *data, uint32_t size, uint8_t out[32]) {
    sha_t s;
    sha_start(&s);
    sha_add(&s, data, size);
    sha_end(&s, out);
}

void seal_hmac(const uint8_t *key, uint32_t key_size, const uint8_t *data, uint32_t size, uint8_t out[32]) {
    uint8_t k[64] = {0}, pad[64], inner[32];
    sha_t s;
    if (key_size > 64) seal_sha256(key, key_size, k);       // a key longer than a block is hashed first
    else for (uint32_t i = 0; i < key_size; i++) k[i] = key[i];
    for (int i = 0; i < 64; i++) pad[i] = k[i] ^ 0x36;
    sha_start(&s);
    sha_add(&s, pad, 64);
    sha_add(&s, data, size);
    sha_end(&s, inner);
    for (int i = 0; i < 64; i++) pad[i] = k[i] ^ 0x5c;
    sha_start(&s);
    sha_add(&s, pad, 64);
    sha_add(&s, inner, 32);
    sha_end(&s, out);
}

static int digit(char c) {
    return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}

int seal_load(seal_t *s, const char *text, uint32_t size) {
    uint8_t bytes[SEAL_KEY + 2] = {0};
    int good = size >= SEAL_TEXT && text[2 * SEAL_KEY] == ' ';
    for (int i = 0; good && i < SEAL_KEY + 2; i++) {
        int at = 2 * i + (i >= SEAL_KEY), high = digit(text[at]), low = digit(text[at + 1]);
        good = high >= 0 && low >= 0;
        if (good) bytes[i] = (uint8_t)(high << 4 | low);
    }
    for (uint32_t i = SEAL_TEXT; good && i < size; i++)     // after the key only the end of a line
        good = text[i] == '\n' || text[i] == '\r';
    for (int i = 0; i < SEAL_KEY; i++) s->key[i] = good ? bytes[i] : 0;
    s->crc = good ? (uint16_t)(bytes[SEAL_KEY] << 8 | bytes[SEAL_KEY + 1]) : 0;
    s->there = (uint8_t)(good && beacon_crc16(s->key, SEAL_KEY) == s->crc);
    if (!s->there) {
        for (int i = 0; i < SEAL_KEY; i++) s->key[i] = 0;
        s->crc = 0;
    }
    return s->there;
}

int seal_make(const seal_t *s, const uint8_t *data, uint32_t size, uint8_t out[SEAL_SIZE]) {
    uint8_t all[32];
    if (!s->there || beacon_crc16(s->key, SEAL_KEY) != s->crc) return 0;
    seal_hmac(s->key, SEAL_KEY, data, size, all);
    for (int i = 0; i < SEAL_SIZE; i++) out[i] = all[i];
    return 1;
}

int seal_beacon(const seal_t *s, uint8_t *beacon) {
    enum { SAID = BEACON_SIZE - 2 };                        // what a beacon says: all but its checksum
    uint8_t said[SAID], mark[SEAL_SIZE];
    if (beacon[2] == 2) return SEAL_BEACON;                 // it has its seal already
    // No beacon of version 01, or one whose checksum is wrong: it goes out as it is, and the ground sees that. Up to three bits that
    // flipped since the beacon was made are always seen here. More can leave the checksum right, and then they are sealed too.
    if (beacon[2] != 1 || beacon_crc16(beacon, SAID) != (beacon[SAID] << 8 | beacon[SAID + 1])) return BEACON_SIZE;
    for (int i = 0; i < SAID; i++) said[i] = beacon[i];
    said[2] = 2;                                            // the version that says: a seal follows
    if (!seal_make(s, said, SAID, mark)) return BEACON_SIZE;        // as it was, and without a seal
    beacon[2] = 2;
    for (int i = 0; i < SEAL_SIZE; i++) beacon[SAID + i] = mark[i];
    uint16_t crc = beacon_crc16(beacon, SAID + SEAL_SIZE);
    beacon[SEAL_BEACON - 2] = (uint8_t)(crc >> 8);
    beacon[SEAL_BEACON - 1] = (uint8_t)crc;
    return SEAL_BEACON;
}

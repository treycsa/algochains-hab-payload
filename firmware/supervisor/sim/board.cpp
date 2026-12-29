// The OpenLog Artemis for a computer: just enough of it to run flight/flight.ino unchanged. fly.py compiles both and plays the
// parts around the board. Time is simulated. It passes in pass(), that is, inside every call that is slow on the real board.
//
// How the libraries behave was read in their source: SparkFun's apollo3 core 2.2.1 with its mbed and Ambiq drivers (Wire, WDT,
// serial ports), SdFat 2.1.2 and SparkFun BME280 2.0.11.
//   Wire      endTransmission() gives 0 or 2, requestFrom() all or nothing. The driver looks 500,000 times whether a write is over
//             before it gives up, and twice as often for a read. That takes 0.8 s and 1.8 s, counted in the compiled program at
//             48 MHz with 13 cycles for each register read. Until the stuck transfer is over, each new one fails after 2 ms.
//             Whether it is ever over once the wire is free again, only a real chip can show. With `jams` it is not, until
//             setClock() has switched the chip's side of the wires off and on.
//             The bytes of a stuck read come into the driver's buffer later. The next reads get them first, until some part
//             refuses its address: only then does the driver empty the buffer.
//             The driver does not check whether the data wire follows the board. If it is held low, every part should therefore
//             seem to accept everything, and all data should read as zeros.
//             end() deletes the driver but keeps the pointer to it. begin() then does nothing, and the next transfer uses freed
//             memory. In the compiled program that is a jump to a wrong address, and the error handler waits for ever. Others have
//             met this crash on a real board: github.com/sparkfun/Arduino_Apollo3/issues/454
//   Serial1   is the chip's second serial port. The board that the program is built for (Artemis ATP) takes pins 24 and 25 for
//             it before setup() runs (variants/SFE_ARTEMIS_ATP/variant.cpp, and PinNames.h of that board in mbed). This
//             board's RX pin is 13. It hears the FPGA only after pin_config() has given pin 13 to that port: begin() sets no
//             pin. SparkFun's own program for this board does it by hand, in configureSerial1TxRx(). Of all pins of the two
//             ports the imitation knows this one, and of its settings only which part of the chip it serves. pinMode(),
//             digitalWrite() and analogRead() give a pin another function (CommonDigital.cpp and CommonAnalog.cpp of the same
//             library), so after one of them on pin 13 it hears nothing.
//   Serial    keeps 256 bytes and drops what comes when it is full. Where it reads, where it writes and how many bytes wait are
//             three numbers of their own (RingBuffer.h), so a count damaged in its lowest eight bits stays out of step. write()
//             returns when all is sent.
//   WDT       16 steps a second: am_watchdog_isr() after 64, again and again until clear(), and a restart after 128.
//   SdFat     holds one sector of 512 bytes, for all files and the folder together. It reads the folder from its start in each
//             search, waits at most 300 ms for a busy card, and a file has its new size on the card only after sync().
//   BME280    ignores every error. After a failed reading it computes with what its variable held before. That is not defined.
//             Here it is the last reading.
// A restart of the chip ends the work of all pins. Until setup() sets them again, after 0.2 s in the boot loader, a resistor to
// ground (R3 in SparkFun's drawing of the board, v10) switches the power of the Qwiic wires off.
// Left out:
//   time      of the processor (a pass of loop() counts as 1 ms more than its calls, and each Serial1.read() as `reading` us) and
//             of a card that finds a sector, and the error of the watchdog's clock
//   pins      the few us for which pinMode() pulls one low at each start, the built-in motion sensor behind pin 44, and of pin
//             13 its pull-up and the moment in setup() at which it is given to the port
//   Wire      what a stuck write leaves in the driver's other buffer, and the 10 clock pulses with which it tries to free the data
//             wire at each start. Only a held clock wire begins in the middle of a transfer, all other faults between two
//   Serial1   noise from an FPGA without power, and the bytes that are lost when an interrupt is served more than 87 us late (the
//             library switches the chip's own buffer off)
//   card      damage when it loses its power
#include "board.h"
#include <setjmp.h>

void setup();
void loop();

enum { GOOD, DEAD, SLOW, CLOCK_HELD, DATA_HELD, CARD_OUT, CARD_REFUSES };
static const uint64_t NEVER = UINT64_MAX;

// All that outlives a restart of the program. fly.py has the same list. Times are in us since the flight began.
struct World {
    uint64_t now, wake;                 // tick() is called at `wake`
    uint64_t dog;                       // when the watchdog does something next
    uint64_t boot, busy_to, byte_at;    // start of the program, end of the card's work, next byte on the FPGA's wire
    const uint8_t *bytes;               // the bytes that are still to come there
    uint32_t coming;
    uint32_t clock;                     // what millis() shows when the program starts
    int32_t leave;                      // set in tick() to end the program
    int32_t wires, card;                // how they fail: GOOD and so on
    int32_t jams;                       // 1: a stuck transfer never ends by itself
    uint32_t busy, pause, room, files;  // of the card: us of work after a write, us more after the next one, free clusters
    int32_t battery;                    // of 16384
    float board;                        // C
    uint32_t flip;                      // bits that are to turn over, once, in the count of the bytes on the FPGA's wire
    uint32_t reading;                   // us that Serial1.read() takes for a byte. Nobody has measured it: 0 unless a test sets it
    uint32_t longest, waiting, lost;    // the longest time that nobody fed the watchdog, the most serial bytes waiting, those dropped
    uint8_t data[256];                  // sent or received
    void (*tick)();
    int (*transfer)(int address, int sent, int wanted);     // 1 if the part answers
    void (*pin)(int number, int level);
    void (*said)(int size);                                 // on Serial, for the radio
    int (*find)(const char *name);                          // the file's place in the folder, or -1
    void (*save)(const char *name, const uint8_t *data, int size, int synced);
    int (*load)(const char *name);                          // puts what is in the file into `data`, and says how many bytes
};
static World *w;
static jmp_buf out;

struct Ring {
    uint8_t byte[256], first, next;     // where to read and where to write
    int count;
    bool put(uint8_t b) {
        if (count == 256) return false;
        byte[next++] = b;
        count = (int)(count + 1u);      // a damaged count can go round, here and in get()
        return true;
    }
    int get(int none) { return count ? (count = (int)(count - 1u), byte[first++]) : none; }
};

// Time, the watchdog and the serial ports

static Ring serial;
static bool pin13;                      // pin 13 serves the second serial port
static bool warned, cleared;
static uint32_t warning = 4000000, bite = 8000000;
static uint64_t fed;                    // when the watchdog was last fed. 0: it does not run yet

static uint64_t least(uint64_t a, uint64_t b) { return a < b ? a : b; }

static void pass(uint64_t us) {
    uint64_t end = w->now + us;
    while (w->now < end) {
        w->now = least(least(end, w->wake), least(w->byte_at, w->dog));
        if (w->now == w->byte_at) {
            if (Serial1.ready && pin13 && !serial.put(*w->bytes)) w->lost++;
            if ((uint32_t)serial.count > w->waiting) w->waiting = serial.count;
            w->bytes++;
            w->byte_at = --w->coming ? w->now + 87 : NEVER;                      // 10 bits at 115200 baud
        }
        if (w->now == w->wake) {
            w->tick();
            if (w->leave) longjmp(out, 1);
        }
        if (w->now == w->dog) {
            if (warned) longjmp(out, 1);
            warned = true;
            w->dog += bite - warning;
            cleared = false;
            am_watchdog_isr();
            if (!cleared) end = NEVER;                                           // the chip calls it again at once, for ever
        }
    }
}

static void feed() {
    if (fed && w->now - fed > w->longest) w->longest = (uint32_t)(w->now - fed);
    fed = w->now;
}

// Runs the program from its start, `off` us from now, until fly.py or the watchdog ends it. Returns how often it had run with
// these variables: 0.
extern "C" __attribute__((visibility("default"))) int fly(World *world, uint32_t off) {
    static int before;
    w = world;
    w->dog = NEVER;
    if (setjmp(out)) {
        feed();
        return before++;
    }
    pass(off + 200000);
    w->boot = w->now;
    setup();
    for (;;) {
        loop();
        pass(1000);
    }
}

uint32_t millis() { return w->clock + (uint32_t)((w->now - w->boot) / 1000); }
void delay(uint32_t ms) { pass(ms * 1000ull); }

Apollo3WDT wdt;
void Apollo3WDT::configure(uint8_t, uint8_t interrupt, uint8_t reset) {
    warning = interrupt * 62500u;
    bite = reset * 62500u;
}
void Apollo3WDT::start() {
    w->dog = 0;
    restart();
}
void Apollo3WDT::clear() { cleared = true; }
void Apollo3WDT::restart() {
    if (w->dog == NEVER) return;        // it only sets a running one back
    w->dog = w->now + warning;
    warned = false;
    feed();
}

HardwareSerial Serial, Serial1;
int HardwareSerial::available() {
    serial.count = (int)((uint32_t)serial.count ^ w->flip);
    w->flip = 0;
    return serial.count;
}
int HardwareSerial::read() {
    pass(w->reading);
    return serial.get(-1);
}
size_t HardwareSerial::write(const uint8_t *data, size_t size) {
    memcpy(w->data, data, size);
    if (ready) w->said((int)size);
    pass(size * 87);
    return size;
}

// Pins

static bool card_on;
static int resolution = 10;
const am_hal_gpio_pincfg_t g_AM_HAL_GPIO_OUTPUT = {3, 0}, g_AM_BSP_GPIO_COM_UART_RX = {0, 0};      // RX of the first port, on its pin 49
void pinMode(uint8_t pin, int) { if (pin == 13) pin13 = false; }
void pin_config(PinName pin, am_hal_gpio_pincfg_t config) {
    if (pin == 13) pin13 = config.uFuncSel == AM_HAL_PIN_13_UART1RX;
}
void digitalWrite(uint8_t pin, uint8_t level) {
    if (pin == 13) pin13 = false;
    if (pin == 15) card_on = !level;
    w->pin(pin, level);
}
void analogReadResolution(int bits) { resolution = bits; }
int analogRead(uint8_t pin) {
    if (pin == 13) pin13 = false;
    return pin == 11 ? w->battery >> (14 - resolution) : 0;
}
float getTempDegC() { return w->board; }
SPIClass SPI;

// The Qwiic wires, 100 kHz

static uint8_t to, sending[256];
static int queued;
static Ring buffer;                     // the driver's: 32 bytes, as much as the longest read, in words of 4
static Ring received;                   // that of Wire
static enum { NONE, WORKING, DELETED } driver;
static bool blocked, jammed;

static bool transfer(uint8_t address, int sent, int wanted) {
    while (driver != WORKING) pass(1000);
    if (jammed) {
        pass(2000);
        return false;
    }
    int words = (wanted + 3) / 4 * 4;
    memset(w->data + sent, 0, words);
    bool answered = w->wires == DATA_HELD || (w->wires == GOOD && w->transfer(address, sent, wanted));
    if (w->wires == CLOCK_HELD) {
        pass(blocked ? 2000 : wanted ? 1800000 : 800000);
        for (int i = 0; i < words && !blocked; i++) buffer.put(0xFF);            // this comes later. Its value is assumed
        blocked = true;
        jammed = w->jams;
        return false;
    }
    blocked = false;
    // Slow wires: each transfer is held up for as long as the driver waits, and then refused.
    pass(w->wires == SLOW ? (wanted ? 1800000 : 800000) : (answered ? 2 + 9 * (1 + sent + wanted) : 11) * 10);
    if (!answered) buffer = {};
    for (int i = 0; answered && i < words; i++) {
        buffer.put(w->data[i]);
        w->data[i] = (uint8_t)buffer.get(0);
    }
    return answered;
}

void TwoWire::begin() { if (connected && !driver) driver = WORKING; }
void TwoWire::end() { driver = DELETED; }
void TwoWire::setClock(uint32_t) { jammed = false; }
void TwoWire::beginTransmission(uint8_t address) {
    to = address;
    queued = 0;
}
size_t TwoWire::write(uint8_t byte) { return write(&byte, 1); }
size_t TwoWire::write(const uint8_t *data, int size) {
    memcpy(sending + queued, data, size);
    queued += size;
    return size;
}
uint8_t TwoWire::endTransmission(bool) {
    memcpy(w->data, sending, queued);
    return transfer(to, queued, 0) ? 0 : 2;
}
size_t TwoWire::requestFrom(uint8_t address, size_t size) {
    if (!transfer(address, 0, (int)size)) return 0;
    for (size_t i = 0; i < size; i++) received.put(w->data[i]);
    return size;
}
int TwoWire::read() { return received.get(0); }

// The pressure sensor's library. The simulated sensor has only three calibration words, T1, T2 and P1. The others are 0, and
// their part of the formulas is left out.

static uint8_t bme;
static TwoWire *bme_wires;
static int T1, T2, P1;

static void bme_read(uint8_t reg, uint8_t *data, int size) {
    bme_wires->beginTransmission(bme);
    bme_wires->write(reg);
    bme_wires->endTransmission();
    if (bme_wires->requestFrom(bme, size)) for (int i = 0; i < size; i++) data[i] = (uint8_t)bme_wires->read();
}
static uint8_t bme_byte(uint8_t reg) {
    uint8_t value = 0;
    bme_read(reg, &value, 1);
    return value;
}
static int bme_raw(uint8_t reg) {
    uint8_t b[3] = {0x80};              // Without an answer they stay what they were, which can be anything. This reads as the ground
    bme_read(reg, b, 3);
    return b[0] << 12 | b[1] << 4 | b[2] >> 4;
}

void BME280::setI2CAddress(uint8_t address) { bme = address; }
bool BME280::beginI2C(TwoWire &wires) {
    static const uint8_t set[4][2] = {{0xF5, 0}, {0xF2, 1}, {0xF4, 0x24}, {0xF4, 0x27}};
    uint8_t words[33];
    bme_wires = &wires;
    delay(2);
    if (bme_byte(0xD0) != 0x60) return false;
    for (int i = 0; i < 33; i++) words[i] = bme_byte((uint8_t)(0x88 + i));
    T1 = words[0] | words[1] << 8;
    T2 = words[2] | words[3] << 8;
    P1 = words[6] | words[7] << 8;
    for (int i = 0; i < 15; i++) bme_byte(0xF4);         // it reads each setting before it writes it, in 15 reads and 12 writes
    for (int i = 0; i < 12; i++) {
        wires.beginTransmission(bme);
        wires.write(set[i / 3], 2);
        wires.endTransmission();
    }
    return bme_byte(0xD0) == 0x60;
}
float BME280::readTempC() { return (float)((bme_raw(0xFA) / 16384.0 - T1 / 1024.0) * T2 / 5120); }
float BME280::readFloatPressure() { return P1 ? (float)((1048576 - bme_raw(0xF7)) * 6250.0 / P1) : 0; }

// The memory card, through SdFat at 12 MHz

static const char FOLDER = 0;
static const void *held;                // whose sector is in memory: a file's or the folder's
static bool dirty;

static bool sector(bool writing) {
    uint64_t wait = w->card == CARD_OUT ? NEVER : w->busy_to > w->now ? w->busy_to - w->now : 0;
    pass(least(wait, 300000));
    if (wait > 300000) return false;    // without a card the data wire is taken to be low, as from a busy card
    pass(350);
    if (w->card == CARD_OUT) return false;                  // taken out in the meantime
    if (!writing) return true;
    w->busy_to = w->now + w->busy + w->pause;
    w->pause = 0;
    return w->card != CARD_REFUSES;
}

// Get a sector into memory. A changed one that is there is written first. A new sector at a file's end needs no reading.
static bool hold(const void *whose, bool is_new) {
    if (held == whose && !is_new) return true;
    if (dirty && !sector(true)) return false;
    dirty = false;
    held = whose;
    return is_new || sector(false);
}

static bool search(const char *name, bool *found) {
    int place = w->find(name);
    *found = place >= 0;
    if (!hold(&FOLDER, true)) return false;
    for (int n = (*found ? place : (int)w->files) * 96 / 512; n >= 0; n--) if (!sector(false)) return false;     // 96 bytes a file
    return true;
}

bool SdFs::begin(SdSpiConfig config) {
    held = nullptr;
    dirty = false;
    if (w->card == CARD_OUT || !card_on || config.select != 23) {
        pass(3000000);                  // 10 tries of 300 ms
        return false;
    }
    pass(200000);                       // assumed. The SD standard allows a card 1 s to start
    return sector(false);
}
bool SdFs::exists(const char *name) {
    bool found;
    return search(name, &found) && found;
}

bool FsFile::open(const char *new_name, int how) {      // to read, or to write a new file. Anything else could write over an old one
    bool found;
    if (how == O_RDONLY) {
        is_open = search(new_name, &found) && found && w->load(new_name) >= 0;      // a full folder says that every name is taken
        snprintf(name, sizeof name, "%s", new_name);
        return is_open;
    }
    if (how != (O_WRONLY | O_CREAT | O_EXCL) || !search(new_name, &found) || found || !sector(true)) return false;
    snprintf(name, sizeof name, "%s", new_name);
    is_open = true;
    size = 0;
    w->save(name, fresh, 0, 1);
    return true;
}

int FsFile::read(void *data, size_t count) {            // the first bytes of a small file
    if (!is_open || !hold(this, false)) return -1;
    int there = w->load(name);
    if (there > (int)count) there = (int)count;
    if (there > 0) memcpy(data, w->data, (size_t)there);
    return there;
}

size_t FsFile::write(const void *data, size_t count) {
    for (size_t at = 0; at < count;) {
        if (!is_open || (size % (1 << 17) == 0 && !w->room)) return 0;           // clusters of 128 KB on a card of 128 GB
        if (size % (1 << 17) == 0) w->room--;
        if (!hold(this, size % 512 == 0)) return 0;
        size_t part = least(count - at, 512 - size % 512);
        if (used + part > sizeof fresh) {
            w->save(name, fresh, (int)used, 0);
            used = 0;
        }
        memcpy(fresh + used, (const uint8_t *)data + at, part);
        used += part;
        size += (uint32_t)part;
        at += part;
        dirty = changed = true;
    }
    return count;
}

bool FsFile::sync() {
    if (!is_open || !changed) return true;
    changed = false;                    // even if the rest fails. SdFat's next sync() would then try the last write again
    if (!hold(&FOLDER, false) || !sector(true)) return false;                    // writes the data first, then the folder
    w->save(name, fresh, (int)used, 1);
    used = 0;
    return true;
}
bool FsFile::close() {
    bool ok = sync();
    is_open = false;
    used = 0;
    return ok;
}

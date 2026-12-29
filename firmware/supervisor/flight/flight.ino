// Flight program for the SparkFun OpenLog Artemis (hardware 1.0). Build it with
// ../build.sh. It has been compiled, not run on a board.
//
// It logs and prints beacons. Nothing here can transmit unless it is built with
// ../build.sh --satellite, which adds the RockBLOCK 9603 satellite modem.
//
//   RX (pin 13)     FPGA packets, 115200 baud, 3.3 V. The board that this is built
//                   for has that port on other pins: see fpga_wire()
//   Pin 32          FPGA power switch, high = on. Pull it up so that the FPGA
//                   keeps running while this board restarts.
//   Pin 11          battery voltage, through 100 kohm from the battery's + side and
//                   10 kohm to ground: 22 V at most
//   Qwiic           GPS (MAX-M10S, 0x42), BME280 (0x77) and ICM-20948 (0x69)
//                   MCP9601 (0x67) with a type K wire for the outside air. Once it
//                   has answered, the BME280 no longer stands in for it.
//                   With --satellite: SC16IS750 serial adapter (0x4D) to the modem
//
// Each start makes a new set of files. A restart in flight loses at most the last
// 10 s, and the position until the GPS receiver has a fix again:
//   Bnnnnn.BIN  beacons (ground/beacon.py)    Fnnnnn.BIN  raw FPGA bytes (ground/packets.py)
//   Mnnnnn.BIN  motion readings (ground/motion.py)     Pnnnnn.BIN  the number of this program (../number.py)
// The card also holds SEAL.KEY, the key of this flight (ground/seal.py makes it). With it each beacon goes out with a seal that shows
// who made it. Without it, or if it is damaged, they go out without one: a beacon matters more than its seal.
#include <SPI.h>
#include <SdFat.h>
#include <SparkFunBME280.h>
#include <WDT.h>
#include <Wire.h>
#include "motion.h"
#include "probe.h"
#include "satellite.h"
#include "seal.h"
#include "supervisor.h"

#define SATELLITE 0
#define PROGRAM "00000000"

const uint8_t PIN_SD_CS = 23, PIN_SD_POWER = 15, PIN_IMU_CS = 44, PIN_QWIIC_POWER = 18;
const uint8_t PIN_FPGA_POWER = 32, PIN_FPGA_DATA = 13, PIN_BATTERY = 11;
const uint8_t GPS = 0x42, MOTION = 0x69;
const float BATTERY_VOLTS = 11 * 2.0f / 16384;   // the divider, then 14 bits over 2 V
const uint32_t FPGA_OFF_MS = 500, WIRES_OFF_MS = 2000, SD_RETRY_MS = 60000;

TwoWire qwiic(9, 8);
BME280 bme;
SdFs sd;
FsFile beacons, packets, motions, program;
supervisor_t sup;
motion_t motion;
probe_t probe;
seal_t key;
bool bme_ok, sd_ok, has_key, fpga_off, wires_off;
uint32_t second, sd_tried, key_tried, fpga_off_at, wires_off_at;

#if SATELLITE
// Serial adapter registers. The divisor is for a 14.7456 MHz crystal: check the
// adapter that is bought, and its address.
const uint8_t UART = 0x4D, UART_DATA = 0, UART_FIFO = 2, UART_LINE = 3, UART_WAITING = 9;
const uint8_t UART_DIVISOR = 14745600 / 16 / 19200;
satellite_t sat;
uint8_t newest[SEAL_BEACON];
bool have_newest, uart_ok;
uint32_t uart_read;

bool uart_set(uint8_t reg, uint8_t value) {
  qwiic.beginTransmission(UART);
  qwiic.write((uint8_t)(reg << 3));
  qwiic.write(value);
  return qwiic.endTransmission() == 0;
}

int uart_get(uint8_t reg, uint8_t count) {
  qwiic.beginTransmission(UART);
  qwiic.write((uint8_t)(reg << 3));
  if (qwiic.endTransmission(false) != 0) return 0;
  return qwiic.requestFrom(UART, count);
}

void satellite_run(uint32_t now) {
  if (now - uart_read < 20) return;            // 38 bytes at most: the adapter holds 64
  uart_read = now;
  if (!uart_ok) {
    uart_ok = uart_set(UART_LINE, 0x83) && uart_set(0, UART_DIVISOR) && uart_set(1, 0)
           && uart_set(UART_LINE, 0x03) && uart_set(UART_FIFO, 0x07);   // 8N1, buffers on and empty
    return;
  }
  if (uart_get(UART_LINE, 1) != 1 || qwiic.read() != 0x03) { uart_ok = false; return; }   // it has started again
  supervisor_wires(&sup, now);
  if (uart_get(UART_WAITING, 1) != 1) { uart_ok = false; return; }
  uint8_t waiting = qwiic.read();
  while (waiting) {
    int got = uart_get(UART_DATA, waiting < 32 ? waiting : 32);
    if (got <= 0) { uart_ok = false; return; }
    for (int i = 0; i < got; i++) satellite_byte(&sat, qwiic.read(), now);
    waiting -= got < waiting ? got : waiting;
  }
  uint8_t out[SATELLITE_OUT];
  int size = satellite_poll(&sat, have_newest ? newest : nullptr, now, out);
  for (int at = 0; at < size; at += 24) {      // never more than 52 bytes, so they fit
    qwiic.beginTransmission(UART);
    qwiic.write((uint8_t)(UART_DATA << 3));
    qwiic.write(out + at, size - at < 24 ? size - at : 24);
    if (qwiic.endTransmission() != 0) uart_ok = false;
  }
}
#endif

// A stuck program is restarted after 8 s: this only clears the warning at 4 s.
extern "C" void am_watchdog_isr(void) { wdt.clear(); }

void output(uint8_t pin, uint8_t level) {
  pinMode(pin, OUTPUT);
  pin_config(PinName(pin), g_AM_HAL_GPIO_OUTPUT);
  digitalWrite(pin, level);
}

// Serial1 is the chip's second serial port. This is built for the Artemis ATP board, whose Serial1 takes pins 24 and 25 when the
// program starts, and begin() sets no pin. This board's RX pin is 13, so it is given to the port here, the way SparkFun's own
// program for this board does it. Without this no byte of the FPGA would arrive: read from the sources, not seen on a board. The
// weak pull-up (13 to 27 kohm by the chip's data sheet) is theirs too: an open wire, or an FPGA that is still loading its file,
// then reads as silence. It stays on while the FPGA's power is cut. An FPGA without power holds the wire near its dead supply
// through a diode in its pin (Lattice's data sheet), so the pull-up feeds that supply, 0.25 mA at most. Whether the FPGA then
// still restarts in full, only a bench test can show.
void fpga_wire() {
  static_assert(PIN_FPGA_DATA == 13, "AM_HAL_PIN_13_UART1RX is the setting of pin 13 only");
  am_hal_gpio_pincfg_t rx = g_AM_BSP_GPIO_COM_UART_RX;
  rx.uFuncSel = AM_HAL_PIN_13_UART1RX;
  rx.ePullup = AM_HAL_GPIO_PIN_PULLUP_WEAK;
  pin_config(PinName(PIN_FPGA_DATA), rx);
}

// Each look for a name in the folder takes the longer the more files there are, so the watchdog is fed before it.
bool taken(uint32_t n) {                       // a B or a P file can be left over from a set that somebody deleted
  char name[12];
  snprintf(name, sizeof name, "B%05lu.BIN", (unsigned long)n);
  wdt.restart();
  if (sd.exists(name)) return true;
  name[0] = 'P';
  wdt.restart();
  return sd.exists(name);
}

bool open_new(FsFile &file, char *name, char kind) {
  name[0] = kind;
  wdt.restart();
  return file.open(name, O_WRONLY | O_CREAT | O_EXCL);
}

void read_key() {
  FsFile file;
  char text[SEAL_TEXT + 3];                    // what follows the key and the end of its line makes it no key
  key_tried = millis();
  wdt.restart();
  if (!file.open("SEAL.KEY", O_RDONLY)) return;
  int size = file.read(text, sizeof text);
  file.close();
  if (size > 0 && seal_load(&key, text, size)) has_key = true;
}

void open_files() {
  sd_tried = millis();
  beacons.close();
  packets.close();
  motions.close();
  program.close();
  sd_ok = false;
  if (!sd.begin(SdSpiConfig(PIN_SD_CS, SHARED_SPI, SD_SCK_MHZ(12)))) return;
  if (!seal_whole(&key)) read_key();
  uint32_t sets = 0, step = 1;                 // sets of files on the card. In steps that double, then halve, 500 take 17 looks
  while (step < 65536 && taken(sets + step - 1)) { sets += step; step *= 2; }
  while (step /= 2) if (taken(sets + step - 1)) sets += step;
  char name[12];
  snprintf(name, sizeof name, "B%05lu.BIN", (unsigned long)sets);
  if (!open_new(beacons, name, 'B') || !open_new(packets, name, 'F') || !open_new(motions, name, 'M')) return;
  sd_ok = open_new(program, name, 'P') && program.write(PROGRAM, 8) == 8 && program.close();
}

int set_register(uint8_t device, uint8_t reg, uint8_t value) {
  qwiic.beginTransmission(device);
  qwiic.write(reg);
  qwiic.write(value);
  return qwiic.endTransmission() == 0;
}

int get_registers(uint8_t device, uint8_t reg, uint8_t *data, uint8_t size) {
  qwiic.beginTransmission(device);
  qwiic.write(reg);
  if (qwiic.endTransmission(false) != 0 || qwiic.requestFrom(device, size) != size) return 0;
  uint8_t any = 0;
  for (uint8_t i = 0; i < size; i++) any |= data[i] = qwiic.read();
  if (any) supervisor_wires(&sup, millis());   // a data wire that is held low reads as zeros
  return 1;
}

// After a stuck reading the driver gives the next one old bytes, until a part refuses its address. No part has this one.
void wires_clear() { set_register(0x08, 0, 0); }

int motion_write(uint8_t reg, uint8_t value) { return set_register(MOTION, reg, value); }
int motion_read(uint8_t reg, uint8_t *data, uint8_t size) { return get_registers(MOTION, reg, data, size); }
int probe_write(uint8_t reg, uint8_t value) { return set_register(PROBE_ADDRESS, reg, value); }
int probe_read(uint8_t reg, uint8_t *data, uint8_t size) { return get_registers(PROBE_ADDRESS, reg, data, size); }

void gps_send(const uint8_t *data, uint8_t size) {
  qwiic.beginTransmission(GPS);
  qwiic.write(data, size);
  qwiic.endTransmission();
}

void gps_read(uint32_t now) {
  qwiic.beginTransmission(GPS);
  qwiic.write((uint8_t)0xFD);                  // number of bytes waiting, high byte first
  if (qwiic.endTransmission(false) != 0 || qwiic.requestFrom(GPS, (uint8_t)2) != 2) return;
  uint16_t waiting = (uint16_t)qwiic.read() << 8;
  waiting |= (uint8_t)qwiic.read();
  if (waiting) supervisor_wires(&sup, now);
  if (waiting == 0xFFFF) return;
  if (waiting > 512) waiting = 512;            // the rest is read on the next pass
  while (waiting) {
    uint8_t want = waiting < 32 ? waiting : 32;
    uint8_t got = qwiic.requestFrom(GPS, want);
    if (got == 0) return;
    for (uint8_t i = 0; i < got; i++) supervisor_gps_byte(&sup, qwiic.read(), now);
    waiting -= got < waiting ? got : waiting;
  }
}

bool bme_measures() {                          // its library hides failed readings, and what it gives then can be anything
  uint8_t mode;
  return get_registers(0x77, 0xF4, &mode, 1) && (mode & 3) == 3;
}

void wires_read(uint32_t now) {
  wires_clear();
  gps_read(now);
  float outside;
  if (probe_poll(&probe, &outside)) supervisor_outside(&sup, outside, now);
  if (!bme_ok || !bme_measures()) {            // its first result takes 8 ms, so it is read in the next pass
    bme_ok = bme.beginI2C(qwiic);
    return;
  }
  float near_vent = bme.readTempC(), pressure = bme.readFloatPressure();
  bme_ok = bme_measures();
  if (!bme_ok) return;                         // it stopped as it was read
  if (!probe.found && near_vent >= -40) supervisor_outside(&sup, near_vent, now);   // it is rated only down to -40 C
  supervisor_pressure(&sup, pressure, now);
}

void setup() {
  wdt.configure(WDT_16HZ, 64, 128);
  wdt.start();
  output(PIN_FPGA_POWER, HIGH);
  output(PIN_IMU_CS, HIGH);                    // a built-in motion sensor, if fitted, shares the card's bus
  output(PIN_SD_CS, HIGH);
  output(PIN_QWIIC_POWER, HIGH);
  Serial.begin(115200);
  fpga_wire();
  Serial1.begin(115200);
  SPI.begin();
  delay(5);
  output(PIN_SD_POWER, LOW);                   // low = on
  delay(250);
  qwiic.begin();
  bme.setI2CAddress(0x77);
  bme_ok = bme.beginI2C(qwiic);
  open_files();
  analogReadResolution(14);
  supervisor_init(&sup, millis());
  motion_init(&motion, motion_write, motion_read, millis());
  probe_init(&probe, probe_write, probe_read);
#if SATELLITE
  satellite_init(&sat, millis());
#endif
}

void loop() {
  wdt.restart();
  uint32_t now = millis();

  // What waits is read, and what comes meanwhile too, up to 256 bytes of it: with a slow card a packet is still written in one go.
  // If a flipped bit makes the library's count huge or negative, this goes on until the watchdog starts the logger again. That puts
  // the count right.
  for (uint32_t most = Serial1.available() + 256u; most && Serial1.available(); most--) {   // a bound for a wire that never pauses
    uint8_t byte = Serial1.read();
    if (fpga_off) continue;                    // noise from an unpowered board
    supervisor_fpga_byte(&sup, byte, now);
    if (sd_ok && packets.write(byte) != 1) sd_ok = false;
  }

  if (wires_off && now - wires_off_at >= WIRES_OFF_MS) {
    digitalWrite(PIN_QWIIC_POWER, HIGH);
    delay(100);
    qwiic.setClock(100000);                    // switches the chip's side of the wires off and on: a stuck transfer can keep it busy
    wires_clear();
    wires_off = bme_ok = false;                // everything on the wires is set up again
    motion_init(&motion, motion_write, motion_read, millis());
#if SATELLITE
    uart_ok = false;
#endif
  }

  if (now - second >= 1000) {
    second = now;
    supervisor_board(&sup, getTempDegC(), now);          // the logger's own chip: a rough reading
    float volts = analogRead(PIN_BATTERY) * BATTERY_VOLTS;
    if (volts > 2) supervisor_battery(&sup, volts, now); // less means that the wire is off
    if (!wires_off) wires_read(now);
    wdt.restart();                             // slow wires take 7 s in one pass, and a missing card 4 s more
  }

  uint8_t record[MOTION_SIZE];
  if (!wires_off && motion_poll(&motion, millis(), record) && sd_ok) {   // the time of the reading, not of the pass
    sd_ok = motions.write(record, sizeof record) == sizeof record;
  }

  uint8_t said[BEACON_SIZE], beacon[SEAL_BEACON], setup_message[GPS_SETUP_SIZE];
  supervisor_card(&sup, sd_ok);
  int todo = supervisor_poll(&sup, millis(), said);  // not `now`: with slow wires it is seconds old, and so would be the readings
  if (todo & SUPERVISOR_RESET_WIRES) {         // one stuck part can block all the others
    digitalWrite(PIN_QWIIC_POWER, LOW);        // without qwiic.end(): in core 2.2.1 the next transfer would crash
    wires_off = true;
    wires_off_at = millis();                   // not `now`: this pass can have taken longer than the 2 s
  }
  if (todo & SUPERVISOR_SETUP_GPS && !wires_off) {
    supervisor_gps_setup(setup_message);
    gps_send(setup_message, sizeof setup_message);
  }
  if (todo & SUPERVISOR_RESET_FPGA) {
    digitalWrite(PIN_FPGA_POWER, LOW);
    fpga_off = true;
    fpga_off_at = millis();
  }
  if (fpga_off && millis() - fpga_off_at >= FPGA_OFF_MS) {
    digitalWrite(PIN_FPGA_POWER, HIGH);
    fpga_off = false;
  }
  if (todo & SUPERVISOR_BEACON) {
    bme_ok = false;                            // set up again: a calibration word that was misread would spoil every reading
    // If a bit has flipped in the key, it is read again before this beacon, but not more than once a minute. A card that had no key is
    // not searched again: with many old files that takes seconds.
    if (sd_ok && has_key && !seal_whole(&key) && now - key_tried >= SD_RETRY_MS) read_key();
    size_t size = seal_beacon(&key, said, beacon);       // the same bytes go everywhere: the ground compares what came which way
    Serial.write(beacon, size);
#if SATELLITE
    memcpy(newest, beacon, size);
    have_newest = true;
#endif
    if (sd_ok) {
      sd_ok = beacons.write(beacon, size) == size && beacons.sync() && packets.sync() && motions.sync();
    }
  }
#if SATELLITE
  if (!wires_off) satellite_run(now);
#endif
  if (!sd_ok && now - sd_tried >= SD_RETRY_MS) open_files();
}

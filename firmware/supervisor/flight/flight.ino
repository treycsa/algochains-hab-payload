// Flight program for the SparkFun OpenLog Artemis (hardware 1.0). Build it with
// ../build.sh. It has been compiled, not run on a board.
//
// It logs and prints beacons. It has no radio code: nothing here can transmit.
//
//   RX (pin 13)     FPGA packets, 115200 baud, 3.3 V
//   Pin 32          FPGA power switch, high = on. Pull it up so that the FPGA
//                   keeps running while this board restarts.
//   Qwiic           GPS (MAX-M10S, 0x42) and BME280 (0x77)
//
// Each start makes a new pair of files, so a restart in flight loses nothing:
//   Bnnnnn.BIN  beacons (ground/beacon.py)    Fnnnnn.BIN  raw FPGA bytes (ground/packets.py)
#include <SPI.h>
#include <SdFat.h>
#include <SparkFunBME280.h>
#include <WDT.h>
#include <Wire.h>
#include "supervisor.h"

const uint8_t PIN_SD_CS = 23, PIN_SD_POWER = 15, PIN_IMU_CS = 44, PIN_QWIIC_POWER = 18;
const uint8_t PIN_FPGA_POWER = 32;
const uint8_t GPS = 0x42;
const uint32_t FPGA_OFF_MS = 500, SD_RETRY_MS = 60000;

TwoWire qwiic(9, 8);
BME280 bme;
SdFs sd;
FsFile beacons, packets;
supervisor_t sup;
bool bme_ok, sd_ok, fpga_off;
uint32_t second, sd_tried, fpga_off_at;

// A stuck program is restarted after 8 s: this only clears the warning at 4 s.
extern "C" void am_watchdog_isr(void) { wdt.clear(); }

void output(uint8_t pin, uint8_t level) {
  pinMode(pin, OUTPUT);
  pin_config(PinName(pin), g_AM_HAL_GPIO_OUTPUT);
  digitalWrite(pin, level);
}

void open_files() {
  sd_tried = millis();
  beacons.close();
  packets.close();
  sd_ok = false;
  if (!sd.begin(SdSpiConfig(PIN_SD_CS, SHARED_SPI, SD_SCK_MHZ(12)))) return;
  char name[12];
  for (uint32_t n = 0; n < 100000; n++) {
    if (n % 100 == 0) wdt.restart();
    snprintf(name, sizeof name, "B%05lu.BIN", (unsigned long)n);
    if (sd.exists(name)) continue;
    if (!beacons.open(name, O_WRONLY | O_CREAT | O_EXCL)) return;
    name[0] = 'F';
    sd_ok = packets.open(name, O_WRONLY | O_CREAT | O_EXCL);
    return;
  }
}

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

void setup() {
  wdt.configure(WDT_16HZ, 64, 128);
  wdt.start();
  output(PIN_FPGA_POWER, HIGH);
  output(PIN_IMU_CS, HIGH);                    // the unused motion sensor shares the card's bus
  output(PIN_SD_CS, HIGH);
  output(PIN_QWIIC_POWER, HIGH);
  Serial.begin(115200);
  Serial1.begin(115200);
  SPI.begin();
  delay(5);
  output(PIN_SD_POWER, LOW);                   // low = on
  delay(250);
  qwiic.begin();
  bme.setI2CAddress(0x77);
  bme_ok = bme.beginI2C(qwiic);
  open_files();
  supervisor_init(&sup, millis());
}

void loop() {
  wdt.restart();
  uint32_t now = millis();

  while (Serial1.available()) {
    uint8_t byte = Serial1.read();
    if (fpga_off) continue;                    // noise from an unpowered board
    supervisor_fpga_byte(&sup, byte, now);
    if (sd_ok && packets.write(byte) != 1) sd_ok = false;
  }

  if (now - second >= 1000) {
    second = now;
    gps_read(now);
    if (!bme_ok) bme_ok = bme.beginI2C(qwiic);
    if (bme_ok) {
      supervisor_outside(&sup, bme.readTempC(), now);
      supervisor_pressure(&sup, bme.readFloatPressure(), now);
    }
  }

  uint8_t beacon[BEACON_SIZE], setup_message[GPS_SETUP_SIZE];
  int todo = supervisor_poll(&sup, now, beacon);
  if (todo & SUPERVISOR_SETUP_GPS) {
    supervisor_gps_setup(setup_message);
    gps_send(setup_message, sizeof setup_message);
  }
  if (todo & SUPERVISOR_RESET_FPGA) {
    digitalWrite(PIN_FPGA_POWER, LOW);
    fpga_off = true;
    fpga_off_at = now;
  }
  if (fpga_off && now - fpga_off_at >= FPGA_OFF_MS) {
    digitalWrite(PIN_FPGA_POWER, HIGH);
    fpga_off = false;
  }
  if (todo & SUPERVISOR_BEACON) {
    Serial.write(beacon, sizeof beacon);
    if (sd_ok) {
      sd_ok = beacons.write(beacon, sizeof beacon) == sizeof beacon && beacons.sync() && packets.sync();
    }
  }
  if (!sd_ok && now - sd_tried >= SD_RETRY_MS) open_files();
}

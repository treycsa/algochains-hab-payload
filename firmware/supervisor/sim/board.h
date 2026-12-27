// What flight/flight.ino uses of the Arduino core and of the libraries SdFat, SparkFun BME280, WDT and Wire, for a computer.
// board.cpp says how it behaves.
#pragma once
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

enum { LOW, HIGH, OUTPUT, g_AM_HAL_GPIO_OUTPUT, SHARED_SPI, WDT_16HZ };
typedef int PinName;

void pinMode(uint8_t pin, int mode);
void pin_config(PinName pin, int config);
void digitalWrite(uint8_t pin, uint8_t level);
void analogReadResolution(int bits);
int analogRead(uint8_t pin);
float getTempDegC();
void delay(uint32_t ms);
uint32_t millis();

extern struct HardwareSerial {
    void begin(unsigned long baud) { ready = baud == 115200; }          // the speed at the other ends of the wires
    size_t write(const uint8_t *data, size_t size);
    int available();
    int read();
    bool ready;
} Serial, Serial1;

extern struct Apollo3WDT {
    void configure(uint8_t clock, uint8_t interrupt, uint8_t reset);
    void start();
    void restart();
    void clear();
} wdt;
extern "C" void am_watchdog_isr(void);

struct TwoWire {
    TwoWire(int data, int clock) : connected(data == 9 && clock == 8) {}
    bool connected;
    void begin();
    void end();
    void setClock(uint32_t hertz);
    void beginTransmission(uint8_t address);
    size_t write(uint8_t byte);
    size_t write(const uint8_t *data, int size);
    uint8_t endTransmission(bool stop = true);
    size_t requestFrom(uint8_t address, size_t size);
    int read();
};

struct BME280 {
    void setI2CAddress(uint8_t address);
    bool beginI2C(TwoWire &wires);
    float readTempC();
    float readFloatPressure();
};

extern struct SPIClass { void begin() {} } SPI;
#define SD_SCK_MHZ(mhz) (1000000UL * (mhz))
struct SdSpiConfig { int select; SdSpiConfig(int select, int, uint32_t) : select(select) {} };

struct SdFs {
    bool begin(SdSpiConfig config);
    bool exists(const char *name);
};

struct FsFile {
    bool open(const char *name, int flags);
    size_t write(uint8_t byte) { return write(&byte, 1); }
    size_t write(const void *data, size_t size);
    bool sync();
    bool close();
    char name[12];
    bool is_open, changed;
    uint32_t size;
    uint8_t fresh[4096];         // written since the last sync, before it is given to fly.py
    size_t used;
};

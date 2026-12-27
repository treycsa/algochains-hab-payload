// Second cut-down for an Arduino Pro Mini 3.3 V, 8 MHz. Compiled, not run on a board.
//   Pin 2  pull pin: connects to ground while it is in
//   Pin 3  gate of the hot-wire switch, high = on. Add 10 kohm from it to ground, so
//          that the wire stays off while the board starts.
//   LED    pin in: short blink every 2 s. Counting: two blinks. Cutting: on. Done: off.
//          Fast flicker: the cut time is not valid and it will never cut.
// Set the time in the build: -DCUT_AFTER_MINUTES=... There is no default on purpose.
#include <EEPROM.h>
#include "cutter.h"

#ifndef CUT_AFTER_MINUTES
#error "Set CUT_AFTER_MINUTES for this flight"
#endif

const uint8_t PIN_SAFE = 2, PIN_WIRE = 3;
cutter_t cutter;
bool valid;

uint8_t get(uint16_t address) { return EEPROM.read(address); }
void set(uint16_t address, uint8_t value) { EEPROM.write(address, value); }
bool pin_in() { return digitalRead(PIN_SAFE) == LOW; }

void setup() {
  digitalWrite(PIN_WIRE, LOW);
  pinMode(PIN_WIRE, OUTPUT);
  pinMode(PIN_SAFE, INPUT_PULLUP);
  pinMode(LED_BUILTIN, OUTPUT);
  delay(10);
  valid = cutter_init(&cutter, get, set, CUT_AFTER_MINUTES, pin_in(), millis());
}

void loop() {
  uint32_t now = millis(), part = now % 2000;
  bool wire = cutter_poll(&cutter, pin_in(), now);
  digitalWrite(PIN_WIRE, wire ? HIGH : LOW);
  bool led = part < 50;
  if (!valid) led = now % 200 < 100;
  else if (cutter.state == CUTTER_COUNTING) led = part < 50 || (part > 250 && part < 300);
  else if (cutter.state == CUTTER_CUTTING) led = true;
  else if (cutter.state == CUTTER_DONE) led = false;
  digitalWrite(LED_BUILTIN, led ? HIGH : LOW);
}

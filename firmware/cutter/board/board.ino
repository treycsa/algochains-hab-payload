// Second cut-down for an Arduino Pro Mini 3.3 V, 8 MHz. Compiled, not run on a board.
//   Pin 2  pull pin: connects to ground while it is in
//   Pin 3  gate of the hot-wire switch, high = on. Add 10 kohm from it to ground, so
//          that the wire stays off while the board starts.
//   LED    pin in: short blink every 2 s. Counting: two blinks. Cutting: on. Done: off.
//          Fast flicker: the cut time is not valid and it will never cut.
// The chip's watchdog starts the program again if it hangs for 8 s. It jumps to the
// start instead of resetting the chip, because this board's usual start-up program
// can hang after a watchdog reset.
// Set the time in the build: -DCUT_AFTER_MINUTES=... There is no default on purpose.
#include <EEPROM.h>
#include <avr/wdt.h>
#include "cutter.h"

static_assert(CUTTER_MEMORY <= E2END + 1, "the progress does not fit in permanent memory");

#ifndef CUT_AFTER_MINUTES
#error "Set CUT_AFTER_MINUTES for this flight"
#endif

const uint8_t PIN_SAFE = 2, PIN_WIRE = 3;
cutter_t cutter;
bool valid;

uint8_t get(uint16_t address) { return EEPROM.read(address); }
void set(uint16_t address, uint8_t value) { wdt_reset(); EEPROM.write(address, value); }
bool pin_in() { return digitalRead(PIN_SAFE) == LOW; }

ISR(WDT_vect, ISR_NAKED) {
  PORTD &= ~_BV(3);                            // the hot wire off first (pin 3)
  asm volatile("jmp 0");
}

void watch() {                                 // interrupt after 8 s, no chip reset
  cli();
  wdt_reset();
  MCUSR &= ~_BV(WDRF);
  WDTCSR = _BV(WDCE) | _BV(WDE);
  WDTCSR = _BV(WDIE) | _BV(WDP3) | _BV(WDP0);
  sei();
}

void setup() {
  digitalWrite(PIN_WIRE, LOW);
  pinMode(PIN_WIRE, OUTPUT);
  watch();
  pinMode(PIN_SAFE, INPUT_PULLUP);
  pinMode(LED_BUILTIN, OUTPUT);
  delay(10);
  valid = cutter_init(&cutter, get, set, CUT_AFTER_MINUTES, pin_in(), millis());
}

void loop() {
  wdt_reset();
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

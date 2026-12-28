"""Record two battery strings on a Raspberry Pi with two Adafruit INA228 power meters, for the cold test T2.

    python meter.py NAME                        both strings, until Ctrl-C
    python meter.py NAME --only main            one string
    python meter.py --read NAME.csv             the result of a finished or broken-off run

Writes one row a second for each string to NAME.csv. The meter for the main string has address 0x40, as delivered, and
the one for the heater's string 0x41 (jumper A0). Over ssh, start it with nohup, and stop it with kill -INT.

The meters add up the energy themselves, so a pause of this program loses none. If a meter loses its power, what it did
not count is missing, and the sum is then "at least". This program cannot see the temperature: T2 also needs the
thermometers. Registers and formulas are those of TI's INA228 datasheet. Tested against a simulated meter only.
"""
import argparse
import csv
import os
import signal
import sys
import time

from receiver import signed

ADDRESS = {"main": 0x40, "heater": 0x41}
EMPTY_V = {"main": 5.9, "heater": 3.2}          # main: POWER_HEATING_BUDGET.md section 7. Heater: 0.8 V a cell, proposed
MARKS_WH = {"main": (10.8, 7.2), "heater": (11.3, 7.5)}             # BENCH_TESTS.md T2: to pass, and to fly at all

CONFIG, ADC_CONFIG, SHUNT_CAL, VBUS, CURRENT, ENERGY, MAKER, DEVICE = 0x00, 0x01, 0x02, 0x05, 0x07, 0x09, 0x3E, 0x3F
SHUNT_OHM = 0.015                               # on Adafruit's board
AMP = 10 / 2**19                                # one step of CURRENT, for 10 A at most
VOLT = 195.3125e-6                              # one step of VBUS
WH = 16 * 3.2 * AMP / 3600                      # one step of ENERGY. Its 40 bits last for 298 kWh
SETTINGS = {
    CONFIG: 0x0000,                             # widest range, +-163.84 mV: 10.9 A
    ADC_CONFIG: 0xF902,                         # all the time: 0.54 ms each for voltage and current, average of 16
    SHUNT_CAL: round(13107.2e6 * AMP * SHUNT_OHM),
}
POLL_S = 0.02                                   # a new average is ready every 18 ms. A shorter dip is smoothed
ROW_S = 1
FIELDS = "time", "string", "volts", "volts_min", "amps", "amps_max", "wh", "wh_check", "note"


def open_i2c():
    """Return a function that writes bytes to an address and then reads some back."""
    import fcntl                                # not on Windows, where the tests run too
    try:
        fd = os.open("/dev/i2c-1", os.O_RDWR)
    except OSError as error:
        sys.exit(f"{error}. Is I2C switched on in raspi-config, and is this user in the group i2c?")

    def transfer(address, data, size=0):
        fcntl.ioctl(fd, 0x0703, address)        # I2C_SLAVE
        os.write(fd, bytes(data))
        return os.read(fd, size) if size else b""                   # the meter keeps the register number until the next write
    return transfer


class Meter:
    def __init__(self, transfer, name):
        self.transfer, self.name = transfer, name
        self.before = self.latest = 0           # energy steps: counted before the meter's last restart, and since
        self.check = 0.0                        # Wh, added up here from volts and amps, to compare
        self.last = None                        # time and watts of the last reading
        self.clear()

    def clear(self):
        self.volts, self.amps = [], []

    def read(self, register, size=2):
        data = self.transfer(ADDRESS[self.name], [register], size)
        if len(data) != size:
            raise OSError("short answer")
        return int.from_bytes(data, "big")

    def write(self, register, value):
        self.transfer(ADDRESS[self.name], [register, *value.to_bytes(2, "big")])

    def set_up(self):
        """Start from the reset state, with no energy counted."""
        self.write(CONFIG, 0x8000)              # RST, which clears itself
        time.sleep(0.01)
        for register, value in SETTINGS.items():
            self.write(register, value)
        self.before, self.latest = self.before + self.latest, 0

    def is_ina228(self):
        return self.read(MAKER) == 0x5449 and self.read(DEVICE) >> 4 == 0x228

    def poll(self, now):
        volts = signed(self.read(VBUS, 3) >> 4, 20) * VOLT
        amps = signed(self.read(CURRENT, 3) >> 4, 20) * AMP
        if self.read(MAKER) != 0x5449:          # a stuck wire answers too, with all zeros or all ones
            raise OSError("not the meter's answer")
        if self.last:
            self.check += self.last[1] * (now - self.last[0]) / 3600
        self.last = now, abs(volts * amps)      # the meter counts both directions as positive too
        self.volts.append(volts)
        self.amps.append(amps)

    def row(self):
        """The last second as a dictionary. Readings count only if the meter still has its settings after them."""
        note, reading = "", {}
        try:
            energy = self.read(ENERGY, 5)
            if not self.is_ina228():
                note = "no answer"
            elif any(self.read(register) != value for register, value in SETTINGS.items()) or energy < self.latest:
                self.set_up()
                note = "restart"
            else:
                self.latest = energy
                if self.volts:
                    amps = sum(self.amps) / len(self.amps)
                    reading = dict(volts=f"{sum(self.volts) / len(self.volts):.3f}", volts_min=f"{min(self.volts):.3f}",
                                   amps=f"{amps:.4f}", amps_max=f"{max(self.amps):.4f}")
                    note = "backwards" if amps < -0.01 else ""
        except OSError:
            note = "no answer"
        self.clear()
        return {"string": self.name, **reading, "wh": f"{(self.before + self.latest) * WH:.5f}",
                "wh_check": f"{self.check:.5f}", "note": note}


def record(meters, file):
    stop = []
    signal.signal(signal.SIGINT, lambda *_: stop.append(1))         # Ctrl-C ends the loop, never in the middle of a row
    table = csv.DictWriter(file, FIELDS, lineterminator="\n")
    table.writeheader()
    due = time.monotonic() + ROW_S
    while not stop:
        time.sleep(POLL_S)
        now = time.monotonic()
        for meter in meters:
            try:
                meter.poll(now)
            except OSError:
                pass                            # row() finds out what is wrong
        if now < due:
            continue
        due = now + ROW_S
        for meter in meters:
            row = {"time": f"{time.time():.3f}", **meter.row()}
            table.writerow(row)
            print(time.strftime("%H:%M:%S UTC", time.gmtime()), row["string"], row.get("volts", "-"), "V", row.get("amps", "-"), "A",
                  row["wh"], "Wh", row["note"], sep="  ", flush=True)
        file.flush()
        os.fsync(file.fileno())                 # on the card now, so that a power cut costs one second


def result(rows, name):
    """What the rows say about one string, as lines of text."""
    rows = [row for row in rows if row["string"] == name and row["note"] is not None]                # None: cut off by a power loss
    if not any(row["volts"] for row in rows):
        return [f"{name}: nothing measured"]
    limit, seen, empty, lowest = EMPTY_V[name], False, None, None
    for row in rows:
        if not row["volts"]:
            continue
        if float(row["volts"]) >= limit:
            seen = True
        elif seen:                              # a pack that was never above the limit was not connected yet
            empty = row
            break
        if seen:
            lowest = min(float(row["volts_min"]), float("inf") if lowest is None else lowest)
    end = empty or rows[-1]
    counted = rows[:rows.index(end) + 1]
    notes = [row["note"] for row in counted]
    wh, check = float(end["wh"]), float(end["wh_check"])
    least = "at least " if "restart" in notes else ""
    lines = [f"{name}: {least}{wh:.2f} Wh " + (f"until it stayed under {limit} V for a second" if empty else "so far. It is not empty yet")]
    if lowest is not None:
        lines.append(f"  lowest voltage before that: {lowest:.2f} V")
    if "restart" in notes:
        lines.append(f"  the meter lost its settings {notes.count('restart')} times. What it had not reported by then is missing")
    if "no answer" in notes:
        lines.append(f"  the meter did not answer in {notes.count('no answer')} seconds")
    if "backwards" in notes:
        lines.append("  the current ran backwards: swap the two wires at the meter's terminals")
    good, fly = MARKS_WH[name]
    if abs(wh - check) > 0.05 + 0.03 * max(wh, check):
        lines.append(f"  NOT MEASURED: volts times amps add up to {check:.2f} Wh, which does not fit")
    elif wh >= good:
        lines.append(f"  meets the {good} Wh of T2, if the thermometers show that the cells were at -30 C")
    elif not empty or least:
        lines.append(f"  NOT MEASURED: T2 asks for {good} Wh")
    else:
        lines.append(f"  FAILS the {good} Wh of T2" + (f", and is below the {fly} Wh without which it cannot fly" if wh < fly else ""))
    return lines


def show(path):
    with open(path, newline="") as file:
        rows = list(csv.DictReader(file))
    for name in ADDRESS:
        if any(row["string"] == name for row in rows):
            print(*result(rows, name), sep="\n")


def main():
    parser = argparse.ArgumentParser(description="Record the energy of the battery strings with INA228 power meters.")
    parser.add_argument("name", metavar="NAME", nargs="?", help="writes NAME.csv, which must not exist yet")
    parser.add_argument("--only", choices=ADDRESS, help="use one meter")
    parser.add_argument("--read", metavar="FILE", help="show the result of a file, and measure nothing")
    args = parser.parse_args()
    if bool(args.name) == bool(args.read):
        parser.error("give either NAME or --read FILE")
    if args.read:
        return show(args.read)
    transfer = open_i2c()
    meters = [Meter(transfer, name) for name in ([args.only] if args.only else ADDRESS)]
    for meter in meters:
        try:
            there = meter.is_ina228()
            if there:
                meter.set_up()
        except OSError:
            there = False
        if not there:
            sys.exit(f"no INA228 answers for the {meter.name} string at address 0x{ADDRESS[meter.name]:02x}: check its wires and jumpers")
    try:
        file = open(args.name + ".csv", "x", newline="")
    except FileExistsError:
        sys.exit(f"{args.name}.csv exists. Take another name: a new run starts at 0 Wh")
    with file:
        record(meters, file)
    show(args.name + ".csv")


if __name__ == "__main__":
    main()

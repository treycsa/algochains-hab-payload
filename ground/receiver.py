"""Receive the payload's radio beacons on a Raspberry Pi with an Adafruit LoRa Radio Bonnet (RFM95W).

    python receiver.py --hz FREQUENCY NAME

Adds every packet heard to NAME.csv, which dashboard.py --radio NAME.csv shows live, and the bytes of each good
beacon to NAME.bin. Listens only: see Radio.write. Stop with Ctrl-C. It also ends when its terminal
closes: over ssh, start it with nohup, and stop it with kill -INT.

The bonnet's radio chip is a Semtech SX1276. Sections and tables are those of its datasheet, revision 7, and
"errata" is Semtech's note on the SX1276/77/78. Tested against a simulated chip only, not yet on a real one.
"""
import argparse
import array
import os
import signal
import struct
import sys
import time

from beacon import FIX, one

LOW_HZ, HIGH_HZ = 903_000_000, 927_000_000      # as in firmware/supervisor/radio.h
POLL_S = 0.05                                   # the shortest packet takes 0.15 s, so only a slow memory card lets two end between polls
CHECK_POLLS = 60                                # look at the settings every 3 s
OP_MODE, IRQ_FLAGS, VERSION = 0x01, 0x12, 0x42
SLEEP, LISTEN = 0x80, 0x85                      # RegOpMode: long range mode, asleep or in continuous receive

# What the chip hears depends on these, and an earlier program may have changed any of them. The radio settings are those of
# firmware/supervisor/radio.c. The clock, gain control and PLL registers above 0x40 are left alone, as in Semtech's own driver.
SETTINGS = {
    0x0C: 0x23,                                 # RegLna: highest gain and boost, as table 10 assumes
    0x0F: 0x00,                                 # RegFifoRxBaseAddr
    0x11: 0x00,                                 # RegIrqFlagsMask: hide none
    0x1D: 0x92,                                 # RegModemConfig1: 500 kHz, coding 4/5, with a header
    0x1E: 0xC4,                                 # RegModemConfig2: spreading factor 12, checksum on
    0x20: 0x00, 0x21: 0x08,                     # RegPreamble: 8 symbols
    0x23: 0xFF,                                 # RegMaxPayloadLength: any
    0x24: 0x00,                                 # RegHopPeriod: stay on one frequency
    0x26: 0x04,                                 # RegModemConfig3: low data rate setting off, automatic gain on
    0x27: 0x00,                                 # RegPpmCorrection
    0x31: 0xC3,                                 # RegDetectOptimize: SF7 to SF12, and bit 7 set for 500 kHz (errata 2.3)
    0x33: 0x27, 0x3B: 0x1D,                     # RegInvertIQ, RegInvertIQ2: not inverted, as Semtech's driver writes them
    0x36: 0x02, 0x3A: 0x64,                     # RegHighBwOptimize1, 2: 500 kHz above 862 MHz, in this order (errata 2.1)
    0x37: 0x0A,                                 # RegDetectionThreshold: SF7 to SF12
    0x39: 0x12,                                 # RegSyncWord: private network, the flight chip's 0x1424
}


def open_spi():
    """Return a function that sends bytes to the chip and returns the bytes that came back."""
    import fcntl                                # not on Windows, where the tests run too
    try:
        fd = os.open("/dev/spidev0.1", os.O_RDWR)                   # the bonnet's chip select is CE1
    except OSError as error:
        sys.exit(f"{error}. Is SPI switched on in raspi-config, and is this user in the group spi?")
    fcntl.ioctl(fd, 0x40016B01, b"\0")          # SPI_IOC_WR_MODE: mode 0

    def transfer(data):
        buffer = array.array("B", data)
        at = buffer.buffer_info()[0]
        # struct spi_ioc_transfer: from, to, length, clock in Hz (10 MHz at most, table 11), delay, bits per word
        message = struct.pack("=QQIIHB5x", at, at, len(data), 1_000_000, 0, 8)
        try:
            fcntl.ioctl(fd, 0x40206B00, message)                    # SPI_IOC_MESSAGE(1)
        except OSError:                         # as if the chip did not answer: the program must go on
            return bytes(len(data))
        return bytes(buffer)
    return transfer


def signed(value, bits):                        # two's complement
    return value - (value >> bits - 1 << bits)


class Radio:
    def __init__(self, transfer, hz):
        self.transfer = transfer
        high, middle, low = round(hz * 2**19 / 32e6).to_bytes(3, "big")             # RegFrf (4.1.4)
        self.frequency = {0x06: high, 0x07: middle, 0x08: low}      # in this order: the chip takes it over with the low byte (3.3.3)

    def read(self, register, size=1):
        return self.transfer(bytes([register, *bytes(size)]))[1:]

    def write(self, register, value):
        """The only way to change the chip. It takes no mode but sleep, standby and continuous receive, and never starts the
        sequencer, which can change the mode by itself (RegSeqConfig1, 2.1.8). So nothing here can transmit."""
        if register & 0x7F == OP_MODE and value & 7 not in (0, 1, 5) or register & 0x7F == 0x36 and value & 0x80:
            raise ValueError(f"0x{value:02x} in register 0x{register & 0x7F:02x} is not for a receiver")
        self.transfer(bytes([register | 0x80, value]))

    def go(self, *modes):
        for mode in modes:                      # long range mode can only be chosen or left in sleep (table 42)
            self.write(OP_MODE, mode)
            time.sleep(0.01)                    # the crystal needs 0.25 ms to start (table 7)

    def set_up(self):
        """Start listening. Returns what trouble() then finds."""
        # At power-on the chip calibrates its image rejection and signal strength at 434 MHz only. Repeat that at this frequency
        # (2.1.3.8), before the settings, as Semtech's driver does. The driver also turns the amplifier down first, just in case.
        # This program never touches the amplifier, and in standby it is off (table 22).
        self.go(SLEEP, 0, 1)                    # from any state, as the reset pin is not used, to standby outside long range mode
        for register, value in {**self.frequency, 0x3B: 0x42}.items():              # RegImageCal there: now, and never by itself
            self.write(register, value)
        time.sleep(0.05)                        # the calibration takes about 10 ms
        self.go(0, SLEEP)
        for register, value in SETTINGS.items():
            self.write(register, value)
        self.go(LISTEN)
        self.write(IRQ_FLAGS, 0xFF)             # what an earlier program left there
        return self.trouble()

    def trouble(self):
        """What is wrong with the chip, for the person at the station, or nothing."""
        r = bytearray(1) + self.read(1, VERSION)                    # r[n] is register n
        if r[VERSION] != 0x12:
            return f"the radio chip does not answer (version 0x{r[VERSION]:02x}, not 0x12): is the bonnet on tight?"
        r[0x0C] = r[0x0C] & 0x1F | 0x20         # RegLna shows the gain in use, which changes by itself
        wrong = [f"0x{register:02x} is 0x{r[register]:02x}, not 0x{value:02x}"
                 for register, value in {OP_MODE: LISTEN, **self.frequency, **SETTINGS}.items() if r[register] != value]
        return f"the radio chip does not keep its settings (register {'; '.join(wrong)})" if wrong else ""

    def packet(self):
        """The packet that has ended since the last call, as (result, data, dBm, SNR in dB, offset in Hz), or None."""
        # The flags are read first and alone, so that the registers read next are not older than they are. A chip that
        # is gone, or back in its reset state, can show any flags, but not this mode.
        if not self.read(IRQ_FLAGS)[0] & 0x40 or self.read(OP_MODE)[0] != LISTEN:               # RxDone
            return None
        r = bytes(0x10) + self.read(0x10, 27)                       # r[n] is register n
        self.write(IRQ_FLAGS, r[IRQ_FLAGS])     # before the data is fetched, because the next packet may end meanwhile
        self.write(0x0D, 0)                     # RegFifoAddrPtr
        buffer = self.read(0x00, 256)           # all of it: the packet can go on at the beginning (4.1.2.3)
        start, size = r[0x10], r[0x13]          # RegFifoRxCurrentAddr, RegRxNbBytes
        data = (buffer + buffer)[start:start + size]
        if not r[0x1C] & 0x40:                  # RegHopChannel: sent without a checksum, so an error would raise no flag (4.1.1.6)
            result = "no_crc"
        elif r[IRQ_FLAGS] & 0x20:               # PayloadCrcError
            result = "bad_crc"
        else:
            result = "good" if one(data) else "not_ours"            # exactly one whole beacon, with a seal or without
        snr = signed(r[0x19], 8) / 4            # RegPktSnrValue
        dbm = -157 + r[0x1A] + min(snr, 0)      # RegPktRssiValue (3.5.5: the -157 varies by board, and above -100 dBm the chip reads low)
        # RegFei at 500 kHz (4.1.5). Positive means that this receiver is tuned higher than the payload (4.1.6).
        offset = round(signed(int.from_bytes(r[0x28:0x2B], "big") & 0xFFFFF, 20) * 2**24 / 32e6)
        return result, data, dbm, snr, offset


def say(now, *words):
    print(time.strftime("%H:%M:%S UTC", time.gmtime(now)), *words, sep="  ", flush=True)


class Log:
    def __init__(self, beacons, rows):
        self.beacons, self.rows = beacons, rows
        self.expected = 1 << 32                 # above every counter: nothing is missed before the first beacon
        rows.seek(0)
        whole = rows.read().rfind(b"\n") + 1
        rows.truncate(whole)                    # the power may have gone in the middle of a row
        self.save(rows, b"" if whole else b"time,result,size,rssi_dbm,snr_db,offset_hz,data\n")

    def save(self, file, data):
        file.write(data)
        os.fsync(file.fileno())                 # on the disk now, so that a power cut costs nothing already heard

    def event(self, result, *words):
        now = time.time()
        self.save(self.rows, f"{now:.3f},{result},,,,,\n".encode())
        say(now, result, *words)

    def packet(self, result, data, dbm, snr, offset):
        now = time.time()
        self.save(self.rows, f"{now:.3f},{result},{len(data)},{dbm:g},{snr:g},{offset},{data.hex()}\n".encode())
        figures = f"{dbm:g} dBm", f"SNR {snr:g} dB", f"offset {offset} Hz"
        if result != "good":
            return say(now, result, f"{len(data)} bytes", *figures)
        self.save(self.beacons, data)
        b = one(data)[0]
        missed = max(0, b.counter - self.expected)                  # 0 too when the counter has started again
        self.expected = b.counter + 1
        say(now, f"beacon {b.counter}", f"{b.alt_cm / 100:.0f} m" if b.valid & FIX else "no fix", *figures, f"missed {missed}")


def listen(radio, log):
    stop, polls, before, harmless = [], 0, "", ""
    signal.signal(signal.SIGINT, lambda *_: stop.append(1))         # Ctrl-C ends the loop, never in the middle of a packet
    trouble = radio.set_up()
    log.event("start", trouble or "the radio chip is set up")
    while not stop:
        time.sleep(POLL_S)
        packet = radio.packet()
        if packet:
            log.packet(*packet)
            if packet[0] == "good" and trouble == before:           # a second set-up did not cure it, and the beacon came in anyway
                harmless = trouble
        polls += 1
        # A set-up cuts off a beacon that is on the air, so harmless trouble is left alone.
        if polls % CHECK_POLLS == 0 and (radio.trouble() != trouble or trouble not in ("", harmless)):
            before, trouble = trouble, radio.set_up()
            if radio.read(VERSION)[0] == 0x12:
                log.event("restart", trouble or "the radio chip was set up again")
            elif trouble != before:
                say(time.time(), trouble)
    radio.go(0, SLEEP)
    log.event("stop")


def main():
    parser = argparse.ArgumentParser(description="Receive the payload's radio beacons with an Adafruit LoRa Radio Bonnet.")
    parser.add_argument("--hz", type=int, required=True, metavar="FREQUENCY",
                        help="what the payload sends on, in Hz. There is no default, because none has been chosen for the flight")
    parser.add_argument("name", metavar="NAME", help="adds to NAME.bin and NAME.csv")
    args = parser.parse_args()
    if not LOW_HZ <= args.hz <= HIGH_HZ:
        parser.error(f"--hz must be from {LOW_HZ} to {HIGH_HZ}")
    radio = Radio(open_spi(), args.hz)
    with open(args.name + ".bin", "ab", buffering=0) as beacons, open(args.name + ".csv", "ab+", buffering=0) as rows:
        listen(radio, Log(beacons, rows))


if __name__ == "__main__":
    main()

"""Append a serial port's bytes to a capture file for the dashboard.

    python record.py /dev/cu.usbserial-1 twin.bin

Listens only: it never writes to the port. macOS and Linux need nothing extra.
Windows needs the pyserial package. Stop with Ctrl-C.
"""
import os
import sys


def open_port(name, baud=115200):
    """Return a function that waits for bytes and returns them; b'' means closed."""
    if os.name == "nt":
        import serial
        port = serial.Serial(name, baud)
        return lambda: port.read(max(1, port.in_waiting))
    import termios
    import tty
    fd = os.open(name, os.O_RDONLY | os.O_NOCTTY)
    tty.setraw(fd)
    mode = termios.tcgetattr(fd)
    mode[2] |= termios.CLOCAL | termios.CREAD
    mode[4] = mode[5] = getattr(termios, f"B{baud}")
    termios.tcsetattr(fd, termios.TCSANOW, mode)

    def read():
        try:
            return os.read(fd, 4096)
        except OSError:       # unplugged
            return b""
    return read


def record(read, path):
    with open(path, "ab", buffering=0) as out:
        while data := read():
            out.write(data)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        record(open_port(sys.argv[1]), sys.argv[2])
        sys.exit("The port closed.")
    except KeyboardInterrupt:
        pass

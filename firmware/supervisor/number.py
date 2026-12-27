"""The number of the logger's flight program: the first 8 digits of the SHA-256 of its source files.   python number.py [1]

The logger writes it into Pnnnnn.BIN at each start. If that is the number that this program prints, the logger runs the program of this
folder. 1 is for the version that is built with --satellite. The number does not cover the core and the libraries: build.sh stops if
their versions are not the ones that sim/ imitates.
"""
import hashlib
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
FILES = ["flight/flight.ino", *(f"{part}.{end}" for part in ("supervisor", "beacon", "motion", "probe", "satellite") for end in "ch")]


def number(satellite, folder=HERE):
    """The same for Windows and Unix line ends."""
    total = hashlib.sha256(b"%d" % satellite)
    for name in FILES:
        text = (folder / name).read_bytes().replace(b"\r\n", b"\n")
        total.update(b"\0%s %d\0" % (name.encode(), len(text)) + text)
    return total.hexdigest()[:8]


if __name__ == "__main__":
    print(number(sys.argv[1:] == ["1"]))

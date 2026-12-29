"""The number of the logger's flight program: the first 8 digits of the SHA-256 of its source files.

    python number.py [--satellite]

The logger writes it into Pnnnnn.BIN at each start. If that is the number that this program prints, the logger runs the program of this
folder, built with build.sh. --satellite is for the version that was built with that. The core and the libraries are not read. But
build.sh names their versions, stops if it finds others, and counts for the number too.
"""
import hashlib
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
FILES = ["build.sh", "flight/flight.ino",
         *(f"{part}.{end}" for part in ("supervisor", "beacon", "seal", "motion", "probe", "satellite") for end in "ch")]


def number(satellite, folder=HERE):
    """The same for Windows and Unix line ends."""
    total = hashlib.sha256(b"%d" % satellite)
    for name in FILES:
        text = (folder / name).read_bytes().replace(b"\r\n", b"\n")
        total.update(b"\0%s %d\0" % (name.encode(), len(text)) + text)
    return total.hexdigest()[:8]


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--satellite"]):
        sys.exit("python number.py [--satellite]")
    print(number(len(sys.argv) > 1))

#!/bin/sh
# Compile the second cut-down's timer.   sh build.sh MINUTES
# Needs arduino-cli with the arduino:avr boards.
set -e
[ -n "$1" ] || { echo "usage: sh build.sh MINUTES"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -r "$work"' EXIT
mkdir "$work/board"
cp "$here/board/board.ino" "$here/cutter.c" "$here/cutter.h" "$work/board/"
arduino-cli compile -b arduino:avr:pro:cpu=8MHzatmega328 --warnings all \
  --build-property "compiler.cpp.extra_flags=-DCUT_AFTER_MINUTES=$1" --output-dir "$here/build" "$work/board"

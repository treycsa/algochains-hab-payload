#!/bin/sh
# The fallback flight board, with the same steps and the same proof as the iCEBreaker.
exec sh "$(dirname "$0")/../icebreaker/build.sh" upduino

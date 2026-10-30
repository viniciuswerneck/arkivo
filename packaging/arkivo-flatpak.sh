#!/bin/sh
# Wrapper usado dentro do sandbox Flatpak (/app/bin/arkivo).
export PYTHONPATH=/app/lib/arkivo/src${PYTHONPATH:+:$PYTHONPATH}
exec python3 -m arkivo "$@"

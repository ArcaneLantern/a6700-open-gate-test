#!/bin/bash
# A6700 (firmware 2.00): ddxbase_a6700_v1 + ddxcopy_a6700_v1 dynamic DDX base + shifter fix (D16/E16/Y16/Z16). OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply ddxbase "$@"

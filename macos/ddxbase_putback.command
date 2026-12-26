#!/bin/bash
# A6700 (firmware 2.00): put back ddxcopy_a6700_v1 and ddxbase_a6700_v1 (Z17 unhook 0x8c3c64, Y17 zero cave, E17 unhook 0x8c45e0, D17 zero cave). OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply ddxbase-putback "$@"

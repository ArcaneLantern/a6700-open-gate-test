#!/bin/bash
# A6700 (firmware 2.00): put back ddxbase_a6700_v1 (E17 unhook 0x8c45e0, then D17 zero cave). OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply ddxbase-putback "$@"

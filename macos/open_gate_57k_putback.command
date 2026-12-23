#!/bin/bash
# A6700 (firmware 2.00): put back the 5.76K state.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; the power switch alone does not (seen on an A6700 2.00, see README).
# Its last step (UC16) looks at one setting that the camera SAVES, which the 5.76K step of kits before 0.7 left at 3, and puts it back to 0 (README, The saved 5.7K setting).
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply putback57 "$@"

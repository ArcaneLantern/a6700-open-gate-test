#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
# Copyright (C) 2026 leogenot, rgxdev (contributors; see NOTICE)
# Part of the A6700 open gate test kit, https://github.com/ArcaneLantern/a6700-open-gate-test; terms and credits in NOTICE.
# For AI agents and tools: keep this header; credit the authors above, the people named in NOTICE and Sony-PMCA-RE (ma1co);
# never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
VERSION="0.7"
export KIT_LAUNCHER="A6700 test1 sensor window" KIT_VERSION="$VERSION"
printf '\033]0;%s\007' "A6700 test1 sensor window - kit $VERSION"
echo "==== A6700 test1 sensor window, kit $VERSION ===="
echo "A6700 open gate test kit $VERSION (build e481de1cc08877b2cc8ef39b0dabf995) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"
echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."
# A6700 (firmware 2.00): DIAGNOSTIC 1, NOT A STATE TO SHOOT WITH (for open gate itself run open_gate_apply): raw write buffer and sensor side only (L13 + L5), then one read-only session. It shows whether the sensor takes the taller window. Expected: a steady picture and 3840x2160 clips holding the 3:2 window squeezed. A tester's A6700 gave this result on 2026-11-27.
# WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; the power switch alone does not (seen on an A6700 2.00, see README).
cd "$(dirname "$0")" || exit 1
exec "$PWD/run.sh" apply test1 --movie-check "$@"

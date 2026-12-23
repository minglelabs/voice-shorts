#!/bin/bash
# Build the cast in parallel, four Blender processes at a time (each uses three threads).
cd "$(dirname "$0")/.." || exit 1
B=/Applications/Blender.app/Contents/MacOS/Blender
names=("$@"); [ ${#names[@]} -eq 0 ] && names=(ravel joon tailor dummy bale mother baby cA cB cC cD cE)
mkdir -p out/logs
printf '%s\n' "${names[@]}" | xargs -P 4 -I{} sh -c "$B -b --factory-startup -P blender/build_characters.py -- {} > out/logs/char_{}.log 2>&1; grep -E '^{}:|Error|error|EMPTY' out/logs/char_{}.log | cut -c1-160"

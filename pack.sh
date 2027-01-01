#!/bin/bash
# bash pack.sh : the add-on as one zip that Blender installs, in out/interloper.zip. BLENDER says where Blender is
set -e
cd "$(dirname "$0")"
BLENDER="${BLENDER:-blender}"
rm -rf out/interloper out/interloper.zip
mkdir -p out
cp -r addon/interloper out/interloper
find out/interloper -name __pycache__ -type d -prune -exec rm -r {} +
cp LICENSE THIRD_PARTY.md out/interloper/
"$BLENDER" --command extension validate out/interloper
"$BLENDER" --command extension build --source-dir out/interloper --output-filepath out/interloper.zip
ls -l out/interloper.zip

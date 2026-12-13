#!/bin/sh
# usage: sh make_pt4.sh RESULTS_DIR OUT_DIR   (RESULTS_DIR holds summary4.json and fig4/)
cd "$(dirname "$0")" && cat pt4_helpers.js build_pt4.js > _build4_all.js && NODE_PATH=${NODE_PATH:-/opt/npm-tools/node_modules} node _build4_all.js "$1" "$2"

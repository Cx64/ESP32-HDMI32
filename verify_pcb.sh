#!/usr/bin/env bash
set -euo pipefail

PROJ_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERIFY_DIR="${PROJ_DIR}/build/verify"
mkdir -p "${VERIFY_DIR}" "${PROJ_DIR}/output"

export XDG_CONFIG_HOME="/tmp/kc"
export XDG_DATA_HOME="/tmp/kd"
mkdir -p "${XDG_CONFIG_HOME}/kicad/10.0" "${XDG_DATA_HOME}"
cp -f /usr/share/kicad/template/sym-lib-table /usr/share/kicad/template/fp-lib-table "${XDG_CONFIG_HOME}/kicad/10.0/"

echo "=== [1/4] KiCad Schematic ERC (JSON + TXT) ==="
kicad-cli sch erc \
  --format json \
  --exit-code-violations \
  --output "${VERIFY_DIR}/erc.json" \
  "${PROJ_DIR}/ESP32-HDMI32.kicad_sch"

kicad-cli sch erc \
  --exit-code-violations \
  --output "${PROJ_DIR}/output/erc_report.txt" \
  "${PROJ_DIR}/ESP32-HDMI32.kicad_sch"

echo "=== [2/4] Schematic Exports & Netlist/BOM Assertions ==="
kicad-cli sch export netlist \
  --output "${PROJ_DIR}/output/ESP32-HDMI32.net" \
  "${PROJ_DIR}/ESP32-HDMI32.kicad_sch"

kicad-cli sch export bom \
  --fields 'Reference,Value,Footprint,${QUANTITY},LCSC,${DNP}' \
  --labels 'Designator,Value,Footprint,Qty,LCSC,DNP' \
  --group-by '${VALUE},${FOOTPRINT},LCSC,${DNP}' \
  --output "${PROJ_DIR}/output/ESP32-HDMI32_BOM.csv" \
  "${PROJ_DIR}/ESP32-HDMI32.kicad_sch"

kicad-cli sch export pdf \
  --output "${PROJ_DIR}/output/ESP32-HDMI32_schematics.pdf" \
  "${PROJ_DIR}/ESP32-HDMI32.kicad_sch"

python3 "${PROJ_DIR}/scripts/verify_netlist.py"

echo "=== [3/4] KiCad PCB DRC (JSON + TXT) ==="
kicad-cli pcb drc \
  --format json \
  --exit-code-violations \
  --output "${VERIFY_DIR}/drc.json" \
  "${PROJ_DIR}/ESP32-HDMI32.kicad_pcb"

kicad-cli pcb drc \
  --exit-code-violations \
  --output "${PROJ_DIR}/output/drc_final.txt" \
  "${PROJ_DIR}/ESP32-HDMI32.kicad_pcb"

echo "=== [4/4] JSON Report & Routing Invariant Checks ==="
VERIFY_DIR="${VERIFY_DIR}" python3 - <<'PY'
import json
import os
from pathlib import Path

vdir = Path(os.environ["VERIFY_DIR"])
erc = json.loads((vdir / "erc.json").read_text(encoding="utf-8"))
drc = json.loads((vdir / "drc.json").read_text(encoding="utf-8"))

erc_violations = sum(len(s.get("violations", [])) for s in erc.get("sheets", []))
drc_violations = len(drc.get("violations", []))
drc_unconnected = len(drc.get("unconnected_items", []))

print(f"ERC JSON violations   : {erc_violations}")
print(f"DRC JSON violations   : {drc_violations}")
print(f"DRC JSON unconnected  : {drc_unconnected}")

assert erc_violations == 0, f"ERC JSON has {erc_violations} violations"
assert drc_violations == 0, f"DRC JSON has {drc_violations} violations"
assert drc_unconnected == 0, f"DRC JSON has {drc_unconnected} unconnected items"
PY

echo "ALL V2 VERIFICATION CHECKS PASSED (exit 0)."

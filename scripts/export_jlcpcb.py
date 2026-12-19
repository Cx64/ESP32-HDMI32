import csv
import os
import re
import subprocess
import zipfile
from collections import defaultdict
from pathlib import Path

PROJ_DIR = Path("/home/user/Projects/ESP32-HDMI32")
PCB_PATH = PROJ_DIR / "ESP32-HDMI32.kicad_pcb"
RAW_BOM_PATH = PROJ_DIR / "output" / "ESP32-HDMI32_BOM.csv"
OUT_DIR = PROJ_DIR / "output" / "jlcpcb"
GERBER_DIR = OUT_DIR / "gerbers"
ZIP_PATH = OUT_DIR / "ESP32-HDMI32_gerbers.zip"
CPL_PATH = OUT_DIR / "ESP32-HDMI32_CPL.csv"
BOM_PATH = OUT_DIR / "ESP32-HDMI32_BOM_JLCPCB.csv"
CPL_STD_PATH = OUT_DIR / "ESP32-HDMI32_CPL_Standard.csv"
BOM_STD_PATH = OUT_DIR / "ESP32-HDMI32_BOM_JLCPCB_Standard.csv"

REQUIRED_LAYERS = [
    "F_Cu",
    "In1_Cu",
    "In2_Cu",
    "B_Cu",
    "F_Paste",
    "B_Paste",
    "F_Silkscreen",
    "B_Silkscreen",
    "F_Mask",
    "B_Mask",
    "Edge_Cuts",
]
EXCLUDED_MECH_REFS = {"H1", "H2", "H3", "H4"}
DNP_REFS: set[str] = {"J6", "D3", "D4", "D5", "D6"}
ECONOMIC_EXCLUDED_REFS: set[str] = {"U4"}

# KiCad built-in footprints whose 0° orientation differs from JLCPCB's PnP library
# (verified visually against JLCPCB 3D Pick & Place preview):
# - SOT-223-3_TabPin2 (U1, U2): KiCad 3 pins left / Tab right vs JLCPCB Tab left / 3 pins right (+180°)
# - SOT-23 (Q1, Q2): KiCad 2 pins left / 1 pin right vs JLCPCB 1 pin left / 2 pins right (+180°)
JLCPCB_FOOTPRINT_ROT_OFFSET: dict[str, float] = {
    "SOT-223-3_TabPin2": 180.0,
    "SOT-23": 180.0,
}


def expand_designators(spec: str) -> list[str]:
    """Expand KiCad grouped designator specs like 'C24-C27,C31-C44' into individual refs."""
    out: list[str] = []
    for token in spec.split(","):
        tok = token.strip()
        if not tok:
            continue
        m = re.match(r"^([A-Za-z_]+)(\d+)-([A-Za-z_]+)(\d+)$", tok)
        if m and m.group(1) == m.group(3):
            prefix = m.group(1)
            start = int(m.group(2))
            end = int(m.group(4))
            for idx in range(start, end + 1):
                out.append(f"{prefix}{idx}")
        else:
            out.append(tok)
    return out


def run_kicad(args: list[str], env: dict[str, str]) -> None:
    subprocess.run(["kicad-cli", *args], env=env, check=True)


def export_gerbers_and_zip(env: dict[str, str]) -> None:
    GERBER_DIR.mkdir(parents=True, exist_ok=True)
    for old in GERBER_DIR.iterdir():
        if old.is_file():
            old.unlink()

    run_kicad(
        [
            "pcb",
            "export",
            "gerbers",
            "--layers",
            "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts",
            "--output",
            f"{GERBER_DIR}/",
            str(PCB_PATH),
        ],
        env,
    )
    run_kicad(
        [
            "pcb",
            "export",
            "drill",
            "--excellon-units",
            "mm",
            "--generate-map",
            "--output",
            f"{GERBER_DIR}/",
            str(PCB_PATH),
        ],
        env,
    )

    files = sorted(p for p in GERBER_DIR.iterdir() if p.is_file())
    if not files:
        raise RuntimeError("No Gerber or drill files generated")

    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, arcname=f.name)

    with zipfile.ZipFile(ZIP_PATH, "r") as zf:
        names = zf.namelist()

    for layer_tag in REQUIRED_LAYERS:
        if not any(layer_tag in n for n in names):
            raise RuntimeError(f"Missing Gerber layer '{layer_tag}' in {ZIP_PATH}: {names}")
    if not any(n.lower().endswith(".drl") for n in names):
        raise RuntimeError(f"Missing Excellon .drl drill file in {ZIP_PATH}: {names}")
    print(f"Created {ZIP_PATH} ({ZIP_PATH.stat().st_size} bytes, {len(names)} files inside).")


def export_cpl(env: dict[str, str], out_path: Path, extra_exclude: set[str]) -> set[str]:
    raw_front = OUT_DIR / "_raw_pos_front.csv"
    raw_back = OUT_DIR / "_raw_pos_back.csv"

    run_kicad(
        [
            "pcb",
            "export",
            "pos",
            "--format",
            "csv",
            "--units",
            "mm",
            "--side",
            "front",
            "--exclude-dnp",
            "--output",
            str(raw_front),
            str(PCB_PATH),
        ],
        env,
    )
    run_kicad(
        [
            "pcb",
            "export",
            "pos",
            "--format",
            "csv",
            "--units",
            "mm",
            "--side",
            "back",
            "--exclude-dnp",
            "--output",
            str(raw_back),
            str(PCB_PATH),
        ],
        env,
    )

    with raw_back.open(newline="", encoding="utf-8") as fh:
        back_rows = list(csv.DictReader(fh))
    if back_rows:
        raise RuntimeError(f"Expected 0 assembled parts on B.Cu, found {len(back_rows)}: {back_rows}")

    cpl_refs: set[str] = set()
    cpl_rows: list[list[str]] = []
    rotated_notes: list[str] = []
    with raw_front.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ref = row["Ref"].strip()
            if ref in EXCLUDED_MECH_REFS or ref in extra_exclude:
                continue
            if ref in DNP_REFS:
                raise RuntimeError(f"DNP component {ref} unexpectedly included in front pos export")
            mid_x = f"{float(row['PosX']):.4f}mm"
            mid_y = f"{float(row['PosY']):.4f}mm"
            pkg = row["Package"].strip()
            rot_offset = JLCPCB_FOOTPRINT_ROT_OFFSET.get(pkg, 0.0)
            raw_rot = float(row["Rot"])
            adj_rot = (raw_rot + rot_offset) % 360.0 if rot_offset != 0.0 else raw_rot
            rot = f"{adj_rot:.2f}"
            if rot_offset != 0.0:
                rotated_notes.append(f"{ref} (+{rot_offset:g}°)")
            cpl_rows.append([ref, mid_x, mid_y, "Top", rot])
            cpl_refs.add(ref)

    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        writer.writerows(cpl_rows)

    raw_front.unlink(missing_ok=True)
    raw_back.unlink(missing_ok=True)
    print(f"Created {out_path} ({len(cpl_rows)} top-side SMD parts).")
    if rotated_notes:
        print(f"Applied JLCPCB rotation offset to: {', '.join(rotated_notes)}")
    return cpl_refs


def export_bom(out_path: Path, extra_exclude: set[str]) -> set[str]:
    grouped: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    bom_refs: set[str] = set()

    with RAW_BOM_PATH.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            dnp_val = row.get("DNP", "").strip()
            refs = expand_designators(row["Designator"])
            if dnp_val:
                continue
            comment = row["Value"].strip()
            footprint = row["Footprint"].strip().split(":")[-1]
            lcsc = row["LCSC"].strip()
            if not lcsc:
                raise RuntimeError(f"Missing LCSC Part # for {refs} ({comment})")
            kept_refs: list[str] = []
            for r in refs:
                if r in EXCLUDED_MECH_REFS or r in DNP_REFS:
                    raise RuntimeError(f"Excluded part {r} leaked into active BOM")
                if r in extra_exclude:
                    continue
                kept_refs.append(r)
                bom_refs.add(r)
            if kept_refs:
                grouped[(comment, footprint, lcsc)].extend(kept_refs)

    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (comment, footprint, lcsc), refs in grouped.items():
            writer.writerow([comment, ",".join(refs), footprint, lcsc])

    print(f"Created {out_path} ({len(grouped)} unique BOM lines, {len(bom_refs)} total assembled parts).")
    return bom_refs


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.setdefault("XDG_CONFIG_HOME", "/tmp/kc")
    env.setdefault("XDG_DATA_HOME", "/tmp/kd")

    export_gerbers_and_zip(env)

    # 1. Default Economic PCBA package (U4 excluded -> zero Standard PCBA popup on JLCPCB)
    eco_cpl = export_cpl(env, CPL_PATH, ECONOMIC_EXCLUDED_REFS)
    eco_bom = export_bom(BOM_PATH, ECONOMIC_EXCLUDED_REFS)
    for forbidden in DNP_REFS | EXCLUDED_MECH_REFS | ECONOMIC_EXCLUDED_REFS:
        if forbidden in eco_cpl or forbidden in eco_bom:
            raise RuntimeError(f"Forbidden Economic ref {forbidden} found in Economic JLCPCB outputs")
    if eco_cpl != eco_bom:
        raise RuntimeError(
            f"Economic BOM/CPL mismatch! only_bom={sorted(eco_bom - eco_cpl)}, only_cpl={sorted(eco_cpl - eco_bom)}"
        )
    print(f"VERIFIED (Economic): BOM and CPL match 1:1 across {len(eco_bom)} assembled top-side SMD parts (H1..H4, J6/D3..D6 DNP, U4 excluded).")

    # 2. Optional Turnkey Standard PCBA package (includes U4 ESP32-WROVER-E-N8R8)
    std_cpl = export_cpl(env, CPL_STD_PATH, set())
    std_bom = export_bom(BOM_STD_PATH, set())
    for forbidden in DNP_REFS | EXCLUDED_MECH_REFS:
        if forbidden in std_cpl or forbidden in std_bom:
            raise RuntimeError(f"Forbidden Standard ref {forbidden} found in Standard JLCPCB outputs")
    if std_cpl != std_bom:
        raise RuntimeError(
            f"Standard BOM/CPL mismatch! only_bom={sorted(std_bom - std_cpl)}, only_cpl={sorted(std_cpl - std_bom)}"
        )
    print(f"VERIFIED (Standard): BOM and CPL match 1:1 across {len(std_bom)} assembled top-side SMD parts (H1..H4, J6/D3..D6 DNP excluded).")


if __name__ == "__main__":
    main()

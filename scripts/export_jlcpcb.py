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


def export_cpl(env: dict[str, str]) -> set[str]:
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
    with raw_front.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ref = row["Ref"].strip()
            if ref in EXCLUDED_MECH_REFS:
                continue
            if ref in DNP_REFS:
                raise RuntimeError(f"DNP component {ref} unexpectedly included in front pos export")
            mid_x = f"{float(row['PosX']):.4f}mm"
            mid_y = f"{float(row['PosY']):.4f}mm"
            rot = f"{float(row['Rot']):.2f}"
            cpl_rows.append([ref, mid_x, mid_y, "Top", rot])
            cpl_refs.add(ref)

    with CPL_PATH.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        writer.writerows(cpl_rows)

    raw_front.unlink(missing_ok=True)
    raw_back.unlink(missing_ok=True)
    print(f"Created {CPL_PATH} ({len(cpl_rows)} top-side SMD parts).")
    return cpl_refs


def export_bom() -> set[str]:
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
            for r in refs:
                if r in EXCLUDED_MECH_REFS or r in DNP_REFS:
                    raise RuntimeError(f"Excluded part {r} leaked into active BOM")
                bom_refs.add(r)
            grouped[(comment, footprint, lcsc)].extend(refs)

    with BOM_PATH.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (comment, footprint, lcsc), refs in grouped.items():
            writer.writerow([comment, ",".join(refs), footprint, lcsc])

    print(f"Created {BOM_PATH} ({len(grouped)} unique BOM lines, {len(bom_refs)} total assembled parts).")
    return bom_refs


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.setdefault("XDG_CONFIG_HOME", "/tmp/kc")
    env.setdefault("XDG_DATA_HOME", "/tmp/kd")

    export_gerbers_and_zip(env)
    cpl_refs = export_cpl(env)
    bom_refs = export_bom()

    for forbidden in DNP_REFS | EXCLUDED_MECH_REFS:
        if forbidden in cpl_refs or forbidden in bom_refs:
            raise RuntimeError(f"Forbidden ref {forbidden} found in JLCPCB outputs")

    if cpl_refs != bom_refs:
        only_bom = sorted(bom_refs - cpl_refs)
        only_cpl = sorted(cpl_refs - bom_refs)
        raise RuntimeError(f"BOM/CPL mismatch! only_bom={only_bom}, only_cpl={only_cpl}")

    print(f"VERIFIED: BOM and CPL match 1:1 across {len(bom_refs)} assembled top-side SMD parts (H1..H4, J6/D3..D6 DNP excluded).")


if __name__ == "__main__":
    main()

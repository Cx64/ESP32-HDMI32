import os
import re
import subprocess
from pathlib import Path
import pcbnew

PROJ_DIR = Path("/home/user/Projects/ESP32-HDMI32")
PCB_PATH = PROJ_DIR / "ESP32-HDMI32.kicad_pcb"
DSN_PATH = PROJ_DIR / "output" / "board.dsn"
SES_PATH = PROJ_DIR / "output" / "board.ses"
JAR_PATH = PROJ_DIR / ".venv" / "freerouting.jar"


def mm(val: float) -> int:
    return pcbnew.FromMM(val)


def add_plane_zone(board: pcbnew.BOARD, layer: int, net_name: str, clearance_mm: float = 0.25) -> None:
    ni = board.FindNet(net_name)
    if ni is None:
        raise RuntimeError(f"Net {net_name} not found")
    zone = pcbnew.ZONE(board)
    lset = pcbnew.LSET()
    lset.AddLayer(layer)
    zone.SetLayerSet(lset)
    zone.SetNet(ni)
    zone.SetLocalClearance(mm(clearance_mm))
    zone.SetMinThickness(mm(0.20))
    zone.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    zone.SetThermalReliefGap(mm(0.25))
    zone.SetThermalReliefSpokeWidth(mm(0.30))
    poly = zone.Outline()
    poly.NewOutline()
    poly.Append(mm(100.3), mm(100.3))
    poly.Append(mm(189.7), mm(100.3))
    poly.Append(mm(189.7), mm(164.7))
    poly.Append(mm(100.3), mm(164.7))
    board.Add(zone)


def main() -> None:
    fr_home = Path("/tmp/frhome")
    (fr_home / ".local" / "state").mkdir(parents=True, exist_ok=True)
    (fr_home / ".config").mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["XDG_CONFIG_HOME"] = str(fr_home / ".config")
    env["XDG_STATE_HOME"] = str(fr_home / ".local" / "state")

    # Allow routing on In2.Cu (keep In1.Cu strictly as unbroken GND power plane)
    dsn_text = DSN_PATH.read_text()
    dsn_patched, count = re.subn(
        r"(\(layer In2\.Cu\s+\(type )power(\))",
        r"\1signal\2",
        dsn_text,
        count=1,
    )
    if count == 1:
        dsn_text = dsn_patched
        print("Patched board.dsn: In2.Cu set to (type signal), In1.Cu kept (type power).")
    elif "(layer In2.Cu" in dsn_text and "(type signal)" in dsn_text.split("(layer In2.Cu", 1)[1][:60]:
        print("board.dsn already has In2.Cu set to (type signal).")
    else:
        raise RuntimeError("Could not verify In2.Cu layer type in board.dsn")

    if "(plane GND " not in dsn_text:
        plane_block = (
            "    (plane GND\n"
            "      (polygon In1.Cu 0  100300 -100300  189700 -100300  189700 -164700  100300 -164700  100300 -100300)\n"
            "    )\n"
        )
        if "    (via " not in dsn_text:
            raise RuntimeError("Could not find (via ...) in board.dsn")
        dsn_text = dsn_text.replace("    (via ", plane_block + "    (via ", 1)
        print("Added (plane GND ...) on In1.Cu to board.dsn.")

    DSN_PATH.write_text(dsn_text)

    cmd = [
        "java",
        f"-Duser.home={fr_home}",
        "-Djava.awt.headless=true",
        "-jar",
        str(JAR_PATH),
        "-de",
        str(DSN_PATH),
        "-do",
        str(SES_PATH),
        "--gui.enabled=false",
        "--usage_and_diagnostic_data.disable_analytics=true",
        "--router.autorouter.max_passes=25",
        "--router.optimizer.enabled=false",
    ]
    print("Running Freerouting CLI (streaming output)...")
    subprocess.run(cmd, env=env, check=True)

    board = pcbnew.LoadBoard(str(PCB_PATH))
    ok = pcbnew.ImportSpecctraSES(board, str(SES_PATH))
    if not ok:
        raise RuntimeError("ImportSpecctraSES failed")
    print("Imported SES session into board.")

    # Add In1.Cu GND plane and In2.Cu +3V3_DIG plane (keeping existing antenna keepout zone)
    add_plane_zone(board, pcbnew.In1_Cu, "GND", clearance_mm=0.25)
    add_plane_zone(board, pcbnew.In2_Cu, "+3V3_DIG", clearance_mm=0.25)

    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    print("Filled copper zones (In1.Cu GND, In2.Cu +3V3_DIG).")

    # Verify In1.Cu has 0 tracks and TMDS traces remain strictly on F.Cu with 0 vias
    layer_counts = {pcbnew.F_Cu: 0, pcbnew.In1_Cu: 0, pcbnew.In2_Cu: 0, pcbnew.B_Cu: 0}
    via_count = 0
    for t in board.GetTracks():
        nname = t.GetNetname()
        if isinstance(t, pcbnew.PCB_VIA):
            via_count += 1
            if "TMDS_" in nname:
                raise RuntimeError(f"Unexpected via on TMDS net {nname}")
        elif isinstance(t, pcbnew.PCB_TRACK):
            lyr = t.GetLayer()
            layer_counts[lyr] = layer_counts.get(lyr, 0) + 1
            if "TMDS_" in nname and lyr != pcbnew.F_Cu:
                raise RuntimeError(f"TMDS track on non-F.Cu layer: {nname}")

    print(
        f"Tracks per layer -> F.Cu: {layer_counts[pcbnew.F_Cu]}, "
        f"In1.Cu: {layer_counts[pcbnew.In1_Cu]}, "
        f"In2.Cu: {layer_counts[pcbnew.In2_Cu]}, "
        f"B.Cu: {layer_counts[pcbnew.B_Cu]} | Total vias: {via_count}"
    )
    if layer_counts[pcbnew.In1_Cu] > 0:
        raise RuntimeError(f"Expected 0 tracks on In1.Cu, found {layer_counts[pcbnew.In1_Cu]}")

    board.Save(str(PCB_PATH))
    print(f"Saved routed & plane-filled PCB to {PCB_PATH}")


if __name__ == "__main__":
    main()

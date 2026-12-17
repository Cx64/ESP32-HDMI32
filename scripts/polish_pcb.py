from pathlib import Path
import pcbnew

PCB_PATH = Path("/home/user/Projects/ESP32-HDMI32/ESP32-HDMI32.kicad_pcb")


def mm(val: float) -> int:
    return pcbnew.FromMM(val)


def main() -> None:
    board = pcbnew.LoadBoard(str(PCB_PATH))

    # 1. Reposition the 3 U4 thermal vias that sat at X=149.39 (outside U4:39) into U4:39 left column X=145.11
    moved_vias = 0
    for tr in board.GetTracks():
        if isinstance(tr, pcbnew.PCB_VIA):
            pos = tr.GetPosition()
            x_mm = pcbnew.ToMM(pos.x)
            y_mm = pcbnew.ToMM(pos.y)
            if abs(x_mm - 149.39) < 0.05 and tr.GetNetname() == "GND":
                tr.SetPosition(pcbnew.VECTOR2I(mm(145.11), mm(y_mm)))
                moved_vias += 1

    # 2. Reposition PWR label away from LED1 reference field
    for drw in board.GetDrawings():
        if isinstance(drw, pcbnew.PCB_TEXT) and drw.GetText().strip() == "PWR":
            drw.SetPosition(pcbnew.VECTOR2I(mm(116.5), mm(104.5)))

    # 3. Center U4 Reference designator safely inside ESP32 metal shield area (below pad 39)
    u4 = board.FindFootprintByReference("U4")
    if u4 is not None:
        ref = u4.Reference()
        ref.SetPosition(pcbnew.VECTOR2I(mm(148.0), mm(121.0)))
        ref.SetTextAngle(pcbnew.EDA_ANGLE(0, pcbnew.DEGREES_T))

    # 4. Move connector silkscreen outline graphics on J1..J5 from F.Silkscreen to F.Fab
    #    so silkscreen does not clip pads/holes or Edge.Cuts while preserving F.Fab outlines.
    moved_shapes = 0
    for ref_name in ("J1", "J2", "J3", "J4", "J5"):
        fp = board.FindFootprintByReference(ref_name)
        if fp is None:
            continue
        for gi in fp.GraphicalItems():
            if gi.GetLayer() == pcbnew.F_SilkS:
                gi.SetLayer(pcbnew.F_Fab)
                moved_shapes += 1

    # 5. Re-fill copper zones and verify routing invariants
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())

    in1_tracks = [
        t for t in board.GetTracks()
        if isinstance(t, pcbnew.PCB_TRACK) and not isinstance(t, pcbnew.PCB_VIA) and t.GetLayer() == pcbnew.In1_Cu
    ]
    if in1_tracks:
        raise RuntimeError(f"Expected 0 tracks on In1.Cu, found {len(in1_tracks)}")
    for t in board.GetTracks():
        if "TMDS_" in t.GetNetname():
            if isinstance(t, pcbnew.PCB_VIA):
                raise RuntimeError(f"Unexpected via on TMDS net {t.GetNetname()}")
            if t.GetLayer() != pcbnew.F_Cu:
                raise RuntimeError(f"TMDS track on non-F.Cu layer: {t.GetNetname()}")

    board.Save(str(PCB_PATH))
    print(f"Polished PCB: moved_vias={moved_vias}, moved_connector_silk_to_fab={moved_shapes}, In1.Cu tracks=0")


if __name__ == "__main__":
    main()

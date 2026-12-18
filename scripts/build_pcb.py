import math
import uuid
from pathlib import Path
import pcbnew
from inspect_symbols import parse_sexp

PROJ_DIR = Path("/home/user/Projects/ESP32-HDMI32")
NET_PATH = PROJ_DIR / "output" / "ESP32-HDMI32.net"
PCB_PATH = PROJ_DIR / "ESP32-HDMI32.kicad_pcb"
DSN_PATH = PROJ_DIR / "output" / "board.dsn"
KICAD_FP_DIR = Path("/usr/share/kicad/footprints")
V1_FP_DIR = PROJ_DIR / "libs" / "v1_hdmi.pretty"


def mm(val: float) -> int:
    return pcbnew.FromMM(val)


def pt(x: float, y: float) -> pcbnew.VECTOR2I:
    return pcbnew.VECTOR2I(mm(x), mm(y))


def parse_netlist(net_path: Path):
    tree = parse_sexp(net_path.read_text(encoding="utf-8"))[0]
    comps = {}
    nets = {}

    for item in tree:
        if not isinstance(item, list) or not item:
            continue
        if item[0] == "components":
            for c in item[1:]:
                if not isinstance(c, list) or c[0] != "comp":
                    continue
                ref = next(x[1] for x in c[1:] if isinstance(x, list) and x[0] == "ref")
                val = next(x[1] for x in c[1:] if isinstance(x, list) and x[0] == "value")
                fp = next(x[1] for x in c[1:] if isinstance(x, list) and x[0] == "footprint")
                dnp = False
                lcsc = ""
                tstamp = ""
                sheet_tstamp = ""
                for sub in c[1:]:
                    if isinstance(sub, list):
                        if sub[0] == "property":
                            pname = sub[1][1] if isinstance(sub[1], list) and len(sub[1]) >= 2 else sub[1]
                            pval = sub[2][1] if len(sub) > 2 and isinstance(sub[2], list) and len(sub[2]) >= 2 else ""
                            if pname == "dnp":
                                dnp = True
                            elif pname == "LCSC":
                                lcsc = pval
                        elif sub[0] == "fields":
                            for fld in sub[1:]:
                                if isinstance(fld, list) and fld[0] == "field":
                                    fname = fld[1][1] if isinstance(fld[1], list) and len(fld[1]) >= 2 else fld[1]
                                    if fname == "LCSC" and len(fld) > 2:
                                        lcsc = fld[2]
                        elif sub[0] == "sheetpath":
                            for s in sub[1:]:
                                if isinstance(s, list) and s[0] == "tstamps":
                                    sheet_tstamp = s[1]
                        elif sub[0] == "tstamps":
                            tstamp = sub[1]
                full_path = f"{sheet_tstamp}{tstamp}" if sheet_tstamp and tstamp else tstamp
                comps[ref] = {
                    "ref": ref,
                    "value": val,
                    "footprint": fp,
                    "dnp": dnp,
                    "lcsc": lcsc,
                    "tstamp": full_path,
                }
        elif item[0] == "nets":
            for net in item[1:]:
                if not isinstance(net, list) or net[0] != "net":
                    continue
                name = next(x[1] for x in net[1:] if isinstance(x, list) and x[0] == "name")
                nodes = []
                for sub in net[1:]:
                    if isinstance(sub, list) and sub[0] == "node":
                        ref = next(x[1] for x in sub[1:] if isinstance(x, list) and x[0] == "ref")
                        pin = next(x[1] for x in sub[1:] if isinstance(x, list) and x[0] == "pin")
                        nodes.append((ref, pin))
                nets[name] = nodes
    return comps, nets


def load_fp(fp_id: str) -> pcbnew.FOOTPRINT:
    lib, name = fp_id.split(":", 1)
    lib_dir = str(V1_FP_DIR) if lib == "v1_hdmi" else str(KICAD_FP_DIR / f"{lib}.pretty")
    fp = pcbnew.FootprintLoad(lib_dir, name)
    if fp is None:
        raise RuntimeError(f"Failed to load footprint {fp_id} from {lib_dir}")
    return fp


def set_board_outline_rounded(board: pcbnew.BOARD, x0: float, y0: float, x1: float, y1: float, r: float = 2.0) -> None:
    for d in list(board.GetDrawings()):
        if d.GetLayer() == pcbnew.Edge_Cuts:
            board.Delete(d)

    segs = [
        ((x0 + r, y0), (x1 - r, y0)),
        ((x1, y0 + r), (x1, y1 - r)),
        ((x1 - r, y1), (x0 + r, y1)),
        ((x0, y1 - r), (x0, y0 + r)),
    ]
    for (ax, ay), (bx, by) in segs:
        line = pcbnew.PCB_SHAPE(board)
        line.SetShape(pcbnew.SHAPE_T_SEGMENT)
        line.SetLayer(pcbnew.Edge_Cuts)
        line.SetWidth(mm(0.15))
        line.SetStart(pt(ax, ay))
        line.SetEnd(pt(bx, by))
        board.Add(line)

    corners = [
        ((x0 + r, y0 + r), (x0, y0 + r), (x0 + r, y0)),
        ((x1 - r, y0 + r), (x1 - r, y0), (x1, y0 + r)),
        ((x1 - r, y1 - r), (x1, y1 - r), (x1 - r, y1)),
        ((x0 + r, y1 - r), (x0 + r, y1), (x0, y1 - r)),
    ]
    for (cx, cy), (sx, sy), (ex, ey) in corners:
        arc = pcbnew.PCB_SHAPE(board)
        arc.SetShape(pcbnew.SHAPE_T_ARC)
        arc.SetLayer(pcbnew.Edge_Cuts)
        arc.SetWidth(mm(0.15))
        dx = ((sx - cx) + (ex - cx)) / math.sqrt(2.0)
        dy = ((sy - cy) + (ey - cy)) / math.sqrt(2.0)
        arc.SetArcGeometry(pt(sx, sy), pt(cx + dx, cy + dy), pt(ex, ey))
        board.Add(arc)


def poly_len(pts: list[tuple[float, float]]) -> float:
    return sum(math.hypot(x2 - x1, y2 - y1) for (x1, y1), (x2, y2) in zip(pts, pts[1:]))


def add_track(board: pcbnew.BOARD, net, layer: int, width_mm: float, x1: float, y1: float, x2: float, y2: float, locked: bool = True) -> float:
    if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
        return 0.0
    trk = pcbnew.PCB_TRACK(board)
    trk.SetLayer(layer)
    trk.SetWidth(mm(width_mm))
    trk.SetNet(net)
    trk.SetStart(pt(x1, y1))
    trk.SetEnd(pt(x2, y2))
    trk.SetLocked(locked)
    board.Add(trk)
    return math.hypot(x2 - x1, y2 - y1)


def add_polyline(board: pcbnew.BOARD, net, layer: int, width_mm: float, pts: list[tuple[float, float]], locked: bool = True) -> float:
    total = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        total += add_track(board, net, layer, width_mm, x1, y1, x2, y2, locked=locked)
    return total


def add_via(board: pcbnew.BOARD, net, x: float, y: float, diam_mm: float = 0.5, drill_mm: float = 0.3, locked: bool = True) -> None:
    via = pcbnew.PCB_VIA(board)
    via.SetPosition(pt(x, y))
    via.SetWidth(pcbnew.F_Cu, mm(diam_mm))
    via.SetDrill(mm(drill_mm))
    via.SetViaType(pcbnew.VIATYPE_THROUGH)
    via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    via.SetNet(net)
    via.SetLocked(locked)
    board.Add(via)


def add_silk_text(board: pcbnew.BOARD, text: str, x: float, y: float, size: float = 0.9, thickness: float = 0.15, layer: int = pcbnew.F_SilkS) -> None:
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(pt(x, y))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(thickness))
    board.Add(t)


def add_rect_zone(
    board: pcbnew.BOARD,
    x0: float, y0: float, x1: float, y1: float,
    layers: list[int],
    net=None,
    is_keepout: bool = False,
    clearance_mm: float = 0.25,
    priority: int = 0,
) -> pcbnew.ZONE:
    zone = pcbnew.ZONE(board)
    lset = pcbnew.LSET()
    for lyr in layers:
        lset.AddLayer(lyr)
    zone.SetLayerSet(lset)
    zone.SetAssignedPriority(priority)

    poly = zone.Outline()
    poly.NewOutline()
    poly.Append(mm(x0), mm(y0))
    poly.Append(mm(x1), mm(y0))
    poly.Append(mm(x1), mm(y1))
    poly.Append(mm(x0), mm(y1))

    if is_keepout:
        zone.SetIsRuleArea(True)
        zone.SetDoNotAllowTracks(True)
        zone.SetDoNotAllowVias(True)
        zone.SetDoNotAllowZoneFills(True)
        zone.SetDoNotAllowPads(True)
        zone.SetDoNotAllowFootprints(False)
    else:
        zone.SetNet(net)
        zone.SetLocalClearance(mm(clearance_mm))
        zone.SetMinThickness(mm(0.20))
        zone.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        zone.SetThermalReliefGap(mm(0.25))
        zone.SetThermalReliefSpokeWidth(mm(0.30))
    board.Add(zone)
    return zone


def pad_xy(fp: pcbnew.FOOTPRINT, pad_name: str) -> tuple[float, float]:
    for p in fp.Pads():
        if p.GetName() == pad_name:
            pos = p.GetPosition()
            return pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
    raise KeyError(f"Pad {pad_name} not found on {fp.GetReference()}")


def insert_length_jog(pts: list[tuple[float, float]], seg_idx: int, extra_len: float, direction: float) -> list[tuple[float, float]]:
    """Insert a symmetric 45-degree trapezoidal detour on vertical segment (pts[seg_idx] -> pts[seg_idx+1]).
    With 45-deg slopes of height d and flat length f: detour adds 2*d*(sqrt(2)-1) = 0.8284*d.
    """
    if extra_len <= 0.02:
        return pts
    (x, y1), (x2, y2) = pts[seg_idx], pts[seg_idx + 1]
    assert abs(x - x2) < 1e-4, "Jog requires vertical segment"
    dy_sign = 1.0 if y2 > y1 else -1.0
    d = min(extra_len / (2.0 * (math.sqrt(2.0) - 1.0)), abs(y2 - y1) * 0.38)
    ymid = (y1 + y2) / 2.0
    detour = [
        (x, ymid - dy_sign * d * 1.2),
        (x + direction * d, ymid - dy_sign * d * 0.2),
        (x + direction * d, ymid + dy_sign * d * 0.2),
        (x, ymid + dy_sign * d * 1.2),
    ]
    return pts[: seg_idx + 1] + detour + pts[seg_idx + 1 :]


def main() -> None:
    comps, nets = parse_netlist(NET_PATH)

    board = pcbnew.LoadBoard(str(PCB_PATH))
    for trk in list(board.GetTracks()):
        board.Delete(trk)
    for z in list(board.Zones()):
        board.Delete(z)
    for fp in list(board.GetFootprints()):
        board.Delete(fp)
    for d in list(board.GetDrawings()):
        if isinstance(d, pcbnew.PCB_TEXT):
            board.Delete(d)

    ds = board.GetDesignSettings()
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_MinClearance = mm(0.15)
    ds.m_ViasMinSize = mm(0.50)
    ds.m_ViasMinAnnularWidth = mm(0.10)
    ds.m_MinThroughDrill = mm(0.30)
    ds.m_CopperEdgeClearance = mm(0.30)
    ds.m_HoleClearance = mm(0.25)
    ds.m_HoleToHoleMin = mm(0.25)
    ds.m_MinSilkTextHeight = mm(0.80)
    ds.m_MinSilkTextThickness = mm(0.12)

    # Board outline: 90 x 65 mm (X=100..190, Y=100..165), 2mm corner radius
    set_board_outline_rounded(board, 100.0, 100.0, 190.0, 165.0, r=2.0)

    net_objs = {}
    for nname in nets:
        ni = board.FindNet(nname)
        if ni is None:
            ni = pcbnew.NETINFO_ITEM(board, nname)
            board.Add(ni)
        net_objs[nname] = ni

    # Clean, collision-free 90 x 65 mm V2 placement (100% SMD top-side)
    PLACEMENT: dict[str, tuple[float, float, float]] = {
        # --- Top Edge: ESP32-WROVER-E (antenna X=138..157, Y=100.5..107.0; body Y<=133.5), buttons & LED ---
        "U4": (148.0, 119.5, 0.0),
        "SW1": (122.0, 106.5, 0.0),
        "SW2": (130.5, 106.5, 0.0),
        "SW3": (164.0, 110.5, 0.0),     # CH559_BOOT tactile switch
        "LED1": (113.0, 104.5, 0.0),
        "R3": (113.0, 107.8, 0.0),

        # --- Left Edge: USB-C + Protection + CH340K + Auto-reset ---
        "J1": (104.8, 121.0, 270.0),    # USB-C opening faces LEFT (X=99.6)
        "R1": (112.2, 116.5, 90.0),     # CC1 5.1k
        "R2": (112.2, 120.5, 90.0),     # CC2 5.1k
        "F1": (114.5, 124.8, 0.0),      # 1.5A Polyfuse
        "D1": (114.5, 129.8, 90.0),     # SS34
        "C1": (119.8, 128.8, 90.0),     # 10uF +5V_SYS (0805)
        "C2": (119.8, 132.0, 90.0),     # 100nF +5V_SYS

        "U3": (123.5, 117.5, 90.0),     # CH340K
        "C18": (123.5, 111.8, 0.0),     # 100nF CH340K
        "C19": (123.5, 123.2, 0.0),     # 1uF CH340K
        "R4": (130.0, 113.0, 90.0),     # 100R
        "Q1": (130.5, 117.8, 0.0),      # SS8050 EN
        "Q2": (130.5, 123.2, 0.0),      # SS8050 IO0
        "R5": (134.8, 117.8, 0.0),      # 10k
        "R6": (134.8, 121.0, 0.0),      # 10k
        "R7": (134.8, 124.2, 0.0),      # 10k
        "R8": (134.8, 127.4, 0.0),      # 10k
        "C20": (129.5, 127.4, 90.0),    # 1uF EN delay

        # Power Regulators & Filters (Mid-Left compact block)
        "U1": (109.5, 137.8, 0.0),      # AMS1117-3.3
        "C3": (103.4, 134.6, 0.0),      # 10uF in
        "C4": (103.4, 137.4, 0.0),      # 100nF in
        "C5": (103.4, 140.2, 0.0),      # 10uF out
        "C6": (103.4, 143.0, 0.0),      # 100nF out
        "U2": (121.5, 138.2, 0.0),      # AMS1117-1.8
        "C9": (118.8, 143.5, 0.0),      # 10uF in
        "C10": (122.4, 143.5, 0.0),     # 100nF in
        "C11": (124.2, 132.2, 0.0),     # 10uF out
        "C12": (124.2, 129.6, 0.0),     # 100nF out

        # +3V3_ANA & +1V8_ANA filters + D2 +5V_HDMI in open bay right of U4 (X=160..169, Y=115..127)
        "FB2": (161.5, 116.5, 0.0),     # 600R +1V8_ANA
        "C13": (161.5, 119.5, 0.0),     # 10uF +1V8_ANA
        "C14": (161.5, 122.5, 0.0),     # 100nF +1V8_ANA
        "FB1": (166.5, 116.5, 0.0),     # 600R +3V3_ANA
        "C7": (166.5, 119.5, 0.0),      # 10uF +3V3_ANA
        "C8": (166.5, 122.5, 0.0),      # 100nF +3V3_ANA
        "D2": (162.5, 125.6, 0.0),      # SS14 +5V_HDMI
        "C15": (167.2, 125.6, 90.0),    # 100nF +5V_HDMI

        # ESP32 Decoupling (near pin 2 at X=139, Y=108.07)
        "C21": (135.5, 110.5, 0.0),     # 10uF ESP32 (0805)
        "C22": (135.5, 113.8, 0.0),     # 100nF ESP32

        # --- CH559L HIDman Bridge & 3.3V PS/2 Coupling ---
        "U6": (132.0, 134.7, 270.0),    # CH559L LQFP-48 (X=127..137, Y=129.7..139.7, opens bay for J6)
        "C47": (139.8, 136.0, 90.0),    # 10uF +5V_SYS CH559 VIN5
        "C48": (142.3, 136.0, 90.0),    # 100nF +5V_SYS CH559 VIN5
        "C49": (144.6, 136.0, 90.0),    # 100nF CH559_V33
        "R41": (146.9, 136.0, 90.0),    # 10k CH559_BOOT -> CH559_V33
        "J6": (135.1, 142.3, 270.0),    # J_CH559_PROG 3-pin 2.54mm DNP header (USB0_DP/DM/GND, NO VBUS)

        # 4x 1k series + 4x 10k 3.3V pull-ups neatly stacked below C47..R41
        "R42": (139.5, 139.8, 90.0),    # 1k KB_CLK
        "R12": (141.8, 139.8, 90.0),    # 10k KB_CLK -> +3V3_DIG
        "R43": (144.1, 139.8, 90.0),    # 1k KB_DATA
        "R13": (146.4, 139.8, 90.0),    # 10k KB_DATA -> +3V3_DIG
        "R44": (139.5, 143.0, 90.0),    # 1k MS_CLK
        "R14": (141.8, 143.0, 90.0),    # 10k MS_CLK -> +3V3_DIG
        "R45": (144.1, 143.0, 90.0),    # 1k MS_DATA
        "R15": (146.4, 143.0, 90.0),    # 10k MS_DATA -> +3V3_DIG

        # --- Bottom-Left Edge: 2x SMD USB-A Host Ports + SY6280AAC + USBLC6-2SC6 ---
        "J3": (117.0, 152.0, 0.0),      # USB-A HOST0 (Flash) flush at Y=165.0
        "D5": (117.0, 146.8, 0.0),      # USBLC6-2SC6 right behind J3 D+/D-
        "U7": (106.0, 152.0, 0.0),      # SY6280AAC 567mA limiter USB0
        "R46": (106.2, 146.5, 0.0),     # 10k EN pull-up USB0 -> +5V_SYS
        "R39": (103.0, 154.6, 90.0),    # 12k ISET USB0
        "C50": (103.0, 149.2, 0.0),     # 10uF IN USB0
        "C52": (112.5, 146.8, 90.0),    # 100uF 1206 VBUS_USB0
        "C54": (109.0, 146.8, 90.0),    # 100nF VBUS_USB0

        "J4": (138.5, 152.0, 0.0),      # USB-A HOST1 flush at Y=165.0 (clear of R38 at 150.5)
        "D6": (138.5, 147.0, 0.0),      # USBLC6-2SC6 right behind J4 D+/D-
        "U8": (127.8, 147.2, 0.0),      # SY6280AAC 567mA limiter USB1
        "R47": (126.2, 143.5, 90.0),    # 10k EN pull-up USB1 -> +5V_SYS
        "R40": (127.8, 152.0, 90.0),    # 12k ISET USB1 (between J3/J4)
        "C51": (123.2, 147.2, 90.0),    # 10uF IN USB1
        "C53": (134.0, 147.0, 90.0),    # 100uF 1206 VBUS_USB1
        "C55": (143.5, 147.0, 90.0),    # 100nF VBUS_USB1

        # --- Right Edge: MicroSD Push-Push ---
        "J2": (179.8, 120.5, 0.0),
        "R9": (171.0, 114.0, 0.0),
        "R10": (171.0, 116.8, 0.0),
        "R11": (171.0, 119.6, 0.0),
        "C23": (171.0, 123.0, 0.0),
        "C24": (171.0, 126.2, 0.0),

        # --- Video/Audio/HDMI Straight-Through Block ---
        "U5": (169.25, 138.0, 0.0),     # MS9288C (TMDS centered on J5 TMDS center!)
        "D4": (165.4, 148.0, 180.0),    # ESD0524P (CLK±, D0±)
        "D3": (173.1, 148.0, 180.0),    # ESD0524P (D1±, D2±)
        "J5": (167.5, 157.4, 0.0),      # HDMI-001

        # RGB DAC + Syncs
        "R20": (150.5, 135.5, 0.0),
        "R21": (150.5, 138.0, 0.0),
        "R22": (154.5, 136.8, 90.0),
        "C25": (158.5, 136.8, 0.0),

        "R23": (150.5, 141.0, 0.0),
        "R24": (150.5, 143.5, 0.0),
        "R25": (154.5, 142.2, 90.0),
        "C26": (158.5, 142.2, 0.0),

        "R26": (150.5, 146.5, 0.0),
        "R27": (150.5, 149.0, 0.0),
        "R28": (154.5, 147.8, 90.0),
        "C27": (158.5, 147.8, 0.0),

        "R29": (159.5, 131.5, 0.0),
        "R30": (159.5, 134.0, 0.0),

        # Audio filter & Crystal (non-crossing XTALI/XTALO)
        "R31": (176.5, 130.5, 0.0),
        "C28": (180.5, 130.5, 90.0),
        "C29": (176.5, 133.2, 0.0),
        "C30": (180.5, 133.2, 0.0),

        "Y1": (180.0, 140.0, 0.0),      # 24.576 MHz crystal
        "C46": (175.8, 137.5, 0.0),     # XTALO 18pF (rot=0 -> Pin1 left, Pin2 GND right)
        "C45": (175.8, 142.5, 0.0),     # XTALI 18pF (rot=0 -> Pin1 left, Pin2 GND right)

        # MS9288C support (DDC/HPD well clear of J5 pad 23 at 160.25, 154.78)
        "R34": (176.5, 145.5, 0.0),     # SWREF 1k
        "C44": (162.8, 136.8, 90.0),    # VREF 100nF
        "R32": (184.5, 130.5, 0.0),     # SCL 10k
        "R33": (184.5, 133.2, 0.0),     # SDA 10k
        "R38": (150.5, 152.2, 90.0),    # HPD 100k
        "R37": (152.7, 152.2, 90.0),    # HPD 1k
        "R35": (154.9, 152.2, 90.0),    # DDC SCL 4.7k
        "R36": (157.1, 152.2, 90.0),    # DDC SDA 4.7k

        # MS9288C decoupling caps
        "C31": (164.0, 129.2, 90.0),
        "C32": (166.5, 129.2, 90.0),
        "C33": (169.0, 129.2, 90.0),
        "C34": (171.5, 129.2, 90.0),
        "C35": (185.5, 136.2, 0.0),
        "C36": (185.5, 139.0, 0.0),
        "C37": (185.5, 141.8, 0.0),
        "C38": (185.5, 144.6, 0.0),
        "C39": (185.5, 147.4, 0.0),
        "C40": (179.0, 148.5, 90.0),
        "C41": (181.5, 148.5, 90.0),
        "C42": (184.0, 150.5, 90.0),
        "C43": (186.5, 150.5, 90.0),
    }

    missing = set(comps.keys()) - set(PLACEMENT.keys())
    if missing:
        raise RuntimeError(f"Missing placements for: {sorted(missing)}")

    # Silkscreen reference positions (for key ICs/connectors/buttons, hide dense passive silkscreen on Fab)
    SILK_VISIBLE_REFS = {
        "U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8",
        "J1", "J2", "J3", "J4", "J5", "J6",
        "D1", "D2", "D3", "D4", "D5", "D6",
        "F1", "SW1", "SW2", "SW3", "LED1", "Y1",
    }
    SILK_REF_OFFSETS = {
        "U4": (-10.8, 0.0),
        "U5": (-5.0, -3.5),
        "U6": (0.0, 0.0),
        "U7": (-3.0, 0.0),
        "U8": (0.0, -2.5),
        "J1": (4.5, -5.0),
        "J2": (-7.2, -5.0),
        "J3": (0.0, 6.0),
        "J4": (0.0, 6.0),
        "J5": (-8.5, -5.5),
        "J6": (-4.0, 4.0),
        "SW1": (0.0, 4.2),
        "SW2": (0.0, 4.2),
        "SW3": (0.0, 4.2),
        "D3": (3.0, 0.0),
        "D4": (-3.0, 0.0),
        "D2": (-1.7, 2.6),
        "D5": (3.0, 0.0),
        "D6": (3.0, 0.0),
        "U3": (-4.5, 0.0),
        "Y1": (0.0, -2.5),
    }

    fps: dict[str, pcbnew.FOOTPRINT] = {}
    for ref, c in sorted(comps.items()):
        fp = load_fp(c["footprint"])
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        if c["tstamp"]:
            fp.SetPath(pcbnew.KIID_PATH(c["tstamp"]))
        x, y, rot = PLACEMENT[ref]
        fp.SetPosition(pt(x, y))
        fp.SetOrientationDegrees(rot)
        if c["dnp"]:
            fp.SetDNP(True)
            fp.SetExcludedFromPosFiles(True)
            fp.SetExcludedFromBOM(True)
        else:
            fp.SetExcludedFromPosFiles(False)
            fp.SetExcludedFromBOM(False)

        ref_field = fp.Reference()
        if ref in SILK_VISIBLE_REFS:
            ref_field.SetLayer(pcbnew.F_SilkS)
            ref_field.SetVisible(True)
            ref_field.SetTextSize(pcbnew.VECTOR2I(mm(0.85), mm(0.85)))
            ref_field.SetTextThickness(mm(0.15))
            if ref in SILK_REF_OFFSETS:
                dx, dy = SILK_REF_OFFSETS[ref]
                ref_field.SetPosition(pt(x + dx, y + dy))
        else:
            ref_field.SetLayer(pcbnew.F_Fab)
            ref_field.SetVisible(True)
            ref_field.SetTextSize(pcbnew.VECTOR2I(mm(0.6), mm(0.6)))
            ref_field.SetTextThickness(mm(0.10))

        fp.Value().SetVisible(False)
        board.Add(fp)
        fps[ref] = fp

    # 4x M3 Mounting Holes
    mh_coords = [("H1", 104.5, 104.5), ("H2", 185.5, 104.5), ("H3", 104.5, 160.5), ("H4", 185.5, 160.5)]
    for href, hx, hy in mh_coords:
        mh = load_fp("MountingHole:MountingHole_3.2mm_M3_ISO7380")
        mh.SetReference(href)
        mh.SetValue("M3")
        mh.SetPosition(pt(hx, hy))
        mh.SetExcludedFromBOM(True)
        mh.SetExcludedFromPosFiles(True)
        mh.Reference().SetVisible(False)
        mh.Value().SetVisible(False)
        board.Add(mh)

    # Assign nets to all pads
    for nname, nodes in nets.items():
        ni = net_objs[nname]
        for ref, pin in nodes:
            fp = fps[ref]
            matched = False
            for p in fp.Pads():
                if p.GetName() == pin:
                    p.SetNet(ni)
                    matched = True
            if not matched:
                raise RuntimeError(f"Pad {pin} not found on {ref} ({comps[ref]['footprint']})")

    # 4-Layer ESP32 Antenna Keepout Zone (strictly above U4 pads 1 & 38 at Y=108.07)
    add_rect_zone(
        board, 137.5, 100.0, 158.5, 107.2,
        [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu],
        is_keepout=True,
    )

    nc_mgr = board.GetDesignSettings().m_NetSettings
    for nname, ni in net_objs.items():
        if nname.startswith("/Video_Audio_HDMI/TMDS_") or nname.startswith("TMDS_"):
            ni.SetNetClass(nc_mgr.GetNetClassByName("HDMI_DIFF"))
        elif nname in (
            "GND", "VBUS", "VBUS_FUSED", "+5V_SYS", "+5V_HDMI", "+3V3_DIG", "+3V3_ANA",
            "+1V8", "+1V8_ANA", "/ESP32_SD_PS2/VBUS_USB0", "/ESP32_SD_PS2/VBUS_USB1",
            "/ESP32_SD_PS2/CH559_V33",
        ):
            ni.SetNetClass(nc_mgr.GetNetClassByName("POWER"))

    # --- Pre-Route 4x HDMI TMDS Differential Pairs with Intra-Pair Skew < 0.15 mm ---
    # D4 at (165.4, 148.0, 180): top 5(164.4), 4(164.9), 3-GND(165.4), 2(165.9), 1(166.4)
    #                              bot 6(164.4), 7(164.9), 8-GND(165.4), 9(165.9), 10(166.4)
    # D3 at (173.1, 148.0, 180): top 5(172.1), 4(172.6), 3-GND(173.1), 2(173.6), 1(174.1)
    #                              bot 6(172.1), 7(172.6), 8-GND(173.1), 9(173.6), 10(174.1)
    # Below D4/D3: CLK± fan left (163.8/164.3) and D0± fan right (166.5/167.0) -> 2.2mm window around D4:8 (165.4, 150.2)!
    #              D1± fan left (171.5/172.0) and D2± fan right (174.2/174.7) -> 2.2mm window around D3:8 (173.1, 150.2)!
    raw_routes = [
        ("TMDS_CLK", "-", "14", "D4", "5", "6",  "12", lambda ux, uy, tx, ty, bx, by, jx, jy: (
            [(ux, uy), (ux, 141.70), (tx, 144.75), (tx, ty)],
            [(bx, by), (bx, 148.8), (bx - 0.6, 149.4), (bx - 0.6, 151.4), (jx, 152.6), (jx, jy)],
        )),
        ("TMDS_CLK", "+", "15", "D4", "4", "7",  "10", lambda ux, uy, tx, ty, bx, by, jx, jy: (
            [(ux, uy), (ux, 142.10), (tx, 145.05), (tx, ty)],
            [(bx, by), (bx, 148.8), (bx - 0.6, 149.4), (bx - 0.6, 151.0), (jx, 152.2), (jx, jy)],
        )),
        ("TMDS_D0",  "-", "17", "D4", "2", "9",  "9",  lambda ux, uy, tx, ty, bx, by, jx, jy: (
            [(ux, uy), (ux, 143.6), (tx, 145.8), (tx, ty)],
            [(bx, by), (bx, 148.8), (bx + 0.6, 149.4), (bx + 0.6, 150.6), (jx, 151.8), (jx, jy)],
        )),
        ("TMDS_D0",  "+", "18", "D4", "1", "10", "7",  lambda ux, uy, tx, ty, bx, by, jx, jy: (
            [(ux, uy), (ux, 144.0), (tx, 146.0), (tx, ty)],
            [(bx, by), (bx, 148.8), (bx + 0.6, 149.4), (bx + 0.6, 150.2), (jx, 151.6), (jx, jy)],
        )),
        ("TMDS_D1",  "-", "19", "D3", "5", "6",  "6",  lambda ux, uy, tx, ty, bx, by, jx, jy: (
            [(ux, uy), (ux, 144.0), (tx, 146.0), (tx, ty)],
            [(bx, by), (bx, 148.8), (bx - 0.6, 149.4), (bx - 0.6, 150.2), (jx, 151.6), (jx, jy)],
        )),
        ("TMDS_D1",  "+", "20", "D3", "4", "7",  "4",  lambda ux, uy, tx, ty, bx, by, jx, jy: (
            [(ux, uy), (ux, 143.6), (tx, 145.8), (tx, ty)],
            [(bx, by), (bx, 148.8), (bx - 0.6, 149.4), (bx - 0.6, 150.6), (jx, 151.8), (jx, jy)],
        )),
        ("TMDS_D2",  "-", "22", "D3", "2", "9",  "3",  lambda ux, uy, tx, ty, bx, by, jx, jy: (
            [(ux, uy), (ux, 142.10), (tx, 145.05), (tx, ty)],
            [(bx, by), (bx, 148.8), (bx + 0.6, 149.4), (bx + 0.6, 151.0), (jx, 152.2), (jx, jy)],
        )),
        ("TMDS_D2",  "+", "23", "D3", "1", "10", "1",  lambda ux, uy, tx, ty, bx, by, jx, jy: (
            [(ux, uy), (ux, 141.70), (tx, 144.75), (tx, ty)],
            [(bx, by), (bx, 148.8), (bx + 0.6, 149.4), (bx + 0.6, 151.4), (jx, 152.6), (jx, jy)],
        )),
    ]

    built_paths = {}
    for pair, sign, u5p, esd_ref, ep_top, ep_bot, j5p, pts_fn in raw_routes:
        ux, uy = pad_xy(fps["U5"], u5p)
        tx, ty = pad_xy(fps[esd_ref], ep_top)
        bx, by = pad_xy(fps[esd_ref], ep_bot)
        jx, jy = pad_xy(fps["J5"], j5p)
        p1, p2 = pts_fn(ux, uy, tx, ty, bx, by, jx, jy)
        pmid = [(tx, ty), (bx, by)]
        total_len = poly_len(p1) + poly_len(pmid) + poly_len(p2)
        built_paths[f"{pair}{sign}"] = (p1, pmid, p2, total_len)

    # Length-match each pair to < 0.05 mm using a safe detour on the long diagonal or vertical segment
    # Specifically, jog only on p2[-2]->p2[-1] (vertical into J5, length 1.4-2.0mm) or p1[1]->p1[2] if needed:
    # Even cleaner: jog the OUTER trace of each pair on p2[3]->p2[4] or p2[2]->p2[3] (wide open space!)
    print("\n=== Pre-Routing 4x HDMI TMDS Differential Pairs (Length Matched) ===")
    for pair in ("TMDS_CLK", "TMDS_D0", "TMDS_D1", "TMDS_D2"):
        lp = built_paths[f"{pair}+"][3]
        lm = built_paths[f"{pair}-"][3]
        diff = abs(lp - lm)
        shorter_key = f"{pair}+" if lp < lm else f"{pair}-"
        if diff > 0.05:
            p1, pmid, p2, _ = built_paths[shorter_key]
            # Jog on p2[2]->p2[3] (vertical segment at Y=149.4..151.0, length 1.4-1.7mm)
            # Push AWAY from the partner trace:
            if shorter_key in ("TMDS_CLK-", "TMDS_D1-"):
                jog_dir = -1.0
            elif shorter_key in ("TMDS_D0+", "TMDS_D2+"):
                jog_dir = 1.0
            elif shorter_key in ("TMDS_CLK+", "TMDS_D1+"):
                # Inside toward GND via window (still > 0.45mm from GND via!)
                jog_dir = 1.0
            else:
                jog_dir = -1.0
            p2_mod = insert_length_jog(p2, 2, diff, jog_dir)
            new_len = poly_len(p1) + poly_len(pmid) + poly_len(p2_mod)
            # If remaining diff > 0.10mm, also add remaining diff on p1[0]->p1[1]
            rem = abs(max(lp, lm) - new_len)
            if rem > 0.10:
                p1 = insert_length_jog(p1, 0, rem, jog_dir)
                new_len = poly_len(p1) + poly_len(pmid) + poly_len(p2_mod)
            built_paths[shorter_key] = (p1, pmid, p2_mod, new_len)

        for sign in ("-", "+"):
            k = f"{pair}{sign}"
            p1, pmid, p2, _ = built_paths[k]
            ni = net_objs[f"/Video_Audio_HDMI/{k}"]
            L = (
                add_polyline(board, ni, pcbnew.F_Cu, 0.16, p1, locked=True)
                + add_polyline(board, ni, pcbnew.F_Cu, 0.16, pmid, locked=True)
                + add_polyline(board, ni, pcbnew.F_Cu, 0.16, p2, locked=True)
            )
            print(f"  {k:<10s}: {L:.3f} mm")
        lp2 = poly_len(built_paths[f"{pair}+"][0]) + poly_len(built_paths[f"{pair}+"][1]) + poly_len(built_paths[f"{pair}+"][2])
        lm2 = poly_len(built_paths[f"{pair}-"][0]) + poly_len(built_paths[f"{pair}-"][1]) + poly_len(built_paths[f"{pair}-"][2])
        print(f"  -> {pair} intra-pair skew = {abs(lp2 - lm2):.3f} mm")

    # Pre-escape U5:16 and U5:21 (+1V8_ANA) trapped between TMDS pairs through open channels
    v18_ana_net = net_objs["+1V8_ANA"]
    u5_16 = pad_xy(fps["U5"], "16")
    u5_21 = pad_xy(fps["U5"], "21")
    add_polyline(board, v18_ana_net, pcbnew.F_Cu, 0.18, [
        u5_16, (u5_16[0], 142.50), (167.75, 143.00)
    ], locked=True)
    add_via(board, v18_ana_net, 167.75, 143.00, 0.50, 0.30, locked=True)
    add_polyline(board, v18_ana_net, pcbnew.F_Cu, 0.18, [
        u5_21, (u5_21[0], 142.50), (170.75, 143.00)
    ], locked=True)
    add_via(board, v18_ana_net, 170.75, 143.00, 0.50, 0.30, locked=True)

    # Tie U5 perimeter GND pins inward to the central GND Exposed Pad (frees perimeter fanout lanes)
    gnd_net = net_objs["GND"]
    for pno, dx, dy in (("45", 0.0, 1.2), ("41", 0.0, 1.2), ("2", 1.2, 0.0), ("6", 1.2, 0.0), ("27", -1.2, 0.0)):
        px, py = pad_xy(fps["U5"], pno)
        add_track(board, gnd_net, pcbnew.F_Cu, 0.20, px, py, px + dx, py + dy, locked=True)

    # Pre-escape U5 top-edge +3V3_ANA pins (47, 43, 39, 38) to a shared B.Cu bus at Y=132.20
    v33_ana_net = net_objs["+3V3_ANA"]
    u5_47 = pad_xy(fps["U5"], "47")
    u5_43 = pad_xy(fps["U5"], "43")
    u5_39 = pad_xy(fps["U5"], "39")
    u5_38 = pad_xy(fps["U5"], "38")
    add_track(board, v33_ana_net, pcbnew.F_Cu, 0.20, u5_47[0], u5_47[1], u5_47[0], 132.20, locked=True)
    add_via(board, v33_ana_net, u5_47[0], 132.20, 0.50, 0.30, locked=True)
    add_track(board, v33_ana_net, pcbnew.F_Cu, 0.20, u5_43[0], u5_43[1], u5_43[0], 132.20, locked=True)
    add_via(board, v33_ana_net, u5_43[0], 132.20, 0.50, 0.30, locked=True)
    add_polyline(board, v33_ana_net, pcbnew.F_Cu, 0.20, [
        u5_39, (u5_39[0], 134.10), (170.85, 133.90), (170.85, 132.20)
    ], locked=True)
    add_polyline(board, v33_ana_net, pcbnew.F_Cu, 0.20, [
        u5_38, (u5_38[0], 134.10), (170.85, 133.90)
    ], locked=True)
    add_via(board, v33_ana_net, 170.85, 132.20, 0.50, 0.30, locked=True)
    add_track(board, v33_ana_net, pcbnew.B_Cu, 0.22, u5_47[0], 132.20, 170.85, 132.20, locked=True)

    # --- Thermal & Critical GND Vias (LOCKED) ---
    gnd_net = net_objs["GND"]
    u5_x, u5_y = PLACEMENT["U5"][:2]
    for dx in (-1.1, 0.0, 1.1):
        for dy in (-1.1, 0.0, 1.1):
            add_via(board, gnd_net, u5_x + dx, u5_y + dy, 0.50, 0.30, locked=True)

    for dx in (-1.39, 0.0, 1.39):
        for dy in (-5.01, -3.62, -2.23):
            add_via(board, gnd_net, 146.50 + dx, PLACEMENT["U4"][1] + dy, 0.50, 0.30, locked=True)

    add_via(board, gnd_net, PLACEMENT["U3"][0], PLACEMENT["U3"][1], 0.50, 0.30, locked=True)

    # D3 & D4 GND: tie pin 3 -> pin 8 through center, then drop GND via inside the 2.2mm window at Y=150.2!
    for dref in ("D3", "D4"):
        gx3, gy3 = pad_xy(fps[dref], "3")
        gx8, gy8 = pad_xy(fps[dref], "8")
        add_track(board, gnd_net, pcbnew.F_Cu, 0.20, gx3, gy3, gx8, gy8, locked=True)
        add_track(board, gnd_net, pcbnew.F_Cu, 0.20, gx8, gy8, gx8, gy8 + 1.8, locked=True)
        add_via(board, gnd_net, gx8, gy8 + 1.8, 0.50, 0.30, locked=True)

    # Crystal 24.576 MHz pre-route (C45 & C46 at rot=0: Pin 1 left, Pin 2 GND right)
    xtali_net = net_objs["/Video_Audio_HDMI/XTALI"]
    xtalo_net = net_objs["/Video_Audio_HDMI/XTALO"]
    u5_25 = pad_xy(fps["U5"], "25")  # XTALI (172.15, 140.20)
    u5_26 = pad_xy(fps["U5"], "26")  # XTALO (172.15, 139.80)
    c45_1 = pad_xy(fps["C45"], "1")  # (175.025, 142.5)
    c46_1 = pad_xy(fps["C46"], "1")  # (175.025, 137.5)
    y1_1 = pad_xy(fps["Y1"], "1")    # (178.9, 140.85)
    y1_3 = pad_xy(fps["Y1"], "3")    # (181.1, 139.15)
    add_polyline(board, xtali_net, pcbnew.F_Cu, 0.20, [
        u5_25, (173.4, u5_25[1]), (174.3, c45_1[1]), c45_1, (175.025, 144.0), (178.9, 144.0), y1_1
    ], locked=True)
    add_polyline(board, xtalo_net, pcbnew.F_Cu, 0.20, [
        u5_26, (174.0, u5_26[1]), (174.65, c46_1[1]), c46_1, (175.025, 136.0), (181.1, 136.0), y1_3
    ], locked=True)

    # Clean Silkscreen labels (all >= 0.85 mm height, clear of pads and edges)
    add_silk_text(board, "ESP32-HDMI32 V2.0", 174.5, 104.5, size=1.0, thickness=0.16)
    add_silk_text(board, "USB-C", 105.0, 113.5, size=0.85, thickness=0.15)
    add_silk_text(board, "RESET", 122.0, 102.4, size=0.85, thickness=0.15)
    add_silk_text(board, "BOOT", 130.5, 102.4, size=0.85, thickness=0.15)
    add_silk_text(board, "CH559 BOOT", 164.0, 106.2, size=0.85, thickness=0.15)
    add_silk_text(board, "PWR", 116.5, 104.5, size=0.85, thickness=0.15)
    add_silk_text(board, "MicroSD", 181.5, 110.5, size=0.85, thickness=0.15)
    add_silk_text(board, "USB0", 117.0, 155.0, size=0.85, thickness=0.15)
    add_silk_text(board, "USB1", 138.5, 155.0, size=0.85, thickness=0.15)
    add_silk_text(board, "HDMI", 161.5, 150.2, size=0.85, thickness=0.15)

    board.Save(str(PCB_PATH))
    print(f"\nSaved pre-routed PCB to {PCB_PATH}")

    ok = pcbnew.ExportSpecctraDSN(board, str(DSN_PATH))
    if not ok:
        raise RuntimeError("ExportSpecctraDSN failed")
    print(f"Exported Specctra DSN to {DSN_PATH}")


if __name__ == "__main__":
    main()

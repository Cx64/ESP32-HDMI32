import csv
import sys
from pathlib import Path
from inspect_symbols import parse_sexp

PROJ_DIR = Path("/home/user/Projects/ESP32-HDMI32")
NET_PATH = PROJ_DIR / "output" / "ESP32-HDMI32.net"
BOM_PATH = PROJ_DIR / "output" / "ESP32-HDMI32_BOM.csv"


def load_nets(net_path: Path) -> dict[str, set[tuple[str, str]]]:
    tree = parse_sexp(net_path.read_text(encoding="utf-8"))[0]
    nets_node = next(item for item in tree if isinstance(item, list) and item and item[0] == "nets")
    nets: dict[str, set[tuple[str, str]]] = {}
    for net in nets_node[1:]:
        if not isinstance(net, list) or not net or net[0] != "net":
            continue
        name = ""
        nodes: set[tuple[str, str]] = set()
        for sub in net[1:]:
            if isinstance(sub, list) and sub:
                if sub[0] == "name":
                    name = sub[1]
                elif sub[0] == "node":
                    ref = next(x[1] for x in sub[1:] if isinstance(x, list) and x[0] == "ref")
                    pin = next(x[1] for x in sub[1:] if isinstance(x, list) and x[0] == "pin")
                    nodes.add((ref, pin))
        nets[name] = nodes
    return nets


def net_of(nets: dict[str, set[tuple[str, str]]], ref: str, pin: str) -> tuple[str, set[tuple[str, str]]]:
    for name, nodes in nets.items():
        if (ref, pin) in nodes:
            return name, nodes
    raise AssertionError(f"Pin {ref}:{pin} not found in any net!")


def main() -> int:
    nets = load_nets(NET_PATH)

    # 1. Verify all 18 ESP32 GPIO assignments (1:1 with TTGO VGA32 v1.4 / FabGL2)
    gpio_checks = [
        ("U4", "33", "R21", "1", "GPIO21 -> VGA_R0 (820R)"),
        ("U4", "36", "R20", "1", "GPIO22 -> VGA_R1 (390R)"),
        ("U4", "30", "R24", "1", "GPIO18 -> VGA_G0 (820R)"),
        ("U4", "31", "R23", "1", "GPIO19 -> VGA_G1 (390R)"),
        ("U4", "26", "R27", "1", "GPIO4 -> VGA_B0 (820R)"),
        ("U4", "29", "R26", "1", "GPIO5 -> VGA_B1 (390R)"),
        ("U4", "37", "R29", "1", "GPIO23 -> HSYNC (100R)"),
        ("U4", "23", "R30", "1", "GPIO15 -> VSYNC (100R)"),
        ("U4", "10", "R31", "1", "GPIO25 -> AUDIO_OUT (100R)"),
        ("U4", "9", "R12", "2", "GPIO33 -> KB_CLK_3V3 (10k pull-up +3V3_DIG)"),
        ("U4", "9", "R42", "2", "GPIO33 <- CH559L P0.5 via R42 (1k)"),
        ("U4", "8", "R13", "2", "GPIO32 -> KB_DATA_3V3 (10k pull-up +3V3_DIG)"),
        ("U4", "8", "R43", "2", "GPIO32 <- CH559L P0.3 via R43 (1k)"),
        ("U4", "11", "R14", "2", "GPIO26 -> MS_CLK_3V3 (10k pull-up +3V3_DIG)"),
        ("U4", "11", "R44", "2", "GPIO26 <- CH559L P3.7 via R44 (1k)"),
        ("U4", "12", "R15", "2", "GPIO27 -> MS_DATA_3V3 (10k pull-up +3V3_DIG)"),
        ("U4", "12", "R45", "2", "GPIO27 <- CH559L P4.3 via R45 (1k)"),
        ("U4", "24", "J2", "7", "GPIO2 -> MicroSD MISO"),
        ("U4", "14", "J2", "3", "GPIO12 -> MicroSD MOSI"),
        ("U4", "13", "J2", "5", "GPIO14 -> MicroSD CLK"),
        ("U4", "16", "J2", "2", "GPIO13 -> MicroSD CS"),
        ("U4", "34", "R4", "2", "GPIO3 (RXD0) <- CH340K TXD via 100R"),
        ("U4", "35", "U3", "9", "GPIO1 (TXD0) -> CH340K RXD"),
        ("U4", "3", "Q1", "3", "EN -> Auto-reset Q1 C"),
        ("U4", "25", "Q2", "3", "IO0 -> Auto-reset Q2 C"),
    ]
    for r1, p1, r2, p2, desc in gpio_checks:
        nname, nodes = net_of(nets, r1, p1)
        assert (r2, p2) in nodes, f"FAIL {desc}: ({r2}:{p2}) not in net {nname} ({nodes})"
        print(f"OK   {desc} [{nname}]")

    # 2. Verify GPIO12 / SD_MOSI has ONLY U4:14 and J2:3 (NO pull-up!)
    mosi_name, mosi_nodes = net_of(nets, "U4", "14")
    assert mosi_nodes == {("U4", "14"), ("J2", "3")}, f"FAIL GPIO12 pull-up check: {mosi_nodes}"
    print(f"OK   GPIO12 (SD_MOSI) has strictly 2 nodes {sorted(mosi_nodes)} (no pull-up)")

    # 3. Verify USB-C CC1 & CC2 separate 5.1k resistors to GND
    cc1_name, cc1_nodes = net_of(nets, "J1", "A5")
    cc2_name, cc2_nodes = net_of(nets, "J1", "B5")
    assert cc1_name != cc2_name, "FAIL CC1 and CC2 shorted together!"
    assert ("R1", "1") in cc1_nodes and len(cc1_nodes) == 2, f"FAIL CC1 nodes: {cc1_nodes}"
    assert ("R2", "1") in cc2_nodes and len(cc2_nodes) == 2, f"FAIL CC2 nodes: {cc2_nodes}"
    gnd_name, gnd_nodes = net_of(nets, "J1", "A1B12")
    assert ("R1", "2") in gnd_nodes and ("R2", "2") in gnd_nodes, "FAIL CC1/CC2 not to GND"
    print(f"OK   USB-C CC1 ({cc1_name}) and CC2 ({cc2_name}) have separate 5.1k pull-downs to GND")

    # 4. Verify all 4 TMDS pairs MS9288C <-> ESD0524P (both flow-through pins) <-> HDMI-001
    tmds_checks = [
        ("TMDS_D2+", ("U5", "23"), ("D3", "1"), ("D3", "10"), ("J5", "1")),
        ("TMDS_D2-", ("U5", "22"), ("D3", "2"), ("D3", "9"), ("J5", "3")),
        ("TMDS_D1+", ("U5", "20"), ("D3", "4"), ("D3", "7"), ("J5", "4")),
        ("TMDS_D1-", ("U5", "19"), ("D3", "5"), ("D3", "6"), ("J5", "6")),
        ("TMDS_D0+", ("U5", "18"), ("D4", "1"), ("D4", "10"), ("J5", "7")),
        ("TMDS_D0-", ("U5", "17"), ("D4", "2"), ("D4", "9"), ("J5", "9")),
        ("TMDS_CLK+", ("U5", "15"), ("D4", "4"), ("D4", "7"), ("J5", "10")),
        ("TMDS_CLK-", ("U5", "14"), ("D4", "5"), ("D4", "6"), ("J5", "12")),
    ]
    for label, ms_p, esd_a, esd_b, hdmi_p in tmds_checks:
        nname, nodes = net_of(nets, *ms_p)
        expected = {ms_p, esd_a, esd_b, hdmi_p}
        assert nodes == expected, f"FAIL {label}: got {nodes}, expected {expected}"
        print(f"OK   {label}: {sorted(nodes)} [{nname}]")

    # 5. Verify MS9288C standalone MCUSEL (4), SWREF (13), VREF (37)
    mcusel_name, mcusel_nodes = net_of(nets, "U5", "4")
    assert mcusel_nodes == {("U5", "4")}, f"FAIL MCUSEL connected: {mcusel_nodes}"
    print(f"OK   MS9288C MCUSEL (U5:4) unconnected (standalone internal ROM mode)")

    swref_name, swref_nodes = net_of(nets, "U5", "13")
    assert swref_nodes == {("U5", "13"), ("R34", "1")} and ("R34", "2") in gnd_nodes
    print(f"OK   MS9288C SWREF (U5:13) -> R34 (1k) -> GND")

    vref_name, vref_nodes = net_of(nets, "U5", "37")
    assert vref_nodes == {("U5", "37"), ("C44", "1")} and ("C44", "2") in gnd_nodes
    print(f"OK   MS9288C VREF (U5:37) -> C44 (100nF) -> GND")

    # 6. Verify CH340K 3.3V operation
    v33_name, v33_nodes = net_of(nets, "U1", "2")
    assert ("U3", "7") in v33_nodes and ("U3", "10") in v33_nodes, "FAIL CH340K VCC/V3 not on +3V3_DIG"
    print(f"OK   CH340K VCC (U3:7) & V3 (U3:10) on +3V3_DIG [{v33_name}]")

    # 7. Verify VBUS->D1 (SS34), CH559L (U6) Power/RST/Bootloader, PS/2 3.3V Pull-ups, J_CH559_PROG, and Dual USB-A Host Ports
    vbus_name, vbus_nodes = net_of(nets, "J1", "A4B9")
    assert ("D1", "2") in vbus_nodes, f"FAIL D1:2 not on VBUS ({vbus_name})"
    print(f"OK   USB-C VBUS -> D1 (SS34) direct feed [{vbus_name}]")

    v5_name, v5_nodes = net_of(nets, "D1", "1")
    assert ("U6", "41") in v5_nodes, f"FAIL U6:41 (VIN5) not on +5V_SYS ({v5_name})"
    assert ("FB3", "1") in v5_nodes and ("FB4", "1") in v5_nodes, "FAIL FB3/FB4 input not on +5V_SYS"
    print("OK   FB3 & FB4 (500mA 0805 Basic C1017) fed from +5V_SYS")

    rst_name, rst_nodes = net_of(nets, "U6", "3")
    assert rst_nodes == {("U6", "3")}, f"FAIL U6:3 RST should be NC/floating, got {rst_nodes}"
    print(f"OK   CH559L P5.7/RST (U6:3) left NC/floating [{rst_name}]")

    for rpu in ("R12", "R13", "R14", "R15"):
        assert (rpu, "1") in v33_nodes, f"FAIL {rpu} pull-up not on +3V3_DIG"
        assert (rpu, "1") not in v5_nodes, f"FAIL {rpu} connected to +5V_SYS!"
    print("OK   PS/2 pull-ups R12..R15 strictly on +3V3_DIG (zero +5V_SYS pull-ups)")

    for sig, u6_pin, rser, esp_pin in [
        ("KB_CLK", "35", "R42", "9"),
        ("KB_DATA", "37", "R43", "8"),
        ("MS_CLK", "13", "R44", "11"),
        ("MS_DATA", "14", "R45", "12"),
    ]:
        sn, snodes = net_of(nets, "U6", u6_pin)
        assert (rser, "1") in snodes and len(snodes) == 2, f"FAIL {sig} CH559->Rser: {snodes}"
        en, enodes = net_of(nets, "U4", esp_pin)
        assert (rser, "2") in enodes, f"FAIL {sig} Rser->ESP32: {enodes}"
        print(f"OK   PS/2 {sig}: CH559L (U6:{u6_pin}) -> {rser} (1k) -> ESP32 (U4:{esp_pin})")

    ch_v33_name, ch_v33_nodes = net_of(nets, "U6", "42")
    assert ("C49", "1") in ch_v33_nodes and ("R41", "1") in ch_v33_nodes, f"FAIL CH559_V33: {ch_v33_nodes}"
    assert ("C49", "2") in gnd_nodes and ("U6", "18") in gnd_nodes, "FAIL CH559L GND/C49"
    boot_name, boot_nodes = net_of(nets, "U6", "16")
    assert ("R41", "2") in boot_nodes and ("SW3", "1") in boot_nodes and ("SW3", "2") in boot_nodes
    assert ("SW3", "3") in gnd_nodes and ("SW3", "4") in gnd_nodes
    assert ("U6", "16") not in v5_nodes, "FAIL P4.6 connected to 5V!"
    print(f"OK   CH559L VIN5=+5V_SYS, VDD33->C49(100nF), P4.6 boot pull-up to CH559_V33 via R41 + SW3")

    for idx, fbref, cbulk, cbulk2, cbyp, dref, jref, dp_pin, dm_pin in [
        ("0", "FB3", "C52", "C56", "C54", "D5", "J3", "31", "32"),
        ("1", "FB4", "C53", "C57", "C55", "D6", "J4", "29", "30"),
    ]:
        vb_n, vb_nodes = net_of(nets, fbref, "2")
        assert {(fbref, "2"), (cbulk, "1"), (cbulk2, "1"), (cbyp, "1"), (dref, "5"), (jref, "1")}.issubset(vb_nodes), f"FAIL VBUS_USB{idx}: {vb_nodes}"
        dp_n, dp_nodes = net_of(nets, "U6", dp_pin)
        dm_n, dm_nodes = net_of(nets, "U6", dm_pin)
        if idx == "0":
            assert dp_nodes == {("U6", dp_pin), (dref, "1"), (dref, "6"), (jref, "3"), ("J6", "1")}, f"FAIL USB0_DP: {dp_nodes}"
            assert dm_nodes == {("U6", dm_pin), (dref, "3"), (dref, "4"), (jref, "2"), ("J6", "2")}, f"FAIL USB0_DM: {dm_nodes}"
            assert ("J6", "3") in gnd_nodes, "FAIL J6:3 not on GND"
            j6_pins = {p for nodes in nets.values() for (r, p) in nodes if r == "J6"}
            assert j6_pins == {"1", "2", "3"}, f"FAIL unexpected J6 pins: {j6_pins}"
            assert ("J6", "1") not in v5_nodes and ("J6", "2") not in v5_nodes and ("J6", "3") not in v5_nodes
        else:
            assert dp_nodes == {("U6", dp_pin), (dref, "1"), (dref, "6"), (jref, "3")}, f"FAIL USB{idx}_DP: {dp_nodes}"
            assert dm_nodes == {("U6", dm_pin), (dref, "3"), (dref, "4"), (jref, "2")}, f"FAIL USB{idx}_DM: {dm_nodes}"
        assert (dref, "2") in gnd_nodes and (jref, "4") in gnd_nodes
        print(f"OK   USB{idx} ({jref}): {fbref} 500mA Ferrite ({cbulk}+{cbulk2}=2x10uF, {cbyp}=100nF) + {dref} USBLC6-2SC6 [DNP] -> U6:{dp_pin}/{dm_pin}")
    print("OK   J_CH559_PROG (J6, 3-pin DNP): 1=USB0_DP, 2=USB0_DM, 3=GND (NO VBUS)")

    # 8. Verify V2 Consolidated BOM (27 active lines incl. U4 / 26 Economic excl. U4): DNP={D3..D6,J6}, zero removed active LCSC IDs
    import re
    ref_map: dict[str, tuple[str, str, str]] = {}
    with BOM_PATH.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    expanded_dnp_refs: list[str] = []
    forbidden_active = {
        "C7428703", "C78284", "C69688", "C312983", "C20802", "C55136", "C22790",
        "C17888", "C2480", "C45783", "C25803", "C23162", "C57112",
    }
    for r in rows:
        dnp_flag = r.get("DNP", "").strip()
        des = r["Designator"].strip()
        lcsc = r["LCSC"].strip()
        if not dnp_flag:
            assert lcsc not in forbidden_active, f"FAIL removed part still active in BOM: {r}"
        for tok in des.split(","):
            tok = tok.strip()
            m = re.match(r"^([A-Za-z_]+)(\d+)-([A-Za-z_]+)(\d+)$", tok)
            if m and m.group(1) == m.group(3):
                for idx_num in range(int(m.group(2)), int(m.group(4)) + 1):
                    rname = f"{m.group(1)}{idx_num}"
                    ref_map[rname] = (r["Value"].strip(), lcsc, dnp_flag)
                    if dnp_flag:
                        expanded_dnp_refs.append(rname)
            elif tok:
                ref_map[tok] = (r["Value"].strip(), lcsc, dnp_flag)
                if dnp_flag:
                    expanded_dnp_refs.append(tok)

    assert set(expanded_dnp_refs) == {"D3", "D4", "D5", "D6", "J6"}, f"FAIL unexpected DNP set: {sorted(expanded_dnp_refs)}"
    assert ref_map["D2"] == ("SS34", "C8678", ""), f"FAIL D2 BOM entry: {ref_map.get('D2')}"
    assert ref_map["U3"] == ("CH340K", "C18208922", ""), f"FAIL U3 BOM entry: {ref_map.get('U3')}"
    for fb_name in ("FB1", "FB2", "FB3", "FB4"):
        assert ref_map[fb_name] == ("600R@100MHz", "C1017", ""), f"FAIL {fb_name} BOM entry: {ref_map.get(fb_name)}"
    for cname in ("C52", "C53", "C56", "C57"):
        assert ref_map[cname] == ("10uF", "C15850", ""), f"FAIL {cname} BOM entry: {ref_map.get(cname)}"
    assert ref_map["R38"] == ("10k", "C25804", ""), f"FAIL R38 BOM entry: {ref_map.get('R38')}"
    assert ref_map["R35"] == ("5.1k", "C23186", ""), f"FAIL R35 BOM entry: {ref_map.get('R35')}"
    assert ref_map["R36"] == ("5.1k", "C23186", ""), f"FAIL R36 BOM entry: {ref_map.get('R36')}"
    assert ref_map["R31"] == ("100R", "C22775", ""), f"FAIL R31 BOM entry: {ref_map.get('R31')}"
    assert ref_map["C28"] == ("100nF", "C14663", ""), f"FAIL C28 BOM entry: {ref_map.get('C28')}"
    for rname in ("R42", "R43", "R44", "R45"):
        assert ref_map[rname] == ("1k", "C21190", ""), f"FAIL {rname} BOM entry: {ref_map.get(rname)}"
    print(
        f"OK   V2 Consolidated BOM verified: {len(rows)} rows, DNP={sorted(expanded_dnp_refs)}, "
        "D2=SS34(C8678), U3=C18208922, FB1..FB4=C1017, C52/53/56/57=10uF(C15850), "
        "R35/36=5.1k(C23186), R38=10k(C25804), R31=100R(C22775), C28=100nF(C14663), R42..R45=1k(C21190)"
    )

    print("\nALL NETLIST & BOM ASSERTIONS PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())

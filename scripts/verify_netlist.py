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
        ("U4", "10", "R31", "1", "GPIO25 -> AUDIO_OUT (1k)"),
        ("U4", "9", "Q3", "2", "GPIO33 -> KB_CLK (BSS138 S)"),
        ("U4", "8", "Q4", "2", "GPIO32 -> KB_DATA (BSS138 S)"),
        ("U4", "11", "Q5", "2", "GPIO26 -> MS_CLK (BSS138 S)"),
        ("U4", "12", "Q6", "2", "GPIO27 -> MS_DATA (BSS138 S)"),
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

    # 7. Verify PS/2 Mini-DIN J3 & J4 are marked DNP in BOM
    with BOM_PATH.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    dnp_refs = {r["Designator"]: r["DNP"] for r in rows}
    assert dnp_refs.get("J3") == "DNP" and dnp_refs.get("J4") == "DNP", f"FAIL DNP check: {dnp_refs}"
    print("OK   PS/2 connectors J3 and J4 are marked DNP in BOM CSV")

    print("\nALL NETLIST & BOM ASSERTIONS PASSED!")
    return 0


if __name__ == "__main__":
    sys.exit(main())

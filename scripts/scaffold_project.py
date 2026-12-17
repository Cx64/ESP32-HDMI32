import json
import uuid
from pathlib import Path

NS = uuid.UUID("7f4c9a12-4c28-4d6f-9c12-3248444d4932")


def det_uuid(name: str) -> str:
    return str(uuid.uuid5(NS, name))


ROOT_UUID = det_uuid("sheet:root")
SHEETS = [
    ("Power_USB", "Power_USB.kicad_sch", det_uuid("sheet:Power_USB"), "2", (38.1, 38.1)),
    ("ESP32_SD_PS2", "ESP32_SD_PS2.kicad_sch", det_uuid("sheet:ESP32_SD_PS2"), "3", (101.6, 38.1)),
    ("Video_Audio_HDMI", "Video_Audio_HDMI.kicad_sch", det_uuid("sheet:Video_Audio_HDMI"), "4", (165.1, 38.1)),
]


def build_kicad_pro(template_path: Path, out_path: Path) -> None:
    data = json.loads(template_path.read_text(encoding="utf-8"))

    data["meta"]["filename"] = "ESP32-HDMI32.kicad_pro"
    rules = data["board"]["design_settings"]["rules"]
    rules["min_track_width"] = 0.15
    rules["min_clearance"] = 0.15
    rules["min_via_diameter"] = 0.5
    rules["min_through_hole_diameter"] = 0.3
    rules["min_via_annular_width"] = 0.1
    rules["min_copper_edge_clearance"] = 0.3

    data["board"]["design_settings"]["track_widths"] = [0.0, 0.15, 0.16, 0.2, 0.3, 0.5, 0.8]
    data["board"]["design_settings"]["via_dimensions"] = [
        {"diameter": 0.0, "drill": 0.0},
        {"diameter": 0.5, "drill": 0.3},
        {"diameter": 0.6, "drill": 0.3},
    ]
    data["board"]["design_settings"]["diff_pair_dimensions"] = [
        {"gap": 0.0, "via_gap": 0.0, "width": 0.0},
        {"gap": 0.15, "via_gap": 0.25, "width": 0.16},
    ]

    default_cls = dict(data["net_settings"]["classes"][0])
    default_cls.update({
        "name": "Default",
        "clearance": 0.15,
        "track_width": 0.2,
        "via_diameter": 0.5,
        "via_drill": 0.3,
        "diff_pair_width": 0.16,
        "diff_pair_gap": 0.15,
        "diff_pair_via_gap": 0.25,
        "priority": 2147483647,
    })

    power_cls = dict(default_cls)
    power_cls.update({
        "name": "POWER",
        "clearance": 0.15,
        "track_width": 0.22,
        "via_diameter": 0.5,
        "via_drill": 0.3,
        "priority": 1,
    })

    hdmi_cls = dict(default_cls)
    hdmi_cls.update({
        "name": "HDMI_DIFF",
        "clearance": 0.15,
        "track_width": 0.16,
        "diff_pair_width": 0.16,
        "diff_pair_gap": 0.15,
        "diff_pair_via_gap": 0.25,
        "via_diameter": 0.5,
        "via_drill": 0.3,
        "priority": 0,
    })

    data["net_settings"]["classes"] = [default_cls, power_cls, hdmi_cls]
    data["net_settings"]["netclass_patterns"] = [
        {"netclass": "HDMI_DIFF", "pattern": "TMDS_*"},
        {"netclass": "POWER", "pattern": "+*"},
        {"netclass": "POWER", "pattern": "GND"},
        {"netclass": "POWER", "pattern": "VBUS*"},
    ]

    data["sheets"] = [
        [ROOT_UUID, "Root"],
    ]

    out_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def title_block(title: str) -> str:
    return (
        f'\t(title_block\n'
        f'\t\t(title "{title}")\n'
        f'\t\t(date "2026-12-17")\n'
        f'\t\t(rev "V1.0")\n'
        f'\t\t(company "ESP32-HDMI32")\n'
        f'\t)'
    )


def build_root_sch(out_path: Path) -> None:
    sheet_blocks = []
    sheet_instances = ['\t\t(path "/"\n\t\t\t(page "1")\n\t\t)']
    for name, fname, suuid, page, (x, y) in SHEETS:
        w, h = 50.8, 30.48
        sheet_blocks.append(
            f'\t(sheet\n'
            f'\t\t(at {x} {y})\n'
            f'\t\t(size {w} {h})\n'
            f'\t\t(fields_autoplaced yes)\n'
            f'\t\t(stroke\n'
            f'\t\t\t(width 0.1524)\n'
            f'\t\t\t(type solid)\n'
            f'\t\t)\n'
            f'\t\t(fill\n'
            f'\t\t\t(color 0 0 0 0.0000)\n'
            f'\t\t)\n'
            f'\t\t(uuid "{suuid}")\n'
            f'\t\t(property "Sheetname" "{name}"\n'
            f'\t\t\t(at {x} {y - 0.7112:.4f} 0)\n'
            f'\t\t\t(effects\n'
            f'\t\t\t\t(font\n'
            f'\t\t\t\t\t(size 1.27 1.27)\n'
            f'\t\t\t\t)\n'
            f'\t\t\t\t(justify left bottom)\n'
            f'\t\t\t)\n'
            f'\t\t)\n'
            f'\t\t(property "Sheetfile" "{fname}"\n'
            f'\t\t\t(at {x} {y + h + 0.5842:.4f} 0)\n'
            f'\t\t\t(effects\n'
            f'\t\t\t\t(font\n'
            f'\t\t\t\t\t(size 1.27 1.27)\n'
            f'\t\t\t\t)\n'
            f'\t\t\t\t(justify left top)\n'
            f'\t\t\t)\n'
            f'\t\t)\n'
            f'\t\t(instances\n'
            f'\t\t\t(project "ESP32-HDMI32"\n'
            f'\t\t\t\t(path "/{ROOT_UUID}"\n'
            f'\t\t\t\t\t(page "{page}")\n'
            f'\t\t\t\t)\n'
            f'\t\t\t)\n'
            f'\t\t)\n'
            f'\t)'
        )

    content = (
        f'(kicad_sch\n'
        f'\t(version 20250114)\n'
        f'\t(generator "eeschema")\n'
        f'\t(generator_version "10.0")\n'
        f'\t(uuid "{ROOT_UUID}")\n'
        f'\t(paper "A4")\n'
        f'{title_block("ESP32-HDMI32 (V1) - Top")}\n'
        f'\t(lib_symbols)\n'
        + "\n".join(sheet_blocks) + "\n"
        f'\t(sheet_instances\n'
        + "\n".join(sheet_instances) + "\n"
        f'\t)\n'
        f'\t(embedded_fonts no)\n'
        f')\n'
    )
    out_path.write_text(content, encoding="utf-8")


def build_sub_sch(out_path: Path, name: str, suuid: str) -> None:
    content = (
        f'(kicad_sch\n'
        f'\t(version 20250114)\n'
        f'\t(generator "eeschema")\n'
        f'\t(generator_version "10.0")\n'
        f'\t(uuid "{suuid}")\n'
        f'\t(paper "A4")\n'
        f'{title_block(f"ESP32-HDMI32 (V1) - {name}")}\n'
        f'\t(lib_symbols)\n'
        f'\t(sheet_instances\n'
        f'\t\t(path "/"\n'
        f'\t\t\t(page "1")\n'
        f'\t\t)\n'
        f'\t)\n'
        f'\t(embedded_fonts no)\n'
        f')\n'
    )
    out_path.write_text(content, encoding="utf-8")


def main() -> None:
    proj_dir = Path("/home/user/Projects/ESP32-HDMI32")
    template_pro = Path("/usr/share/kicad/template/Arduino_Uno/Arduino_Uno.kicad_pro")
    build_kicad_pro(template_pro, proj_dir / "ESP32-HDMI32.kicad_pro")
    build_root_sch(proj_dir / "ESP32-HDMI32.kicad_sch")
    for name, fname, suuid, _, _ in SHEETS:
        build_sub_sch(proj_dir / fname, name, suuid)
    print("Scaffolded KiCad 10 project files.")


if __name__ == "__main__":
    main()

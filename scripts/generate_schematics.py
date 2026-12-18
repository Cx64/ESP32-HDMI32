import math
import uuid
from pathlib import Path
from typing import Any

# Reuse the S-expression parser from inspect_symbols.py
from inspect_symbols import parse_sexp

PROJ_DIR = Path("/home/user/Projects/ESP32-HDMI32")
KICAD_SYM_DIR = Path("/usr/share/kicad/symbols")
V1_SYM_PATH = PROJ_DIR / "libs" / "v1_hdmi.kicad_sym"

NS = uuid.UUID("7f4c9a12-4c28-4d6f-9c12-3248444d4932")
ROOT_UUID = str(uuid.uuid5(NS, "sheet:root"))
SHEET_META = {
    "Power_USB": ("Power_USB.kicad_sch", str(uuid.uuid5(NS, "sheet:Power_USB")), "2"),
    "ESP32_SD_PS2": ("ESP32_SD_PS2.kicad_sch", str(uuid.uuid5(NS, "sheet:ESP32_SD_PS2")), "3"),
    "Video_Audio_HDMI": ("Video_Audio_HDMI.kicad_sch", str(uuid.uuid5(NS, "sheet:Video_Audio_HDMI")), "4"),
}


def det_uuid(key: str) -> str:
    return str(uuid.uuid5(NS, key))


def snap(v: float) -> float:
    return round(v, 4)


def fmt_num(v: float) -> str:
    v = round(v, 4)
    if abs(v - round(v)) < 1e-6:
        return str(int(round(v)))
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def sexp_to_str(node: Any, indent: int = 0) -> str:
    if isinstance(node, list):
        if not node:
            return "()"
        # Compact inline formatting for simple short lists like (xy 0 0) or (at 1 2 0) or (size 1.27 1.27)
        if all(not isinstance(x, list) for x in node) and len(node) <= 6:
            return "(" + " ".join(sexp_to_str(x, 0) for x in node) + ")"
        head = sexp_to_str(node[0], 0)
        pad = "\t" * (indent + 1)
        lines = [f"({head}"]
        i = 1
        # Keep short scalar args on same line as tag
        inline_parts = []
        while i < len(node) and not isinstance(node[i], list):
            inline_parts.append(sexp_to_str(node[i], 0))
            i += 1
        if inline_parts:
            lines[0] += " " + " ".join(inline_parts)
        while i < len(node):
            lines.append(f"{pad}{sexp_to_str(node[i], indent + 1)}")
            i += 1
        lines.append("\t" * indent + ")")
        return "\n".join(lines)
    s = str(node)
    # Atoms vs quoted strings
    if s in (
        "yes", "no", "none", "solid", "default", "line", "input", "output",
        "bidirectional", "tri_state", "passive", "free", "unspecified",
        "power_in", "power_out", "open_collector", "open_emitter", "no_connect",
        "left", "right", "top", "bottom", "global", "local",
    ):
        return s
    # Keep known keywords/numbers unquoted when safe, else quote
    if s and (s.replace(".", "", 1).replace("-", "", 1).isdigit()):
        return s
    # Caller distinguishes strings vs atoms by passing QuotedStr or checking tag
    return s


class Q(str):
    """Explicit quoted S-expression string."""


def render_sexp(node: Any, indent: int = 0) -> str:
    if isinstance(node, Q):
        esc = node.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{esc}"'
    if isinstance(node, list):
        if not node:
            return "()"
        if all(not isinstance(x, list) for x in node) and len(node) <= 6:
            return "(" + " ".join(render_sexp(x, 0) for x in node) + ")"
        head = render_sexp(node[0], 0)
        pad = "\t" * (indent + 1)
        first = f"({head}"
        i = 1
        inline = []
        while i < len(node) and not isinstance(node[i], list):
            inline.append(render_sexp(node[i], 0))
            i += 1
        if inline:
            first += " " + " ".join(inline)
        if i >= len(node):
            return first + ")"
        lines = [first]
        while i < len(node):
            lines.append(f"{pad}{render_sexp(node[i], indent + 1)}")
            i += 1
        lines.append("\t" * indent + ")")
        return "\n".join(lines)
    return str(node)


# Parse raw symbol files preserving strings vs atoms properly!
def parse_sexp_typed(text: str):
    tokens = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c in ("(", ")"):
            tokens.append(c)
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while j < n:
                ch = text[j]
                if ch == "\\" and j + 1 < n:
                    nxt = text[j + 1]
                    if nxt == "n":
                        buf.append("\n")
                    else:
                        buf.append(nxt)
                    j += 2
                elif ch == '"':
                    break
                else:
                    buf.append(ch)
                    j += 1
            tokens.append(Q("".join(buf)))
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in ("(", ")"):
                j += 1
            tokens.append(text[i:j])
            i = j

    idx = 0
    tlen = len(tokens)

    def read_expr():
        nonlocal idx
        tok = tokens[idx]
        if tok == "(":
            idx += 1
            lst = []
            while idx < tlen and tokens[idx] != ")":
                lst.append(read_expr())
            idx += 1
            return lst
        idx += 1
        return tok

    out = []
    while idx < tlen:
        out.append(read_expr())
    return out


class SymbolLibraryIndex:
    def __init__(self) -> None:
        self._libs: dict[str, dict[str, list]] = {}

    def _load_lib(self, lib_name: str) -> dict[str, list]:
        if lib_name in self._libs:
            return self._libs[lib_name]
        path = V1_SYM_PATH if lib_name == "v1_hdmi" else KICAD_SYM_DIR / f"{lib_name}.kicad_sym"
        tree = parse_sexp_typed(path.read_text(encoding="utf-8"))[0]
        syms: dict[str, list] = {}
        for item in tree:
            if isinstance(item, list) and item and item[0] == "symbol":
                syms[str(item[1])] = item
        self._libs[lib_name] = syms
        return syms

    def get_resolved_symbol(self, lib_id: str) -> tuple[list, dict[str, tuple[float, float, float]]]:
        lib_name, sym_name = lib_id.split(":", 1)
        syms = self._load_lib(lib_name)
        sym = syms[sym_name]

        # Check (extends "...")
        extends_name = None
        for sub in sym[2:]:
            if isinstance(sub, list) and sub and sub[0] == "extends":
                extends_name = str(sub[1])
                break

        if extends_name:
            base = syms[extends_name]
            merged = self._merge_extended(base, sym, extends_name, sym_name, lib_id)
        else:
            merged = self._clone_and_rename(sym, sym_name, lib_id)

        pins = self._extract_pins(merged)
        return merged, pins

    def _clone(self, node: Any) -> Any:
        if isinstance(node, list):
            return [self._clone(x) for x in node]
        return node

    def _clone_and_rename(self, sym: list, sym_name: str, lib_id: str) -> list:
        out = self._clone(sym)
        out[1] = Q(lib_id)
        return out

    def _merge_extended(self, base: list, child: list, base_name: str, child_name: str, lib_id: str) -> list:
        # Collect child properties
        child_props = {}
        for sub in child[2:]:
            if isinstance(sub, list) and sub and sub[0] == "property":
                child_props[str(sub[1])] = self._clone(sub)

        out: list = ["symbol", Q(lib_id)]
        for sub in base[2:]:
            if isinstance(sub, list) and sub:
                tag = sub[0]
                if tag == "extends":
                    continue
                if tag == "property":
                    pname = str(sub[1])
                    if pname in child_props:
                        out.append(child_props.pop(pname))
                    else:
                        out.append(self._clone(sub))
                elif tag == "symbol":
                    sub_cloned = self._clone(sub)
                    old_sub_name = str(sub_cloned[1])
                    if old_sub_name.startswith(base_name + "_"):
                        suffix = old_sub_name[len(base_name):]
                        sub_cloned[1] = Q(child_name + suffix)
                    out.append(sub_cloned)
                else:
                    out.append(self._clone(sub))
        for p in child_props.values():
            out.append(p)
        return out

    def _extract_pins(self, sym: list) -> dict[str, tuple[float, float, float]]:
        pins: dict[str, tuple[float, float, float]] = {}

        def walk(node: list) -> None:
            for item in node:
                if not isinstance(item, list) or not item:
                    continue
                if item[0] == "pin":
                    at = None
                    num = ""
                    for sub in item[2:]:
                        if isinstance(sub, list) and sub:
                            if sub[0] == "at":
                                at = (float(sub[1]), float(sub[2]), float(sub[3]) if len(sub) > 3 else 0.0)
                            elif sub[0] == "number":
                                num = str(sub[1])
                    if at and num:
                        pins[num] = at
                elif item[0] == "symbol":
                    walk(item[2:])

        walk(sym[2:])
        return pins


def pin_world(cx: float, cy: float, rot: int, px: float, py: float) -> tuple[float, float]:
    # KiCad symbol Y is UP; schematic sheet Y is DOWN.
    # Rotation is counter-clockwise in schematic coordinates.
    r = rot % 360
    if r == 0:
        return snap(cx + px), snap(cy - py)
    elif r == 90:
        return snap(cx - py), snap(cy - px)
    elif r == 180:
        return snap(cx - px), snap(cy + py)
    elif r == 270:
        return snap(cx + py), snap(cy + px)
    raise ValueError(f"Unsupported rotation {rot}")


class SchBuilder:
    def __init__(self, sheet_name: str, title: str, lib_idx: SymbolLibraryIndex, is_root: bool = False) -> None:
        self.sheet_name = sheet_name
        self.title = title
        self.lib_idx = lib_idx
        self.is_root = is_root
        self.sheet_uuid = ROOT_UUID if is_root else SHEET_META[sheet_name][1]
        self.instance_path = f"/{ROOT_UUID}" if is_root else f"/{ROOT_UUID}/{self.sheet_uuid}"
        self.used_lib_ids: dict[str, tuple[list, dict[str, tuple[float, float, float]]]] = {}
        self.elements: list[list] = []
        self._pwr_idx = 0
        self._uid_counts: dict[str, int] = {}

    def uid(self, tag: str) -> str:
        c = self._uid_counts.get(tag, 0) + 1
        self._uid_counts[tag] = c
        return det_uuid(f"{self.sheet_name}:{tag}:{c}")

    def ensure_lib(self, lib_id: str) -> dict[str, tuple[float, float, float]]:
        if lib_id not in self.used_lib_ids:
            self.used_lib_ids[lib_id] = self.lib_idx.get_resolved_symbol(lib_id)
        return self.used_lib_ids[lib_id][1]

    def add_text(self, text: str, x: float, y: float, size: float = 2.54) -> None:
        self.elements.append([
            "text", Q(text),
            ["exclude_from_sim", "no"],
            ["at", fmt_num(x), fmt_num(y), "0"],
            ["effects", ["font", ["size", fmt_num(size), fmt_num(size)], ["bold", "yes"]], ["justify", "left"]],
            ["uuid", Q(self.uid(f"txt:{text}"))],
        ])

    def add_wire(self, x1: float, y1: float, x2: float, y2: float) -> None:
        x1, y1, x2, y2 = snap(x1), snap(y1), snap(x2), snap(y2)
        if x1 == x2 and y1 == y2:
            return
        self.elements.append([
            "wire",
            ["pts", ["xy", fmt_num(x1), fmt_num(y1)], ["xy", fmt_num(x2), fmt_num(y2)]],
            ["stroke", ["width", "0"], ["type", "solid"]],
            ["uuid", Q(self.uid("wire"))],
        ])

    def add_wire_l(self, x1: float, y1: float, x2: float, y2: float, horiz_first: bool = True) -> None:
        x1, y1, x2, y2 = snap(x1), snap(y1), snap(x2), snap(y2)
        if x1 == x2 or y1 == y2:
            self.add_wire(x1, y1, x2, y2)
        elif horiz_first:
            self.add_wire(x1, y1, x2, y1)
            self.add_wire(x2, y1, x2, y2)
        else:
            self.add_wire(x1, y1, x1, y2)
            self.add_wire(x1, y2, x2, y2)

    def add_junction(self, x: float, y: float) -> None:
        self.elements.append([
            "junction",
            ["at", fmt_num(x), fmt_num(y)],
            ["diameter", "0"],
            ["color", "0", "0", "0", "0"],
            ["uuid", Q(self.uid("junc"))],
        ])

    def add_nc(self, x: float, y: float) -> None:
        self.elements.append([
            "no_connect",
            ["at", fmt_num(x), fmt_num(y)],
            ["uuid", Q(self.uid("nc"))],
        ])

    def add_label(self, name: str, x: float, y: float, angle: int = 0) -> None:
        just = "right" if angle == 180 else "left"
        self.elements.append([
            "label", Q(name),
            ["at", fmt_num(x), fmt_num(y), str(angle)],
            ["fields_autoplaced", "yes"],
            ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", just, "bottom"]],
            ["uuid", Q(self.uid(f"lbl:{name}"))],
        ])

    def add_hlabel(self, name: str, shape: str, x: float, y: float, angle: int = 0) -> None:
        just = "right" if angle == 180 else "left"
        self.elements.append([
            "hierarchical_label", Q(name),
            ["shape", shape],
            ["at", fmt_num(x), fmt_num(y), str(angle)],
            ["fields_autoplaced", "yes"],
            ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", just]],
            ["uuid", Q(self.uid(f"hlbl:{name}"))],
        ])

    def add_component(
        self,
        lib_id: str,
        ref: str,
        value: str,
        x: float,
        y: float,
        rot: int = 0,
        footprint: str | None = None,
        lcsc: str = "",
        datasheet: str = "~",
        dnp: bool = False,
        mirror: str | None = None,
        ref_offset: tuple[float, float] = (0.0, -3.81),
        val_offset: tuple[float, float] = (0.0, 3.81),
    ) -> dict[str, tuple[float, float]]:
        x, y = snap(x), snap(y)
        pins_local = self.ensure_lib(lib_id)
        sym_def = self.used_lib_ids[lib_id][0]

        # Inherit default footprint & datasheet from lib symbol if omitted
        lib_fp = ""
        lib_ds = "~"
        for sub in sym_def[2:]:
            if isinstance(sub, list) and sub and sub[0] == "property":
                if str(sub[1]) == "Footprint":
                    lib_fp = str(sub[2])
                elif str(sub[1]) == "Datasheet":
                    lib_ds = str(sub[2])

        fp = footprint if footprint is not None else lib_fp
        ds = datasheet if datasheet != "~" else (lib_ds or "~")

        at_list = ["at", fmt_num(x), fmt_num(y), str(rot)]
        node: list = [
            "symbol",
            ["lib_id", Q(lib_id)],
            at_list,
        ]
        if mirror:
            node.append(["mirror", mirror])
        node.extend([
            ["unit", "1"],
            ["exclude_from_sim", "no"],
            ["in_bom", "yes"],
            ["on_board", "yes"],
            ["dnp", "yes" if dnp else "no"],
            ["fields_autoplaced", "yes"],
            ["uuid", Q(self.uid(f"sym:{ref}"))],
            [
                "property", Q("Reference"), Q(ref),
                ["at", fmt_num(x + ref_offset[0]), fmt_num(y + ref_offset[1]), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]]],
            ],
            [
                "property", Q("Value"), Q(value),
                ["at", fmt_num(x + val_offset[0]), fmt_num(y + val_offset[1]), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]]],
            ],
            [
                "property", Q("Footprint"), Q(fp),
                ["at", fmt_num(x), fmt_num(y), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]],
            ],
            [
                "property", Q("Datasheet"), Q(ds),
                ["at", fmt_num(x), fmt_num(y), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]],
            ],
            [
                "property", Q("LCSC"), Q(lcsc),
                ["at", fmt_num(x), fmt_num(y), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]],
            ],
        ])

        world_pins: dict[str, tuple[float, float]] = {}
        for pnum, (px, py, _pangle) in sorted(pins_local.items()):
            px_eff = -px if mirror == "y" else px
            py_eff = -py if mirror == "x" else py
            wx, wy = pin_world(x, y, rot, px_eff, py_eff)
            world_pins[pnum] = (wx, wy)
            node.append(["pin", Q(pnum), ["uuid", Q(self.uid(f"pin:{ref}:{pnum}"))]])

        node.append([
            "instances",
            [
                "project", Q("ESP32-HDMI32"),
                [
                    "path", Q(self.instance_path),
                    ["reference", Q(ref)],
                    ["unit", "1"],
                ],
            ],
        ])
        self.elements.append(node)
        return world_pins

    def add_power(self, lib_id: str, rail_name: str, x: float, y: float, rot: int = 0) -> tuple[float, float]:
        x, y = snap(x), snap(y)
        self._pwr_idx += 1
        prefix = {"Power_USB": "#PWR01", "ESP32_SD_PS2": "#PWR02", "Video_Audio_HDMI": "#PWR03"}.get(self.sheet_name, "#PWR00")
        ref = f"{prefix}{self._pwr_idx:02d}"
        if rail_name == "PWR_FLAG":
            ref = f"#FLG{prefix[-2:]}{self._pwr_idx:02d}"
        self.ensure_lib(lib_id)

        val_dy = -3.556 if rot == 0 else (3.556 if rot == 180 else 0.0)
        val_dx = 3.556 if rot == 90 else (-3.556 if rot == 270 else 0.0)
        node = [
            "symbol",
            ["lib_id", Q(lib_id)],
            ["at", fmt_num(x), fmt_num(y), str(rot)],
            ["unit", "1"],
            ["exclude_from_sim", "no"],
            ["in_bom", "yes"],
            ["on_board", "yes"],
            ["dnp", "no"],
            ["fields_autoplaced", "yes"],
            ["uuid", Q(self.uid(f"pwr:{ref}"))],
            [
                "property", Q("Reference"), Q(ref),
                ["at", fmt_num(x), fmt_num(y + 3.81), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]],
            ],
            [
                "property", Q("Value"), Q(rail_name),
                ["at", fmt_num(x + val_dx), fmt_num(y + val_dy), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]]],
            ],
            [
                "property", Q("Footprint"), Q(""),
                ["at", fmt_num(x), fmt_num(y), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]],
            ],
            [
                "property", Q("Datasheet"), Q(""),
                ["at", fmt_num(x), fmt_num(y), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["hide", "yes"]],
            ],
            ["pin", Q("1"), ["uuid", Q(self.uid(f"ppin:{ref}"))]],
            [
                "instances",
                [
                    "project", Q("ESP32-HDMI32"),
                    [
                        "path", Q(self.instance_path),
                        ["reference", Q(ref)],
                        ["unit", "1"],
                    ],
                ],
            ],
        ]
        self.elements.append(node)
        return (x, y)

    def add_sheet_block(
        self,
        name: str,
        fname: str,
        suuid: str,
        page: str,
        x: float,
        y: float,
        w: float,
        h: float,
        pins: list[tuple[str, str, str, float]],  # (pin_name, shape, side 'L'|'R', y_offset)
    ) -> dict[str, tuple[float, float]]:
        node: list = [
            "sheet",
            ["at", fmt_num(x), fmt_num(y)],
            ["size", fmt_num(w), fmt_num(h)],
            ["fields_autoplaced", "yes"],
            ["stroke", ["width", "0.1524"], ["type", "solid"]],
            ["fill", ["color", "0", "0", "0", "0.0000"]],
            ["uuid", Q(suuid)],
            [
                "property", Q("Sheetname"), Q(name),
                ["at", fmt_num(x), fmt_num(y - 0.7112), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "bottom"]],
            ],
            [
                "property", Q("Sheetfile"), Q(fname),
                ["at", fmt_num(x), fmt_num(y + h + 0.5842), "0"],
                ["effects", ["font", ["size", "1.27", "1.27"]], ["justify", "left", "top"]],
            ],
        ]
        coords: dict[str, tuple[float, float]] = {}
        for pname, shape, side, dy in pins:
            px = x if side == "L" else snap(x + w)
            py = snap(y + dy)
            ang = 180 if side == "L" else 0
            node.append([
                "pin", Q(pname), shape,
                ["at", fmt_num(px), fmt_num(py), str(ang)],
                ["effects", ["font", ["size", "1.27", "1.27"]]],
                ["uuid", Q(self.uid(f"spin:{name}:{pname}"))],
            ])
            coords[pname] = (px, py)

        node.append([
            "instances",
            [
                "project", Q("ESP32-HDMI32"),
                [
                    "path", Q(f"/{ROOT_UUID}"),
                    ["page", Q(page)],
                ],
            ],
        ])
        self.elements.append(node)
        return coords

    def render(self) -> str:
        lib_syms_node: list = ["lib_symbols"]
        for _lib_id, (sym_node, _pins) in sorted(self.used_lib_ids.items()):
            lib_syms_node.append(sym_node)

        root = [
            "kicad_sch",
            ["version", "20250114"],
            ["generator", Q("eeschema")],
            ["generator_version", Q("10.0")],
            ["uuid", Q(self.sheet_uuid)],
            ["paper", Q("A3")],
            [
                "title_block",
                ["title", Q(self.title)],
                ["date", Q("2026-12-18")],
                ["rev", Q("V2.0")],
                ["company", Q("ESP32-HDMI32")],
            ],
            lib_syms_node,
            *self.elements,
            [
                "sheet_instances",
                ["path", Q("/"), ["page", Q("1")]],
            ],
            ["embedded_fonts", "no"],
        ]
        return render_sexp(root, 0) + "\n"


# Helper shortcuts on SchBuilder
def gnd_at(b: SchBuilder, x: float, y: float) -> None:
    b.add_power("power:GND", "GND", x, y, rot=0)


def pwr_at(b: SchBuilder, rail: str, x: float, y: float, rot: int = 0) -> None:
    lib_id = f"power:{rail}" if rail in ("VBUS", "+1V8", "GND", "PWR_FLAG") else f"v1_hdmi:{rail}"
    b.add_power(lib_id, rail, x, y, rot=rot)


def stub_label(b: SchBuilder, pin_xy: tuple[float, float], name: str, dx: float = -5.08, angle: int = 0) -> None:
    px, py = pin_xy
    lx = snap(px + dx)
    b.add_wire(px, py, lx, py)
    b.add_label(name, lx, py, angle=angle)


def stub_hlabel(b: SchBuilder, pin_xy: tuple[float, float], name: str, shape: str, dx: float = 5.08, angle: int = 180) -> None:
    px, py = pin_xy
    lx = snap(px + dx)
    b.add_wire(px, py, lx, py)
    b.add_hlabel(name, shape, lx, py, angle=angle)


def stub_pwr(b: SchBuilder, pin_xy: tuple[float, float], rail: str, dx: float = 0.0, dy: float = -2.54, rot: int = 0) -> None:
    px, py = pin_xy
    tx, ty = snap(px + dx), snap(py + dy)
    b.add_wire_l(px, py, tx, ty, horiz_first=True)
    pwr_at(b, rail, tx, ty, rot=rot)


def place_shunt_to_gnd(
    b: SchBuilder,
    lib_id: str,
    ref: str,
    val: str,
    fp: str,
    lcsc: str,
    net_xy: tuple[float, float],
    comp_x: float,
    comp_y: float,
    gnd_dy: float = 2.54,
) -> None:
    """Place vertical 2-pin passive (pin 1 top, pin 2 bottom) wired from net_xy to GND."""
    pins = b.add_component(lib_id, ref, val, comp_x, comp_y, rot=0, footprint=fp, lcsc=lcsc, ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
    b.add_wire_l(net_xy[0], net_xy[1], pins["1"][0], pins["1"][1], horiz_first=True)
    gx, gy = pins["2"][0], snap(pins["2"][1] + gnd_dy)
    b.add_wire(pins["2"][0], pins["2"][1], gx, gy)
    gnd_at(b, gx, gy)


# ==============================================================================
# SHEET 1: Power_USB
# ==============================================================================
def build_power_usb(lib_idx: SymbolLibraryIndex) -> SchBuilder:
    b = SchBuilder("Power_USB", "ESP32-HDMI32 (V2) - Power, USB-C, CH340K & Auto-Reset", lib_idx)

    # --- Section 1: USB-C Connector & Input Protection ---
    b.add_text("1. USB-C Input & Protection", 25.4, 22.86)
    j1 = b.add_component("v1_hdmi:TYPE-C-31-M-12", "J1", "TYPE-C-31-M-12", 50.8, 53.34, lcsc="C165948", ref_offset=(0, -17.78), val_offset=(0, 17.78))

    # VBUS pins A4B9, B4A9 joined to VBUS bus
    vbus_bus_x = 35.56
    b.add_wire(j1["A4B9"][0], j1["A4B9"][1], vbus_bus_x, j1["A4B9"][1])
    b.add_wire(j1["B4A9"][0], j1["B4A9"][1], vbus_bus_x, j1["B4A9"][1])
    b.add_wire(vbus_bus_x, j1["A4B9"][1], vbus_bus_x, j1["B4A9"][1])
    pwr_at(b, "VBUS", vbus_bus_x, j1["A4B9"][1])
    # PWR_FLAG on VBUS and GND
    b.add_wire(vbus_bus_x, j1["A4B9"][1], vbus_bus_x - 5.08, j1["A4B9"][1])
    b.add_junction(vbus_bus_x, j1["A4B9"][1])
    pwr_at(b, "PWR_FLAG", vbus_bus_x - 5.08, j1["A4B9"][1])

    # GND pins A1B12, B1A12 & EH 1..4
    gnd_l_x = 38.1
    b.add_wire(j1["A1B12"][0], j1["A1B12"][1], gnd_l_x, j1["A1B12"][1])
    b.add_wire(j1["B1A12"][0], j1["B1A12"][1], gnd_l_x, j1["B1A12"][1])
    b.add_wire(gnd_l_x, j1["B1A12"][1], gnd_l_x, snap(j1["B1A12"][1] + 2.54))
    gnd_at(b, gnd_l_x, snap(j1["B1A12"][1] + 2.54))
    pwr_at(b, "GND", gnd_l_x, j1["A1B12"][1], rot=180)
    # PWR_FLAG on GND
    b.add_wire(gnd_l_x, snap(j1["B1A12"][1] + 2.54), snap(gnd_l_x - 5.08), snap(j1["B1A12"][1] + 2.54))
    b.add_junction(gnd_l_x, snap(j1["B1A12"][1] + 2.54))
    pwr_at(b, "PWR_FLAG", snap(gnd_l_x - 5.08), snap(j1["B1A12"][1] + 2.54))

    eh_x = 66.04
    for p in ("1", "2", "3", "4"):
        b.add_wire(j1[p][0], j1[p][1], eh_x, j1[p][1])
    b.add_wire(eh_x, j1["4"][1], eh_x, snap(j1["1"][1] + 2.54))
    for p in ("1", "2", "3"):
        b.add_junction(eh_x, j1[p][1])
    gnd_at(b, eh_x, snap(j1["1"][1] + 2.54))

    # CC1 / CC2 separate 5.1k pull-downs
    place_shunt_to_gnd(b, "Device:R", "R1", "5.1k", "Resistor_SMD:R_0603_1608Metric", "C23186", j1["A5"], 27.94, 48.26)
    place_shunt_to_gnd(b, "Device:R", "R2", "5.1k", "Resistor_SMD:R_0603_1608Metric", "C23186", j1["B5"], 27.94, 63.5)

    # DP1/DP2 -> USB_DP, DN1/DN2 -> USB_DN
    dp_x = 33.02
    b.add_wire(j1["A6"][0], j1["A6"][1], dp_x, j1["A6"][1])
    b.add_wire(j1["B6"][0], j1["B6"][1], dp_x, j1["B6"][1])
    b.add_wire(dp_x, j1["A6"][1], dp_x, j1["B6"][1])
    b.add_wire(dp_x, j1["A6"][1], 25.4, j1["A6"][1])
    b.add_junction(dp_x, j1["A6"][1])
    b.add_label("USB_DP", 25.4, j1["A6"][1], angle=0)

    dn_x = 30.48
    b.add_wire(j1["A7"][0], j1["A7"][1], dn_x, j1["A7"][1])
    b.add_wire(j1["B7"][0], j1["B7"][1], dn_x, j1["B7"][1])
    b.add_wire(dn_x, j1["A7"][1], dn_x, j1["B7"][1])
    b.add_wire(dn_x, j1["B7"][1], 25.4, j1["B7"][1])
    b.add_junction(dn_x, j1["B7"][1])
    b.add_label("USB_DN", 25.4, j1["B7"][1], angle=0)

    b.add_nc(*j1["A8"])
    b.add_nc(*j1["B8"])

    # VBUS -> F1 (1.5A) -> D1 (SS34, K=1, A=2; rot=180 puts A left, K right!) -> +5V_SYS
    pwr_at(b, "VBUS", 88.9, 40.64)
    f1 = b.add_component("Device:Polyfuse", "F1", "1.5A", 96.52, 40.64, rot=90, footprint="Fuse:Fuse_1206_3216Metric", lcsc="C20802", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    # Note: rot=90 on R/Polyfuse: pin1 (0,3.81)->(cx-3.81, cy), pin2 (0,-3.81)->(cx+3.81, cy)
    b.add_wire(88.9, 40.64, f1["1"][0], f1["1"][1])
    d1 = b.add_component("Diode:SS34", "D1", "SS34", 111.76, 40.64, rot=180, footprint="Diode_SMD:D_SMA", lcsc="C8678", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    # With rot=180: Pin 2 (A) is left at 115.57? Wait: A is (3.81,0)->rot180->(-3.81,0)->107.95, K is (-3.81,0)->rot180->(+3.81,0)->115.57!
    b.add_wire(f1["2"][0], f1["2"][1], d1["2"][0], d1["2"][1])
    sys5v_x = 127.0
    b.add_wire(d1["1"][0], d1["1"][1], sys5v_x, 40.64)
    pwr_at(b, "+5V_SYS", sys5v_x, 40.64)
    b.add_wire(sys5v_x, 40.64, 137.16, 40.64)
    b.add_junction(sys5v_x, 40.64)
    pwr_at(b, "PWR_FLAG", 137.16, 40.64)
    place_shunt_to_gnd(b, "Device:C", "C1", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (121.92, 40.64), 121.92, 48.26)
    b.add_junction(121.92, 40.64)
    place_shunt_to_gnd(b, "Device:C", "C2", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (129.54, 40.64), 129.54, 48.26)
    b.add_junction(129.54, 40.64)

    # --- Section 2: Voltage Regulators & Rail Filters ---
    b.add_text("2. Power Rails (+3V3_DIG, +3V3_ANA, +1V8, +1V8_ANA, +5V_HDMI, +5V_PS2)", 25.4, 86.36)

    # U1: AMS1117-3.3 (+5V_SYS -> +3V3_DIG)
    u1 = b.add_component("Regulator_Linear:AMS1117-3.3", "U1", "AMS1117-3.3", 53.34, 106.68, footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", lcsc="C6186", ref_offset=(0, -6.35), val_offset=(0, -3.81))
    b.add_wire(35.56, 106.68, u1["3"][0], u1["3"][1])
    pwr_at(b, "+5V_SYS", 35.56, 106.68)
    gnd_at(b, u1["1"][0], snap(u1["1"][1] + 2.54))
    b.add_wire(u1["1"][0], u1["1"][1], u1["1"][0], snap(u1["1"][1] + 2.54))
    b.add_wire(u1["2"][0], u1["2"][1], 78.74, 106.68)
    pwr_at(b, "+3V3_DIG", 78.74, 106.68)
    place_shunt_to_gnd(b, "Device:C", "C3", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (38.1, 106.68), 38.1, 114.3)
    b.add_junction(38.1, 106.68)
    place_shunt_to_gnd(b, "Device:C", "C4", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (43.18, 106.68), 43.18, 114.3)
    b.add_junction(43.18, 106.68)
    place_shunt_to_gnd(b, "Device:C", "C5", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (63.5, 106.68), 63.5, 114.3)
    b.add_junction(63.5, 106.68)
    place_shunt_to_gnd(b, "Device:C", "C6", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (71.12, 106.68), 71.12, 114.3)
    b.add_junction(71.12, 106.68)

    # Power LED on +3V3_DIG
    r3 = b.add_component("Device:R", "R3", "1k", 86.36, 111.76, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C21190", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
    pwr_at(b, "+3V3_DIG", 86.36, 106.68)
    b.add_wire(86.36, 106.68, r3["1"][0], r3["1"][1])
    led1 = b.add_component("Device:LED", "LED1", "PWR_RED", 86.36, 121.92, rot=90, footprint="LED_SMD:LED_0603_1608Metric", lcsc="C2286", ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    b.add_wire(r3["2"][0], r3["2"][1], led1["2"][0], led1["2"][1])
    b.add_wire(led1["1"][0], led1["1"][1], 86.36, 127.0)
    gnd_at(b, 86.36, 127.0)

    # FB1: +3V3_DIG -> +3V3_ANA
    pwr_at(b, "+3V3_DIG", 104.14, 106.68)
    fb1 = b.add_component("Device:FerriteBead", "FB1", "600R@100MHz", 111.76, 106.68, rot=90, footprint="Inductor_SMD:L_0603_1608Metric", lcsc="C1002", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    b.add_wire(104.14, 106.68, fb1["1"][0], fb1["1"][1])
    b.add_wire(fb1["2"][0], fb1["2"][1], 134.62, 106.68)
    pwr_at(b, "+3V3_ANA", 134.62, 106.68)
    b.add_wire(134.62, 106.68, 142.24, 106.68)
    b.add_junction(134.62, 106.68)
    pwr_at(b, "PWR_FLAG", 142.24, 106.68)
    place_shunt_to_gnd(b, "Device:C", "C7", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (121.92, 106.68), 121.92, 114.3)
    b.add_junction(121.92, 106.68)
    place_shunt_to_gnd(b, "Device:C", "C8", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (129.54, 106.68), 129.54, 114.3)
    b.add_junction(129.54, 106.68)

    # U2: AMS1117-1.8 (+3V3_DIG -> +1V8)
    u2 = b.add_component("Regulator_Linear:AMS1117-1.8", "U2", "AMS1117-1.8", 53.34, 144.78, footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2", lcsc="C347220", ref_offset=(0, -6.35), val_offset=(0, -3.81))
    b.add_wire(35.56, 144.78, u2["3"][0], u2["3"][1])
    pwr_at(b, "+3V3_DIG", 35.56, 144.78)
    gnd_at(b, u2["1"][0], snap(u2["1"][1] + 2.54))
    b.add_wire(u2["1"][0], u2["1"][1], u2["1"][0], snap(u2["1"][1] + 2.54))
    b.add_wire(u2["2"][0], u2["2"][1], 78.74, 144.78)
    pwr_at(b, "+1V8", 78.74, 144.78)
    place_shunt_to_gnd(b, "Device:C", "C9", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (38.1, 144.78), 38.1, 152.4)
    b.add_junction(38.1, 144.78)
    place_shunt_to_gnd(b, "Device:C", "C10", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (43.18, 144.78), 43.18, 152.4)
    b.add_junction(43.18, 144.78)
    place_shunt_to_gnd(b, "Device:C", "C11", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (63.5, 144.78), 63.5, 152.4)
    b.add_junction(63.5, 144.78)
    place_shunt_to_gnd(b, "Device:C", "C12", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (71.12, 144.78), 71.12, 152.4)
    b.add_junction(71.12, 144.78)

    # FB2: +1V8 -> +1V8_ANA
    pwr_at(b, "+1V8", 104.14, 144.78)
    fb2 = b.add_component("Device:FerriteBead", "FB2", "600R@100MHz", 111.76, 144.78, rot=90, footprint="Inductor_SMD:L_0603_1608Metric", lcsc="C1002", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    b.add_wire(104.14, 144.78, fb2["1"][0], fb2["1"][1])
    b.add_wire(fb2["2"][0], fb2["2"][1], 134.62, 144.78)
    pwr_at(b, "+1V8_ANA", 134.62, 144.78)
    b.add_wire(134.62, 144.78, 142.24, 144.78)
    b.add_junction(134.62, 144.78)
    pwr_at(b, "PWR_FLAG", 142.24, 144.78)
    place_shunt_to_gnd(b, "Device:C", "C13", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (121.92, 144.78), 121.92, 152.4)
    b.add_junction(121.92, 144.78)
    place_shunt_to_gnd(b, "Device:C", "C14", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (129.54, 144.78), 129.54, 152.4)
    b.add_junction(129.54, 144.78)

    # D2: +5V_SYS -> SS14 -> +5V_HDMI
    pwr_at(b, "+5V_SYS", 160.02, 40.64)
    d2 = b.add_component("Diode:SS14", "D2", "SS14", 167.64, 40.64, rot=180, footprint="Diode_SMD:D_SMA", lcsc="C2480", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    b.add_wire(160.02, 40.64, d2["2"][0], d2["2"][1])
    b.add_wire(d2["1"][0], d2["1"][1], 185.42, 40.64)
    pwr_at(b, "+5V_HDMI", 185.42, 40.64)
    b.add_wire(185.42, 40.64, 193.04, 40.64)
    b.add_junction(185.42, 40.64)
    pwr_at(b, "PWR_FLAG", 193.04, 40.64)
    place_shunt_to_gnd(b, "Device:C", "C15", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (177.8, 40.64), 177.8, 48.26)
    b.add_junction(177.8, 40.64)

    # --- Section 3: CH340K USB-UART & Auto-Reset + Buttons ---
    b.add_text("3. CH340K USB-UART Bridge, Auto-Reset & RESET/BOOT Buttons", 226.06, 22.86)
    u3 = b.add_component("v1_hdmi:CH340K", "U3", "CH340K", 254.0, 53.34, lcsc="C968586", ref_offset=(0, -12.7), val_offset=(0, 12.7))

    stub_label(b, u3["1"], "USB_DP", dx=-5.08, angle=180)
    stub_label(b, u3["2"], "USB_DN", dx=-5.08, angle=180)
    # GND on pin 3 routed left (rot=270) so it does not collide with pin 4 (~DTR) below
    b.add_wire(u3["3"][0], u3["3"][1], snap(u3["3"][0] - 2.54), u3["3"][1])
    pwr_at(b, "GND", snap(u3["3"][0] - 2.54), u3["3"][1], rot=270)
    stub_pwr(b, u3["11"], "GND", dx=0, dy=-2.54, rot=180)
    b.add_nc(*u3["5"])

    # ~DTR (pin 4) & ~RTS (pin 6)
    stub_label(b, u3["4"], "USB_DTR", dx=-7.62, angle=180)
    stub_label(b, u3["6"], "USB_RTS", dx=5.08, angle=0)

    # VCC (7) and V3 (10) tied together to +3V3_DIG + C18 (100nF) + C19 (1uF)
    vcc_x = 274.32
    b.add_wire(u3["7"][0], u3["7"][1], vcc_x, u3["7"][1])
    b.add_wire(u3["10"][0], u3["10"][1], vcc_x, u3["10"][1])
    b.add_wire(vcc_x, u3["10"][1], vcc_x, u3["7"][1])
    b.add_wire(vcc_x, u3["10"][1], vcc_x, snap(u3["10"][1] - 5.08))
    pwr_at(b, "+3V3_DIG", vcc_x, snap(u3["10"][1] - 5.08))
    place_shunt_to_gnd(b, "Device:C", "C18", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (vcc_x, u3["10"][1]), 281.94, 55.88)
    b.add_junction(vcc_x, u3["10"][1])
    place_shunt_to_gnd(b, "Device:C", "C19", "1uF", "Capacitor_SMD:C_0603_1608Metric", "C15849", (281.94, 49.53), 289.56, 55.88)
    b.add_junction(281.94, 49.53)

    # TXD (8) -> R4 (100R) -> UART_RXD0 ; RXD (9) <- UART_TXD0
    r4 = b.add_component("Device:R", "R4", "100R", 294.64, u3["8"][1], rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C22775", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    b.add_wire(u3["8"][0], u3["8"][1], r4["1"][0], r4["1"][1])
    stub_hlabel(b, r4["2"], "UART_RXD0", "output", dx=5.08, angle=0)
    stub_hlabel(b, u3["9"], "UART_TXD0", "input", dx=35.56, angle=0)

    # Auto-reset Q1 (EN) & Q2 (IO0)
    # Q1: Pin1=B (-5.08,0), Pin2=E (2.54,-5.08), Pin3=C (2.54,5.08)
    q1 = b.add_component("Transistor_BJT:SS8050", "Q1", "SS8050", 254.0, 106.68, footprint="Package_TO_SOT_SMD:SOT-23", lcsc="C2150", ref_offset=(5.08, -2.54), val_offset=(5.08, 2.54))
    r5 = b.add_component("Device:R", "R5", "10k", 241.3, q1["1"][1], rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    b.add_wire(r5["2"][0], r5["2"][1], q1["1"][0], q1["1"][1])
    stub_label(b, r5["1"], "USB_DTR", dx=-5.08, angle=180)
    b.add_wire(q1["2"][0], q1["2"][1], q1["2"][0], snap(q1["2"][1] + 2.54))
    b.add_label("USB_RTS", q1["2"][0], snap(q1["2"][1] + 2.54), angle=0)

    # Q1 Collector (top) -> ESP_EN + R7 (10k to +3V3_DIG) + C20 (1uF to GND) + SW1 (RESET)
    en_bus_y = 93.98
    b.add_wire(q1["3"][0], q1["3"][1], q1["3"][0], en_bus_y)
    b.add_wire(q1["3"][0], en_bus_y, 297.18, en_bus_y)
    b.add_hlabel("ESP_EN", "output", 297.18, en_bus_y, angle=0)
    r7 = b.add_component("Device:R", "R7", "10k", 266.7, 86.36, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
    pwr_at(b, "+3V3_DIG", 266.7, 80.01)
    b.add_wire(266.7, 80.01, r7["1"][0], r7["1"][1])
    b.add_wire(r7["2"][0], r7["2"][1], 266.7, en_bus_y)
    b.add_junction(266.7, en_bus_y)
    place_shunt_to_gnd(b, "Device:C", "C20", "1uF", "Capacitor_SMD:C_0603_1608Metric", "C15849", (276.86, en_bus_y), 276.86, 101.6)
    b.add_junction(276.86, en_bus_y)

    sw1 = b.add_component("v1_hdmi:TS-1187A-B-A-B", "SW1", "RESET", 292.1, 109.22, lcsc="C318884", ref_offset=(0, -8.89), val_offset=(0, 8.89))
    b.add_wire(sw1["1"][0], sw1["1"][1], sw1["2"][0], sw1["2"][1])
    b.add_wire(289.56, sw1["1"][1], 289.56, en_bus_y)
    b.add_junction(289.56, sw1["1"][1])
    b.add_junction(289.56, en_bus_y)
    b.add_wire(sw1["3"][0], sw1["3"][1], sw1["4"][0], sw1["4"][1])
    b.add_wire(292.1, sw1["3"][1], 292.1, snap(sw1["3"][1] + 2.54))
    b.add_junction(292.1, sw1["3"][1])
    gnd_at(b, 292.1, snap(sw1["3"][1] + 2.54))

    # Q2 (IO0)
    q2 = b.add_component("Transistor_BJT:SS8050", "Q2", "SS8050", 254.0, 152.4, footprint="Package_TO_SOT_SMD:SOT-23", lcsc="C2150", ref_offset=(5.08, -2.54), val_offset=(5.08, 2.54))
    r6 = b.add_component("Device:R", "R6", "10k", 241.3, q2["1"][1], rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    b.add_wire(r6["2"][0], r6["2"][1], q2["1"][0], q2["1"][1])
    stub_label(b, r6["1"], "USB_RTS", dx=-5.08, angle=180)
    b.add_wire(q2["2"][0], q2["2"][1], q2["2"][0], snap(q2["2"][1] + 2.54))
    b.add_label("USB_DTR", q2["2"][0], snap(q2["2"][1] + 2.54), angle=0)

    io0_bus_y = 139.7
    b.add_wire(q2["3"][0], q2["3"][1], q2["3"][0], io0_bus_y)
    b.add_wire(q2["3"][0], io0_bus_y, 297.18, io0_bus_y)
    b.add_hlabel("ESP_IO0", "output", 297.18, io0_bus_y, angle=0)
    r8 = b.add_component("Device:R", "R8", "10k", 266.7, 132.08, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
    pwr_at(b, "+3V3_DIG", 266.7, 125.73)
    b.add_wire(266.7, 125.73, r8["1"][0], r8["1"][1])
    b.add_wire(r8["2"][0], r8["2"][1], 266.7, io0_bus_y)
    b.add_junction(266.7, io0_bus_y)

    sw2 = b.add_component("v1_hdmi:TS-1187A-B-A-B", "SW2", "BOOT", 292.1, 154.94, lcsc="C318884", ref_offset=(0, -8.89), val_offset=(0, 8.89))
    b.add_wire(sw2["1"][0], sw2["1"][1], sw2["2"][0], sw2["2"][1])
    b.add_wire(289.56, sw2["1"][1], 289.56, io0_bus_y)
    b.add_junction(289.56, sw2["1"][1])
    b.add_junction(289.56, io0_bus_y)
    b.add_wire(sw2["3"][0], sw2["3"][1], sw2["4"][0], sw2["4"][1])
    b.add_wire(292.1, sw2["3"][1], 292.1, snap(sw2["3"][1] + 2.54))
    b.add_junction(292.1, sw2["3"][1])
    gnd_at(b, 292.1, snap(sw2["3"][1] + 2.54))

    return b


# ==============================================================================
# SHEET 2: ESP32_SD_PS2
# ==============================================================================
def build_esp32_sd_ps2(lib_idx: SymbolLibraryIndex) -> SchBuilder:
    b = SchBuilder("ESP32_SD_PS2", "ESP32-HDMI32 (V2) - ESP32-WROVER-E, MicroSD & Dual USB-A Host (CH559L HIDman)", lib_idx)

    # --- Section 1: ESP32-WROVER-E-N8R8 ---
    b.add_text("1. ESP32-WROVER-E-N8R8 (1:1 FabGL2 / TTGO VGA32 v1.4 Pinout)", 25.4, 22.86)
    u4 = b.add_component("v1_hdmi:ESP32-WROVER-E-N8R8", "U4", "ESP32-WROVER-E-N8R8", 91.44, 83.82, lcsc="C2973667", ref_offset=(0, -30.48), val_offset=(0, 30.48))

    # Power & GND
    stub_pwr(b, u4["1"], "GND", dx=-7.62, dy=0)
    b.add_wire(u4["15"][0], u4["15"][1], snap(u4["15"][0] - 2.54), u4["15"][1])
    pwr_at(b, "GND", snap(u4["15"][0] - 2.54), u4["15"][1], rot=270)
    stub_pwr(b, u4["38"], "GND", dx=7.62, dy=0)
    stub_pwr(b, u4["39"], "GND", dx=7.62, dy=-2.54, rot=180)

    b.add_wire(u4["2"][0], u4["2"][1], 63.5, u4["2"][1])
    pwr_at(b, "+3V3_DIG", 63.5, u4["2"][1])
    place_shunt_to_gnd(b, "Device:C", "C21", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (68.58, u4["2"][1]), 68.58, snap(u4["2"][1] + 7.62))
    b.add_junction(68.58, u4["2"][1])
    place_shunt_to_gnd(b, "Device:C", "C22", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (73.66, u4["2"][1]), 73.66, snap(u4["2"][1] + 7.62))
    b.add_junction(73.66, u4["2"][1])

    # EN, IO0, UART
    stub_hlabel(b, u4["3"], "ESP_EN", "input", dx=-12.7, angle=180)
    stub_hlabel(b, u4["25"], "ESP_IO0", "input", dx=12.7, angle=0)
    stub_hlabel(b, u4["34"], "UART_RXD0", "input", dx=12.7, angle=0)
    stub_hlabel(b, u4["35"], "UART_TXD0", "output", dx=12.7, angle=0)

    # Video & Audio outputs
    stub_hlabel(b, u4["33"], "VGA_R0", "output", dx=12.7, angle=0)
    stub_hlabel(b, u4["36"], "VGA_R1", "output", dx=12.7, angle=0)
    stub_hlabel(b, u4["30"], "VGA_G0", "output", dx=12.7, angle=0)
    stub_hlabel(b, u4["31"], "VGA_G1", "output", dx=12.7, angle=0)
    stub_hlabel(b, u4["26"], "VGA_B0", "output", dx=12.7, angle=0)
    stub_hlabel(b, u4["29"], "VGA_B1", "output", dx=12.7, angle=0)
    stub_hlabel(b, u4["37"], "VGA_HSYNC", "output", dx=12.7, angle=0)
    stub_hlabel(b, u4["23"], "VGA_VSYNC", "output", dx=12.7, angle=0)
    stub_hlabel(b, u4["10"], "AUDIO_OUT", "output", dx=-12.7, angle=180)

    # MicroSD SPI (GPIO12 = SD_MOSI, NO PULL-UP!)
    stub_label(b, u4["24"], "SD_MISO", dx=7.62, angle=0)
    stub_label(b, u4["14"], "SD_MOSI", dx=-7.62, angle=180)
    stub_label(b, u4["13"], "SD_CLK", dx=-7.62, angle=180)
    stub_label(b, u4["16"], "SD_CS", dx=-7.62, angle=180)

    # PS/2 3.3V lines
    stub_label(b, u4["9"], "KB_CLK_3V3", dx=-7.62, angle=180)
    stub_label(b, u4["8"], "KB_DATA_3V3", dx=-7.62, angle=180)
    stub_label(b, u4["11"], "MS_CLK_3V3", dx=-7.62, angle=180)
    stub_label(b, u4["12"], "MS_DATA_3V3", dx=-7.62, angle=180)

    # Unused ESP32 pins -> NC
    for p in ("4", "5", "6", "7", "17", "18", "19", "20", "21", "22", "27", "28", "32"):
        b.add_nc(*u4[p])

    # --- Section 2: MicroSD Push-Push Slot ---
    b.add_text("2. MicroSD Push-Push (NO pull-up on GPIO12 / MOSI!)", 152.4, 22.86)
    j2 = b.add_component("v1_hdmi:TF-15×15", "J2", "MicroSD_PushPush", 190.5, 68.58, lcsc="C111196", ref_offset=(0, -33.02), val_offset=(0, 33.02))

    # VDD & VSS on J2
    b.add_wire(j2["4"][0], j2["4"][1], snap(j2["4"][0] - 5.08), j2["4"][1])
    pwr_at(b, "+3V3_DIG", snap(j2["4"][0] - 5.08), j2["4"][1], rot=90)
    b.add_wire(j2["6"][0], j2["6"][1], snap(j2["6"][0] - 5.08), j2["6"][1])
    pwr_at(b, "GND", snap(j2["6"][0] - 5.08), j2["6"][1], rot=270)
    for gp in ("10", "11", "12", "13"):
        dy = 2.54 if gp in ("10", "11") else -2.54
        rot = 0 if dy > 0 else 180
        stub_pwr(b, j2[gp], "GND", dx=0, dy=dy, rot=rot)

    # SPI signals directly labeled on J2 (NO pull-up on SD_MOSI / GPIO12!)
    for pnum, net in [("2", "SD_CS"), ("3", "SD_MOSI"), ("5", "SD_CLK"), ("7", "SD_MISO")]:
        stub_label(b, j2[pnum], net, dx=-10.16, angle=0)
    for p in ("1", "8", "9"):
        b.add_nc(*j2[p])

    # Pull-ups (R9, R10, R11) and Decoupling (C23, C24) neatly spaced below J2
    for net, rref, rx in [("SD_CS", "R9", 152.4), ("SD_CLK", "R10", 165.1), ("SD_MISO", "R11", 177.8)]:
        r = b.add_component("Device:R", rref, "10k", rx, 121.92, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
        b.add_wire(r["1"][0], r["1"][1], rx, 115.57)
        pwr_at(b, "+3V3_DIG", rx, 115.57)
        b.add_wire(r["2"][0], r["2"][1], rx, 129.54)
        b.add_label(net, rx, 129.54, angle=0)

    for cref, cval, cfp, clcsc, cx in [
        ("C23", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", 193.04),
        ("C24", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", 205.74),
    ]:
        pwr_at(b, "+3V3_DIG", cx, 115.57)
        place_shunt_to_gnd(b, "Device:C", cref, cval, cfp, clcsc, (cx, 115.57), cx, 121.92)

    # --- Section 3: WCH CH559L USB Host Bridge (HIDman-mini, OSC_INTERNAL) & 3.3V Open-Drain PS/2 ---
    b.add_text("3. WCH CH559L Dual USB Host Bridge (HIDman-mini, 3.3V Open-Drain PS/2 + Bootloader)", 236.22, 22.86)
    u6 = b.add_component("v1_hdmi:CH559L", "U6", "CH559L", 304.8, 96.52, lcsc="C150548", ref_offset=(-58.42, -38.1), val_offset=(-58.42, -33.02))

    # CH559L Power: VIN5 (41) <- +5V_SYS + C47 (10uF) + C48 (100nF); VDD33 (42) -> CH559_V33 + C49 (100nF); GND (18)
    v5_x, v5_y = u6["41"]
    b.add_wire(v5_x, v5_y, v5_x, snap(v5_y - 7.62))
    b.add_wire(v5_x, snap(v5_y - 7.62), snap(v5_x + 7.62), snap(v5_y - 7.62))
    pwr_at(b, "+5V_SYS", snap(v5_x + 7.62), snap(v5_y - 7.62))
    place_shunt_to_gnd(b, "Device:C", "C47", "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (snap(v5_x + 15.24), snap(v5_y - 7.62)), snap(v5_x + 15.24), snap(v5_y + 2.54))
    b.add_wire(snap(v5_x + 7.62), snap(v5_y - 7.62), snap(v5_x + 15.24), snap(v5_y - 7.62))
    b.add_junction(snap(v5_x + 7.62), snap(v5_y - 7.62))
    b.add_junction(snap(v5_x + 15.24), snap(v5_y - 7.62))
    place_shunt_to_gnd(b, "Device:C", "C48", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (snap(v5_x + 22.86), snap(v5_y - 7.62)), snap(v5_x + 22.86), snap(v5_y + 2.54))
    b.add_wire(snap(v5_x + 15.24), snap(v5_y - 7.62), snap(v5_x + 22.86), snap(v5_y - 7.62))

    v33_x, v33_y = u6["42"]
    b.add_wire(v33_x, v33_y, v33_x, snap(v33_y - 5.08))
    b.add_wire(v33_x, snap(v33_y - 5.08), snap(v33_x - 15.24), snap(v33_y - 5.08))
    b.add_label("CH559_V33", snap(v33_x - 7.62), snap(v33_y - 5.08), angle=0)
    b.add_junction(snap(v33_x - 7.62), snap(v33_y - 5.08))
    place_shunt_to_gnd(b, "Device:C", "C49", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (snap(v33_x - 15.24), snap(v33_y - 5.08)), snap(v33_x - 15.24), snap(v33_y + 2.54))

    g18_x, g18_y = u6["18"]
    b.add_wire(g18_x, g18_y, g18_x, snap(g18_y + 5.08))
    gnd_at(b, g18_x, snap(g18_y + 5.08))

    # Bootloader pin P4.6 (16): pull-up 10k (R41) to CH559_V33 + tactile switch SW3 (CH559_BOOT) to GND
    b_x, b_y = u6["16"]
    sw3 = b.add_component("v1_hdmi:TS-1187A-B-A-B", "SW3", "CH559_BOOT", snap(b_x + 25.4), snap(b_y + 20.32), lcsc="C318884", ref_offset=(0, -8.89), val_offset=(0, 8.89))
    boot_y = sw3["1"][1]
    b.add_wire(b_x, b_y, b_x, boot_y)
    b.add_label("CH559_BOOT", b_x, snap(b_y + 7.62), angle=0)
    b.add_wire(sw3["1"][0], sw3["1"][1], sw3["2"][0], sw3["2"][1])
    b.add_wire(b_x, boot_y, sw3["1"][0], boot_y)
    b.add_junction(b_x, boot_y)
    r41 = b.add_component("Device:R", "R41", "10k", snap(b_x - 12.7), snap(boot_y - 7.62), footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    b.add_wire(r41["1"][0], r41["1"][1], snap(b_x - 12.7), snap(r41["1"][1] - 2.54))
    b.add_label("CH559_V33", snap(b_x - 12.7), snap(r41["1"][1] - 2.54), angle=0)
    b.add_wire(r41["2"][0], r41["2"][1], snap(b_x - 12.7), boot_y)
    b.add_wire(snap(b_x - 12.7), boot_y, b_x, boot_y)
    b.add_wire(sw3["3"][0], sw3["3"][1], sw3["4"][0], sw3["4"][1])
    b.add_wire(snap(b_x + 25.4), sw3["3"][1], snap(b_x + 25.4), snap(sw3["3"][1] + 5.08))
    b.add_junction(snap(b_x + 25.4), sw3["3"][1])
    gnd_at(b, snap(b_x + 25.4), snap(sw3["3"][1] + 5.08))

    # CH559L PS/2 HIDman-mini pinout -> intermediate CH559_* nets
    stub_label(b, u6["35"], "CH559_KB_CLK", dx=10.16, angle=0)
    b.add_wire(u6["37"][0], u6["37"][1], u6["37"][0], snap(u6["37"][1] - 5.08))
    b.add_label("CH559_KB_DATA", u6["37"][0], snap(u6["37"][1] - 5.08), angle=90)
    b.add_wire(u6["13"][0], u6["13"][1], u6["13"][0], snap(u6["13"][1] + 5.08))
    b.add_label("CH559_MS_CLK", u6["13"][0], snap(u6["13"][1] + 5.08), angle=270)
    b.add_wire(u6["14"][0], u6["14"][1], u6["14"][0], snap(u6["14"][1] + 7.62))
    b.add_label("CH559_MS_DATA", u6["14"][0], snap(u6["14"][1] + 7.62), angle=270)

    # CH559L Dual USB Host differential pairs
    stub_label(b, u6["32"], "USB0_DM", dx=10.16, angle=0)
    stub_label(b, u6["31"], "USB0_DP", dx=10.16, angle=0)
    stub_label(b, u6["30"], "USB1_DM", dx=10.16, angle=0)
    stub_label(b, u6["29"], "USB1_DP", dx=10.16, angle=0)

    # NC on unused CH559L pins
    used_u6 = {13, 14, 16, 18, 29, 30, 31, 32, 35, 37, 41, 42}
    for p in range(1, 49):
        if p not in used_u6:
            b.add_nc(*u6[str(p)])

    # PS/2 3.3V open-drain interface: CH559_* -> 1k series (R42..R45) -> *_3V3 + 10k pull-up (R12..R15) to +3V3_DIG
    ps2_3v3_channels = [
        ("KB_CLK", "R42", "R12", 43.18),
        ("KB_DATA", "R43", "R13", 86.36),
        ("MS_CLK", "R44", "R14", 129.54),
        ("MS_DATA", "R45", "R15", 172.72),
    ]
    for sig, rser, rpu, cx in ps2_3v3_channels:
        cy = 165.1
        rs = b.add_component("Device:R", rser, "1k", cx, cy, rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C21190", ref_offset=(0, -3.81), val_offset=(0, 3.81))
        stub_label(b, rs["1"], f"CH559_{sig}", dx=-7.62, angle=180)
        b.add_wire(rs["2"][0], rs["2"][1], snap(cx + 15.24), cy)
        b.add_label(f"{sig}_3V3", snap(cx + 15.24), cy, angle=0)
        rp = b.add_component("Device:R", rpu, "10k", snap(cx + 10.16), snap(cy - 7.62), footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
        b.add_wire(rp["2"][0], rp["2"][1], snap(cx + 10.16), cy)
        b.add_junction(snap(cx + 10.16), cy)
        b.add_wire(rp["1"][0], rp["1"][1], snap(cx + 10.16), snap(rp["1"][1] - 2.54))
        pwr_at(b, "+3V3_DIG", snap(cx + 10.16), snap(rp["1"][1] - 2.54))

    # Dedicated CH559L USB0 ISP programming header (DNP, D+/D-/GND only, NO VBUS)
    j6 = b.add_component(
        "Connector_Generic:Conn_01x03",
        "J6",
        "J_CH559_PROG",
        215.9,
        165.1,
        footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
        lcsc="",
        dnp=True,
        ref_offset=(0, -6.35),
        val_offset=(0, 6.35),
    )
    stub_label(b, j6["1"], "USB0_DP", dx=-7.62, angle=180)
    stub_label(b, j6["2"], "USB0_DM", dx=-7.62, angle=180)
    stub_pwr(b, j6["3"], "GND", dx=-7.62, dy=0)

    # --- Section 4: Dual USB-A Host Ports (SY6280AAC 567mA + USBLC6-2SC6 + AF180QT1.0 SMD) ---
    b.add_text("4. Dual USB-A Host Ports (2x SY6280AAC 567mA + 2x USBLC6-2SC6 ESD + 2x AF180QT1.0 SMD)", 25.4, 185.42)
    usb_ports = [
        ("0", "USB-A_HOST0", "U7", "R39", "R46", "C50", "C52", "C54", "D5", "J3", 38.1),
        ("1", "USB-A_HOST1", "U8", "R40", "R47", "C51", "C53", "C55", "D6", "J4", 228.6),
    ]
    for idx, jval, uref, rset, ren, cin, cbulk, cbyp, dref, jref, ox in usb_ports:
        oy = 226.06
        vbus_net = f"VBUS_USB{idx}"
        dp_net = f"USB{idx}_DP"
        dm_net = f"USB{idx}_DM"

        # Current-limited high-side switch SY6280AAC (U7 / U8)
        sw_ic = b.add_component("v1_hdmi:SY6280AAC", uref, "SY6280AAC", snap(ox + 30.48), oy, lcsc="C55136", ref_offset=(-7.62, -15.24), val_offset=(0, 15.24))
        # IN (5) tied to +5V_SYS + Cin (10uF); EN (4) pulled up via 10k (R46 / R47) to +5V_SYS
        in_x, in_y = sw_ic["5"]
        en_x, en_y = sw_ic["4"]
        b.add_wire(in_x, in_y, in_x, snap(in_y - 5.08))
        b.add_wire(snap(in_x - 10.16), snap(in_y - 5.08), in_x, snap(in_y - 5.08))
        pwr_at(b, "+5V_SYS", snap(in_x - 10.16), snap(in_y - 5.08))
        place_shunt_to_gnd(b, "Device:C", cin, "10uF", "Capacitor_SMD:C_0805_2012Metric", "C15850", (snap(in_x - 5.08), snap(in_y - 5.08)), snap(in_x - 5.08), snap(in_y + 5.08))
        b.add_junction(snap(in_x - 5.08), snap(in_y - 5.08))

        r_en = b.add_component("Device:R", ren, "10k", snap(en_x + 7.62), snap(en_y - 7.62), footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
        b.add_wire(en_x, en_y, en_x, r_en["2"][1])
        b.add_wire(en_x, r_en["2"][1], r_en["2"][0], r_en["2"][1])
        b.add_wire(r_en["1"][0], r_en["1"][1], r_en["1"][0], snap(r_en["1"][1] - 2.54))
        pwr_at(b, "+5V_SYS", r_en["1"][0], snap(r_en["1"][1] - 2.54))

        # GND (2) -> GND, ISET (3) -> 12k -> GND
        g2_x, g2_y = sw_ic["2"]
        b.add_wire(g2_x, g2_y, g2_x, snap(g2_y + 5.08))
        gnd_at(b, g2_x, snap(g2_y + 5.08))

        is_x, is_y = sw_ic["3"]
        r_i = b.add_component("Device:R", rset, "12k", snap(is_x + 12.7), snap(is_y + 10.16), footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C22790", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
        b.add_wire(is_x, is_y, is_x, snap(is_y + 2.54))
        b.add_wire(is_x, snap(is_y + 2.54), r_i["1"][0], snap(is_y + 2.54))
        b.add_wire(r_i["1"][0], snap(is_y + 2.54), r_i["1"][0], r_i["1"][1])
        b.add_wire(r_i["2"][0], r_i["2"][1], r_i["2"][0], snap(r_i["2"][1] + 2.54))
        gnd_at(b, r_i["2"][0], snap(r_i["2"][1] + 2.54))

        # OUT (1) -> VBUS_USBx + Cbulk (100uF) + Cbyp (100nF)
        out_x, out_y = sw_ic["1"]
        b.add_wire(out_x, out_y, out_x, snap(out_y + 5.08))
        b.add_wire(out_x, snap(out_y + 5.08), snap(out_x - 20.32), snap(out_y + 5.08))
        b.add_label(vbus_net, snap(out_x - 20.32), snap(out_y + 5.08), angle=180)
        place_shunt_to_gnd(b, "Device:C", cbulk, "100uF", "Capacitor_SMD:C_1206_3216Metric", "C312983", (snap(out_x - 10.16), snap(out_y + 5.08)), snap(out_x - 10.16), snap(out_y + 15.24))
        b.add_junction(snap(out_x - 10.16), snap(out_y + 5.08))
        place_shunt_to_gnd(b, "Device:C", cbyp, "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (snap(out_x - 15.24), snap(out_y + 5.08)), snap(out_x - 15.24), snap(out_y + 15.24))
        b.add_junction(snap(out_x - 15.24), snap(out_y + 5.08))

        # ESD Protection USBLC6-2SC6 (D5 / D6)
        esd = b.add_component("v1_hdmi:USBLC6-2SC6", dref, "USBLC6-2SC6", snap(ox + 91.44), oy, lcsc="C7519", ref_offset=(0, -15.24), val_offset=(0, 15.24))
        stub_label(b, esd["6"], dp_net, dx=7.62, angle=0)
        stub_label(b, esd["1"], dp_net, dx=-7.62, angle=180)
        stub_label(b, esd["4"], dm_net, dx=7.62, angle=0)
        stub_label(b, esd["3"], dm_net, dx=-7.62, angle=180)
        stub_label(b, esd["5"], vbus_net, dx=7.62, angle=0)
        stub_pwr(b, esd["2"], "GND", dx=-7.62, dy=0)

        # USB-A SMD Female Connector AF180QT1.0 (J3 / J4)
        jusb = b.add_component("v1_hdmi:AF180QT1.0", jref, jval, snap(ox + 144.78), oy, lcsc="C404963", ref_offset=(0, -17.78), val_offset=(0, 17.78))
        stub_label(b, jusb["1"], vbus_net, dx=-7.62, angle=180)
        stub_label(b, jusb["2"], dm_net, dx=-7.62, angle=180)
        stub_label(b, jusb["3"], dp_net, dx=-7.62, angle=180)
        stub_pwr(b, jusb["4"], "GND", dx=-7.62, dy=0)
        stub_pwr(b, jusb["5"], "GND", dx=0, dy=-2.54, rot=180)
        stub_pwr(b, jusb["6"], "GND", dx=0, dy=2.54, rot=0)

    return b


# ==============================================================================
# SHEET 3: Video_Audio_HDMI
# ==============================================================================
def build_video_audio_hdmi(lib_idx: SymbolLibraryIndex) -> SchBuilder:
    b = SchBuilder("Video_Audio_HDMI", "ESP32-HDMI32 (V2) - RGB DAC, Audio Filter, MS9288C & HDMI", lib_idx)

    # --- Section 1: RGB DAC & Audio Filter ---
    b.add_text("1. RGB 2-bit DAC Networks & SID Audio Filter", 25.4, 22.86)
    rgb_cfg = [
        ("R", "VGA_R1", "VGA_R0", "R20", "R21", "R22", "C25", "DAC_RIN", 45.72),
        ("G", "VGA_G1", "VGA_G0", "R23", "R24", "R25", "C26", "DAC_GIN", 88.9),
        ("B", "VGA_B1", "VGA_B0", "R26", "R27", "R28", "C27", "DAC_BIN", 132.08),
    ]
    for _ch, msb_net, lsb_net, rmsb, rlsb, rterm, cac, out_net, base_y in rgb_cfg:
        y_msb = base_y
        y_lsb = snap(base_y + 12.7)
        r_m = b.add_component("Device:R", rmsb, "390R", 53.34, y_msb, rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C23151", ref_offset=(0, -3.81), val_offset=(0, 3.81))
        r_l = b.add_component("Device:R", rlsb, "820R", 53.34, y_lsb, rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C23253", ref_offset=(0, -3.81), val_offset=(0, 3.81))
        stub_hlabel(b, r_m["1"], msb_net, "input", dx=-7.62, angle=180)
        stub_hlabel(b, r_l["1"], lsb_net, "input", dx=-7.62, angle=180)

        node_x = 68.58
        b.add_wire(r_m["2"][0], r_m["2"][1], node_x, y_msb)
        b.add_wire(r_l["2"][0], r_l["2"][1], node_x, y_lsb)
        b.add_wire(node_x, y_msb, node_x, y_lsb)
        b.add_junction(node_x, y_msb)

        place_shunt_to_gnd(b, "Device:R", rterm, "75R", "Resistor_SMD:R_0603_1608Metric", "C4275", (node_x, y_msb), node_x, snap(y_lsb + 10.16))
        b.add_junction(node_x, y_lsb)

        c_ac = b.add_component("Device:C", cac, "100nF", 81.28, y_msb, rot=90, footprint="Capacitor_SMD:C_0603_1608Metric", lcsc="C14663", ref_offset=(0, -3.81), val_offset=(0, 3.81))
        b.add_wire(node_x, y_msb, c_ac["1"][0], c_ac["1"][1])
        stub_label(b, c_ac["2"], out_net, dx=7.62, angle=0)

    # Syncs: HSYNC & VSYNC through 100R
    for idx, (snet, rref, out_net, sy) in enumerate([
        ("VGA_HSYNC", "R29", "HDMI_HSIN", 175.26),
        ("VGA_VSYNC", "R30", "HDMI_VSIN", 190.5),
    ]):
        rs = b.add_component("Device:R", rref, "100R", 53.34, sy, rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C22775", ref_offset=(0, -3.81), val_offset=(0, 3.81))
        stub_hlabel(b, rs["1"], snet, "input", dx=-7.62, angle=180)
        stub_label(b, rs["2"], out_net, dx=7.62, angle=0)

    # Audio filter: AUDIO_OUT -> 1k (R31) -> (10nF C28 to GND) -> 1uF (C29) ALIN + 1uF (C30) ARIN
    ay = 213.36
    r31 = b.add_component("Device:R", "R31", "1k", 53.34, ay, rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C21190", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    stub_hlabel(b, r31["1"], "AUDIO_OUT", "input", dx=-7.62, angle=180)
    af_x = 68.58
    b.add_wire(r31["2"][0], r31["2"][1], af_x, ay)
    place_shunt_to_gnd(b, "Device:C", "C28", "10nF", "Capacitor_SMD:C_0603_1608Metric", "C57112", (af_x, ay), af_x, snap(ay + 10.16))
    b.add_junction(af_x, ay)
    c29 = b.add_component("Device:C", "C29", "1uF", 83.82, snap(ay - 5.08), rot=90, footprint="Capacitor_SMD:C_0603_1608Metric", lcsc="C15849", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    c30 = b.add_component("Device:C", "C30", "1uF", 83.82, snap(ay + 7.62), rot=90, footprint="Capacitor_SMD:C_0603_1608Metric", lcsc="C15849", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    b.add_wire_l(af_x, ay, c29["1"][0], c29["1"][1], horiz_first=False)
    b.add_wire_l(af_x, ay, c30["1"][0], c30["1"][1], horiz_first=False)
    stub_label(b, c29["2"], "AUD_ALIN", dx=7.62, angle=0)
    stub_label(b, c30["2"], "AUD_ARIN", dx=7.62, angle=0)

    # --- Section 2: MS9288C Bridge & 24.576 MHz Crystal ---
    b.add_text("2. MacroSilicon MS9288C (Standalone Mode) & 24.576 MHz Crystal", 132.08, 22.86)
    u5 = b.add_component("v1_hdmi:MS9288C", "U5", "MS9288C", 190.5, 111.76, lcsc="C2914316", ref_offset=(-27.94, -43.18), val_offset=(-27.94, -40.64))

    # Analog/Digital inputs on MS9288C
    stub_label(b, u5["48"], "DAC_RIN", dx=7.62, angle=0)
    stub_label(b, u5["44"], "DAC_GIN", dx=7.62, angle=0)
    stub_label(b, u5["40"], "DAC_BIN", dx=7.62, angle=0)
    stub_label(b, u5["34"], "HDMI_HSIN", dx=-7.62, angle=180)
    stub_label(b, u5["35"], "HDMI_VSIN", dx=-7.62, angle=180)
    stub_label(b, u5["30"], "AUD_ALIN", dx=-7.62, angle=180)
    stub_label(b, u5["33"], "AUD_ARIN", dx=-7.62, angle=180)

    # Power rails on MS9288C (top edge pins)
    # DVDD33: 5, 11, 24, 36
    for p in ("5", "11", "24", "36"):
        stub_pwr(b, u5[p], "+3V3_DIG", dx=0, dy=-5.08)
    # AVDD33: 12, 38, 39, 43, 47
    for p in ("12", "38", "39", "43", "47"):
        stub_pwr(b, u5[p], "+3V3_ANA", dx=0, dy=-12.7)
    # DVDD18: 7
    stub_pwr(b, u5["7"], "+1V8", dx=0, dy=-10.16)
    # AVDD18 (16, 21) & AVDD18_ADC (1, 42, 46)
    for p in ("16", "21", "1", "42", "46"):
        stub_pwr(b, u5[p], "+1V8_ANA", dx=0, dy=-20.32)

    # GND & EP (bottom edge pins: 2, 6, 27, 41, 45, 49)
    for p in ("2", "6", "27", "41", "45", "49"):
        stub_pwr(b, u5[p], "GND", dx=0, dy=5.08)

    # Standalone config: MCUSEL (4) NC, NC pins (3, 31, 32) NC
    for p in ("3", "4", "31", "32"):
        b.add_nc(*u5[p])

    # SCL (28), SDA (29) labeled cleanly, pull-ups placed in Section 3
    stub_label(b, u5["28"], "MS_SCL", dx=7.62, angle=0)
    stub_label(b, u5["29"], "MS_SDA", dx=7.62, angle=0)

    # SWREF (13) -> R34 (1k) -> GND
    place_shunt_to_gnd(b, "Device:R", "R34", "1k", "Resistor_SMD:R_0603_1608Metric", "C21190", u5["13"], snap(u5["13"][0] + 22.86), snap(u5["13"][1] + 5.08))

    # VREF (37) -> C44 (100nF) -> GND
    place_shunt_to_gnd(b, "Device:C", "C44", "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", u5["37"], snap(u5["37"][0] - 10.16), snap(u5["37"][1] + 5.08))

    # XTALI (25) & XTALO (26) labeled cleanly to avoid crossing wires
    stub_label(b, u5["25"], "XTALI", dx=-7.62, angle=180)
    stub_label(b, u5["26"], "XTALO", dx=-7.62, angle=180)

    # 24.576 MHz Crystal Y1 + 2x 18pF in dedicated non-overlapping zone
    y1 = b.add_component("v1_hdmi:X322524576MOB4SC", "Y1", "24.576MHz", 132.08, 144.78, lcsc="C70568", ref_offset=(0, -6.35), val_offset=(0, 6.35))
    b.add_wire(y1["2"][0], y1["2"][1], snap(y1["2"][0] + 2.54), y1["2"][1])
    pwr_at(b, "GND", snap(y1["2"][0] + 2.54), y1["2"][1], rot=90)
    b.add_wire(y1["4"][0], y1["4"][1], snap(y1["4"][0] - 2.54), y1["4"][1])
    pwr_at(b, "GND", snap(y1["4"][0] - 2.54), y1["4"][1], rot=270)
    stub_label(b, y1["1"], "XTALI", dx=-7.62, angle=180)
    stub_label(b, y1["3"], "XTALO", dx=7.62, angle=0)
    place_shunt_to_gnd(b, "Device:C", "C45", "18pF", "Capacitor_SMD:C_0603_1608Metric", "C1647", (snap(y1["1"][0] - 5.08), y1["1"][1]), snap(y1["1"][0] - 5.08), 157.48)
    b.add_junction(snap(y1["1"][0] - 5.08), y1["1"][1])
    place_shunt_to_gnd(b, "Device:C", "C46", "18pF", "Capacitor_SMD:C_0603_1608Metric", "C1647", (snap(y1["3"][0] + 5.08), y1["3"][1]), snap(y1["3"][0] + 5.08), 157.48)
    b.add_junction(snap(y1["3"][0] + 5.08), y1["3"][1])

    # TMDS, DDC, HPD labels on MS9288C
    tmds_ms_pins = [
        ("23", "TMDS_D2+"), ("22", "TMDS_D2-"),
        ("20", "TMDS_D1+"), ("19", "TMDS_D1-"),
        ("18", "TMDS_D0+"), ("17", "TMDS_D0-"),
        ("15", "TMDS_CLK+"), ("14", "TMDS_CLK-"),
    ]
    for p, net in tmds_ms_pins:
        stub_label(b, u5[p], net, dx=7.62, angle=0)

    stub_label(b, u5["10"], "HDMI_DDC_SCL", dx=-7.62, angle=180)
    stub_label(b, u5["9"], "HDMI_DDC_SDA", dx=-7.62, angle=180)
    stub_label(b, u5["8"], "MS_HPD", dx=-7.62, angle=180)

    # Decoupling cap banks (C31..C43: 13x 100nF)
    b.add_text("3. MS9288C Decoupling Capacitors", 132.08, 172.72)
    decap_cfg = [
        ("+3V3_DIG", [("C31", 137.16), ("C32", 147.32), ("C33", 157.48), ("C34", 167.64)], 185.42),
        ("+3V3_ANA", [("C35", 180.34), ("C36", 190.5), ("C37", 200.66), ("C38", 210.82)], 185.42),
        ("+1V8", [("C39", 137.16)], 215.9),
        ("+1V8_ANA", [("C40", 149.86), ("C41", 160.02), ("C42", 170.18), ("C43", 180.34)], 215.9),
    ]
    for rail, caps, cy in decap_cfg:
        for cref, cx in caps:
            pwr_at(b, rail, cx, snap(cy - 6.35))
            place_shunt_to_gnd(b, "Device:C", cref, "100nF", "Capacitor_SMD:C_0603_1608Metric", "C14663", (cx, snap(cy - 6.35)), cx, cy)

    # MS9288C I2C slave pull-ups (R32, R33)
    for net, rref, rx in [("MS_SCL", "R32", 223.52), ("MS_SDA", "R33", 236.22)]:
        r = b.add_component("Device:R", rref, "10k", rx, 185.42, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C25804", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
        b.add_wire(r["1"][0], r["1"][1], rx, 179.07)
        pwr_at(b, "+3V3_DIG", rx, 179.07)
        b.add_wire(r["2"][0], r["2"][1], rx, 193.04)
        b.add_label(net, rx, 193.04, angle=0)

    # --- Section 4: ESD0524P x2 & HDMI Type-A (J5) ---
    b.add_text("4. HDMI ESD Protection (2x ESD0524P) & HDMI Type-A", 254.0, 22.86)
    d3 = b.add_component("v1_hdmi:ESD0524P", "D3", "ESD0524P", 279.4, 63.5, lcsc="C840786", ref_offset=(0, -8.89), val_offset=(0, 8.89))
    d4 = b.add_component("v1_hdmi:ESD0524P", "D4", "ESD0524P", 279.4, 93.98, lcsc="C840786", ref_offset=(0, -8.89), val_offset=(0, 8.89))

    # ESD0524P flow-through: (1,10), (2,9), (4,7), (5,6); GND=(3,8)
    esd_pairs_d3 = [("1", "10", "TMDS_D2+"), ("2", "9", "TMDS_D2-"), ("4", "7", "TMDS_D1+"), ("5", "6", "TMDS_D1-")]
    esd_pairs_d4 = [("1", "10", "TMDS_D0+"), ("2", "9", "TMDS_D0-"), ("4", "7", "TMDS_CLK+"), ("5", "6", "TMDS_CLK-")]
    for ddev, pairs in [(d3, esd_pairs_d3), (d4, esd_pairs_d4)]:
        for p_in, p_nc, net in pairs:
            stub_label(b, ddev[p_in], net, dx=-7.62, angle=180)
            stub_label(b, ddev[p_nc], net, dx=7.62, angle=0)
        stub_pwr(b, ddev["3"], "GND", dx=-2.54, dy=2.54)
        stub_pwr(b, ddev["8"], "GND", dx=2.54, dy=2.54)

    j5 = b.add_component("v1_hdmi:HDMI-001", "J5", "HDMI-001", 342.9, 88.9, lcsc="C138388", ref_offset=(0, -30.48), val_offset=(0, 30.48))
    hdmi_tmds = [
        ("1", "TMDS_D2+"), ("3", "TMDS_D2-"),
        ("4", "TMDS_D1+"), ("6", "TMDS_D1-"),
        ("7", "TMDS_D0+"), ("9", "TMDS_D0-"),
        ("10", "TMDS_CLK+"), ("12", "TMDS_CLK-"),
    ]
    for p, net in hdmi_tmds:
        dx = -7.62 if p in ("1", "3", "7", "9") else 7.62
        ang = 180 if dx < 0 else 0
        stub_label(b, j5[p], net, dx=dx, angle=ang)

    # HDMI Shields & GND (2, 5, 8, 11, 17, 20, 21, 22, 23)
    for p in ("2", "5", "8", "11", "17", "20", "21", "22", "23"):
        if p in ("5", "11", "17"):
            stub_pwr(b, j5[p], "GND", dx=-5.08, dy=2.54)
        elif p in ("2", "8"):
            stub_pwr(b, j5[p], "GND", dx=5.08, dy=2.54)
        else:
            stub_pwr(b, j5[p], "GND", dx=0, dy=5.08)

    b.add_nc(*j5["13"])  # CEC
    b.add_nc(*j5["14"])  # Reserved

    # +5VPower (18)
    stub_pwr(b, j5["18"], "+5V_HDMI", dx=5.08, dy=-2.54)

    # DDC SCL (15) & SDA (16) + 4.7k pull-ups to +5V_HDMI
    scl_x, scl_y = j5["15"]
    b.add_wire(scl_x, scl_y, snap(scl_x - 10.16), scl_y)
    b.add_label("HDMI_DDC_SCL", snap(scl_x - 10.16), scl_y, angle=0)
    r35 = b.add_component("Device:R", "R35", "4.7k", snap(scl_x - 5.08), snap(scl_y - 7.62), footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C23162", ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    b.add_wire(snap(scl_x - 5.08), scl_y, r35["2"][0], r35["2"][1])
    b.add_junction(snap(scl_x - 5.08), scl_y)
    b.add_wire(r35["1"][0], r35["1"][1], snap(scl_x - 5.08), snap(r35["1"][1] - 2.54))
    pwr_at(b, "+5V_HDMI", snap(scl_x - 5.08), snap(r35["1"][1] - 2.54))

    sda_x, sda_y = j5["16"]
    b.add_wire(sda_x, sda_y, snap(sda_x + 12.7), sda_y)
    b.add_label("HDMI_DDC_SDA", snap(sda_x + 12.7), sda_y, angle=180)
    r36 = b.add_component("Device:R", "R36", "4.7k", snap(sda_x + 7.62), snap(sda_y - 7.62), footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C23162", ref_offset=(2.54, -1.27), val_offset=(2.54, 1.27))
    b.add_wire(snap(sda_x + 7.62), sda_y, r36["2"][0], r36["2"][1])
    b.add_junction(snap(sda_x + 7.62), sda_y)
    b.add_wire(r36["1"][0], r36["1"][1], snap(sda_x + 7.62), snap(r36["1"][1] - 2.54))
    pwr_at(b, "+5V_HDMI", snap(sda_x + 7.62), snap(r36["1"][1] - 2.54))

    # HPD (19): J5:19 -> R38 (100k to GND) & -> R37 (1k) -> MS_HPD
    hpd_x, hpd_y = j5["19"]
    r37 = b.add_component("Device:R", "R37", "1k", snap(hpd_x - 12.7), hpd_y, rot=90, footprint="Resistor_SMD:R_0603_1608Metric", lcsc="C21190", ref_offset=(0, -3.81), val_offset=(0, 3.81))
    b.add_wire(hpd_x, hpd_y, r37["2"][0], r37["2"][1])
    stub_label(b, r37["1"], "MS_HPD", dx=-5.08, angle=180)
    place_shunt_to_gnd(b, "Device:R", "R38", "100k", "Resistor_SMD:R_0603_1608Metric", "C25803", (snap(hpd_x - 5.08), hpd_y), snap(hpd_x - 5.08), snap(hpd_y + 10.16))
    b.add_junction(snap(hpd_x - 5.08), hpd_y)

    return b


# ==============================================================================
# ROOT SHEET: ESP32-HDMI32
# ==============================================================================
def build_root(lib_idx: SymbolLibraryIndex) -> SchBuilder:
    b = SchBuilder("Root", "ESP32-HDMI32 (V2) - Top Hierarchy", lib_idx, is_root=True)
    b.add_text("ESP32-HDMI32 (V2) - LilyGO TTGO VGA32 v1.4 Compatible HDMI + Dual USB-A Host", 30.48, 22.86, size=3.0)

    s1_pins = [
        ("UART_RXD0", "output", "R", 7.62),
        ("UART_TXD0", "input", "R", 12.7),
        ("ESP_EN", "output", "R", 17.78),
        ("ESP_IO0", "output", "R", 22.86),
    ]
    s2_pins = [
        ("UART_RXD0", "input", "L", 7.62),
        ("UART_TXD0", "output", "L", 12.7),
        ("ESP_EN", "input", "L", 17.78),
        ("ESP_IO0", "input", "L", 22.86),
        ("VGA_R0", "output", "R", 5.08),
        ("VGA_R1", "output", "R", 10.16),
        ("VGA_G0", "output", "R", 15.24),
        ("VGA_G1", "output", "R", 20.32),
        ("VGA_B0", "output", "R", 25.4),
        ("VGA_B1", "output", "R", 30.48),
        ("VGA_HSYNC", "output", "R", 35.56),
        ("VGA_VSYNC", "output", "R", 40.64),
        ("AUDIO_OUT", "output", "R", 45.72),
    ]
    s3_pins = [
        ("VGA_R0", "input", "L", 5.08),
        ("VGA_R1", "input", "L", 10.16),
        ("VGA_G0", "input", "L", 15.24),
        ("VGA_G1", "input", "L", 20.32),
        ("VGA_B0", "input", "L", 25.4),
        ("VGA_B1", "input", "L", 30.48),
        ("VGA_HSYNC", "input", "L", 35.56),
        ("VGA_VSYNC", "input", "L", 40.64),
        ("AUDIO_OUT", "input", "L", 45.72),
    ]

    p1 = b.add_sheet_block("Power_USB", *SHEET_META["Power_USB"], 35.56, 45.72, 66.04, 38.1, s1_pins)
    p2 = b.add_sheet_block("ESP32_SD_PS2", *SHEET_META["ESP32_SD_PS2"], 139.7, 45.72, 76.2, 55.88, s2_pins)
    p3 = b.add_sheet_block("Video_Audio_HDMI", *SHEET_META["Video_Audio_HDMI"], 254.0, 45.72, 76.2, 55.88, s3_pins)

    for net in ("UART_RXD0", "UART_TXD0", "ESP_EN", "ESP_IO0"):
        b.add_wire(p1[net][0], p1[net][1], p2[net][0], p2[net][1])

    for net in ("VGA_R0", "VGA_R1", "VGA_G0", "VGA_G1", "VGA_B0", "VGA_B1", "VGA_HSYNC", "VGA_VSYNC", "AUDIO_OUT"):
        b.add_wire(p2[net][0], p2[net][1], p3[net][0], p3[net][1])

    return b


def main() -> None:
    lib_idx = SymbolLibraryIndex()
    builders = [
        (PROJ_DIR / "ESP32-HDMI32.kicad_sch", build_root(lib_idx)),
        (PROJ_DIR / "Power_USB.kicad_sch", build_power_usb(lib_idx)),
        (PROJ_DIR / "ESP32_SD_PS2.kicad_sch", build_esp32_sd_ps2(lib_idx)),
        (PROJ_DIR / "Video_Audio_HDMI.kicad_sch", build_video_audio_hdmi(lib_idx)),
    ]
    for path, builder in builders:
        path.write_text(builder.render(), encoding="utf-8")
        print(f"Generated {path.name}")


if __name__ == "__main__":
    main()

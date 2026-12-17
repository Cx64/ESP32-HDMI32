import re
from pathlib import Path


def parse_sexp(text: str):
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
                    buf.append(text[j + 1])
                    j += 2
                elif ch == '"':
                    break
                else:
                    buf.append(ch)
                    j += 1
            tokens.append(("STR", "".join(buf)))
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in ("(", ")"):
                j += 1
            tokens.append(("ATOM", text[i:j]))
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
            idx += 1  # consume ')'
            return lst
        elif tok == ")":
            idx += 1
            return None
        else:
            idx += 1
            return tok[1]

    exprs = []
    while idx < tlen:
        exprs.append(read_expr())
    return exprs


def natural_key(s: str):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", str(s))]


def collect_pins(sym_node, unit_name=""):
    pins = []
    for item in sym_node:
        if not isinstance(item, list) or not item:
            continue
        tag = item[0]
        if tag == "pin":
            elec_type = item[1] if len(item) > 1 else ""
            # item[2] is graphic style (e.g. line)
            at = None
            length = None
            name = ""
            number = ""
            for sub in item[2:]:
                if not isinstance(sub, list) or not sub:
                    continue
                if sub[0] == "at":
                    at = (sub[1], sub[2], sub[3] if len(sub) > 3 else "0")
                elif sub[0] == "length":
                    length = sub[1]
                elif sub[0] == "name":
                    name = sub[1]
                elif sub[0] == "number":
                    number = sub[1]
            pins.append((number, name, elec_type, at, length, unit_name))
        elif tag == "symbol":
            sub_name = item[1] if len(item) > 1 else ""
            pins.extend(collect_pins(item[2:], sub_name))
    return pins


def inspect_sym_lib(sym_path: Path):
    text = sym_path.read_text(encoding="utf-8")
    tree = parse_sexp(text)
    root = tree[0]
    print(f"=== Symbol Library: {sym_path} ===")
    for item in root:
        if not isinstance(item, list) or not item or item[0] != "symbol":
            continue
        sym_name = item[1]
        props = {}
        for sub in item[2:]:
            if isinstance(sub, list) and len(sub) >= 3 and sub[0] == "property":
                props[sub[1]] = sub[2]
        pins = collect_pins(item[2:])
        pins_sorted = sorted(pins, key=lambda p: (natural_key(p[0]), p[1]))
        print(f"\nSYMBOL: {sym_name}")
        for k in ("Footprint", "Datasheet", "LCSC Part", "LCSC", "Manufacturer Part", "Manufacturer", "Description"):
            if k in props and props[k]:
                print(f"  {k}: {props[k]}")
        print(f"  Pin count: {len(pins_sorted)}")
        for num, name, etype, at, length, _ in pins_sorted:
            at_str = f"({at[0]}, {at[1]}, {at[2]}, {length})" if at else f"(?, ?, ?, {length})"
            print(f"    {num:<6} | {name:<24} | {etype:<16} | {at_str}")


def inspect_footprints(pretty_dir: Path):
    print(f"\n=== Footprint Library: {pretty_dir} ===")
    for mod_file in sorted(pretty_dir.glob("*.kicad_mod")):
        tree = parse_sexp(mod_file.read_text(encoding="utf-8"))
        root = tree[0]
        pads = []
        for item in root:
            if isinstance(item, list) and item and item[0] == "pad":
                pad_num = item[1]
                pad_type = item[2] if len(item) > 2 else ""
                pads.append((pad_num, pad_type))
        unique_nums = sorted({p[0] for p in pads}, key=natural_key)
        print(f"\nFOOTPRINT: {mod_file.stem}")
        print(f"  Total pad primitives: {len(pads)}, Unique pad numbers ({len(unique_nums)}): {unique_nums}")


if __name__ == "__main__":
    proj = Path(__file__).resolve().parent.parent
    inspect_sym_lib(proj / "libs" / "v1_hdmi.kicad_sym")
    inspect_footprints(proj / "libs" / "v1_hdmi.pretty")

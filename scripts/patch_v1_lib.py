import re
import subprocess
import os
from pathlib import Path

RAILS = ["+5V_SYS", "+5V_HDMI", "+3V3_DIG", "+3V3_ANA", "+1V8_ANA"]


def make_power_symbol(rail: str) -> str:
    return f"""\t(symbol "{rail}"
\t\t(power global)
\t\t(pin_numbers
\t\t\t(hide yes)
\t\t)
\t\t(pin_names
\t\t\t(offset 0)
\t\t\t(hide yes)
\t\t)
\t\t(exclude_from_sim no)
\t\t(in_bom yes)
\t\t(on_board yes)
\t\t(in_pos_files yes)
\t\t(duplicate_pin_numbers_are_jumpers no)
\t\t(property "Reference" "#PWR"
\t\t\t(at 0 -3.81 0)
\t\t\t(show_name no)
\t\t\t(do_not_autoplace no)
\t\t\t(hide yes)
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(property "Value" "{rail}"
\t\t\t(at 0 3.556 0)
\t\t\t(show_name no)
\t\t\t(do_not_autoplace no)
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(property "Footprint" ""
\t\t\t(at 0 0 0)
\t\t\t(show_name no)
\t\t\t(do_not_autoplace no)
\t\t\t(hide yes)
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(property "Datasheet" ""
\t\t\t(at 0 0 0)
\t\t\t(show_name no)
\t\t\t(do_not_autoplace no)
\t\t\t(hide yes)
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(property "Description" "Power symbol creates a global label with name \\"{rail}\\""
\t\t\t(at 0 0 0)
\t\t\t(show_name no)
\t\t\t(do_not_autoplace no)
\t\t\t(hide yes)
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(property "ki_keywords" "global power"
\t\t\t(at 0 0 0)
\t\t\t(show_name no)
\t\t\t(do_not_autoplace no)
\t\t\t(hide yes)
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(symbol "{rail}_0_1"
\t\t\t(polyline
\t\t\t\t(pts
\t\t\t\t\t(xy -0.762 1.27) (xy 0 2.54)
\t\t\t\t)
\t\t\t\t(stroke
\t\t\t\t\t(width 0)
\t\t\t\t\t(type default)
\t\t\t\t)
\t\t\t\t(fill
\t\t\t\t\t(type none)
\t\t\t\t)
\t\t\t)
\t\t\t(polyline
\t\t\t\t(pts
\t\t\t\t\t(xy 0 2.54) (xy 0.762 1.27)
\t\t\t\t)
\t\t\t\t(stroke
\t\t\t\t\t(width 0)
\t\t\t\t\t(type default)
\t\t\t\t)
\t\t\t\t(fill
\t\t\t\t\t(type none)
\t\t\t\t)
\t\t\t)
\t\t\t(polyline
\t\t\t\t(pts
\t\t\t\t\t(xy 0 0) (xy 0 2.54)
\t\t\t\t)
\t\t\t\t(stroke
\t\t\t\t\t(width 0)
\t\t\t\t\t(type default)
\t\t\t\t)
\t\t\t\t(fill
\t\t\t\t\t(type none)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(symbol "{rail}_1_1"
\t\t\t(pin power_in line
\t\t\t\t(at 0 0 90)
\t\t\t\t(length 0)
\t\t\t\t(name ""
\t\t\t\t\t(effects
\t\t\t\t\t\t(font
\t\t\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t\t\t)
\t\t\t\t\t)
\t\t\t\t)
\t\t\t\t(number "1"
\t\t\t\t\t(effects
\t\t\t\t\t\t(font
\t\t\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t\t\t)
\t\t\t\t\t)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(embedded_fonts no)
\t)"""


def remove_symbol_block(text: str, name: str) -> str:
    # Match top-level (symbol "<name>" ... matching paren)
    pat = re.compile(rf'^[ \t]*\(symbol "{re.escape(name)}"', re.MULTILINE)
    while True:
        m = pat.search(text)
        if not m:
            break
        start = m.start()
        depth = 0
        i = m.start()
        in_str = False
        while i < len(text):
            ch = text[i]
            if ch == '"' and (i == 0 or text[i - 1] != '\\'):
                in_str = not in_str
            elif not in_str:
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        if end < len(text) and text[end] == '\n':
                            end += 1
                        text = text[:start] + text[end:]
                        break
            i += 1
    return text


def patch_symbol_inputs_to_passive(text: str, sym_names: tuple[str, ...]) -> str:
    for sym_name in sym_names:
        m = re.search(rf'^[ \t]*\(symbol "{re.escape(sym_name)}"', text, re.MULTILINE)
        if not m:
            raise RuntimeError(f"{sym_name} symbol not found in library")
        start = m.start()
        depth = 0
        i = start
        in_str = False
        end = start
        while i < len(text):
            ch = text[i]
            if ch == '"' and (i == 0 or text[i - 1] != '\\'):
                in_str = not in_str
            elif not in_str:
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
            i += 1
        block = text[start:end]
        text = text[:start] + block.replace("(pin input line", "(pin passive line") + text[end:]
    return text


def main() -> None:
    sym_path = Path("/home/user/Projects/ESP32-HDMI32/libs/v1_hdmi.kicad_sym")
    env = os.environ.copy()
    env["XDG_CONFIG_HOME"] = "/tmp/kc"
    env["XDG_DATA_HOME"] = "/tmp/kd"
    Path("/tmp/kc").mkdir(parents=True, exist_ok=True)
    Path("/tmp/kd").mkdir(parents=True, exist_ok=True)

    # First upgrade so newly added easyeda2kicad symbols are in KiCad 10 format
    subprocess.run(["kicad-cli", "sym", "upgrade", "--force", str(sym_path)], check=True, env=env)

    text = sym_path.read_text(encoding="utf-8")
    text = text.replace("(pin unspecified line", "(pin passive line")
    text = patch_symbol_inputs_to_passive(text, ("TF-15×15", "AF180QT1.0", "USBLC6-2SC6"))
    for rail in RAILS + ["+5V_PS2"]:
        text = remove_symbol_block(text, rail)

    last_paren = text.rfind(")")
    power_blocks = "\n".join(make_power_symbol(r) for r in RAILS) + "\n"
    text = text[:last_paren] + power_blocks + text[last_paren:]
    sym_path.write_text(text, encoding="utf-8")

    # Run kicad-cli sym upgrade again as syntax validation
    subprocess.run(["kicad-cli", "sym", "upgrade", "--force", str(sym_path)], check=True, env=env)
    print("Patched and validated libs/v1_hdmi.kicad_sym successfully.")

    patch_footprints(Path("/home/user/Projects/ESP32-HDMI32/libs/v1_hdmi.pretty"))


def patch_footprints(pretty_dir: Path) -> None:
    # 1. USB-C_SMD-TYPE-C-31-M-12_1
    usbc = pretty_dir / "USB-C_SMD-TYPE-C-31-M-12_1.kicad_mod"
    txt = usbc.read_text(encoding="utf-8")
    txt = txt.replace("\t(attr smd)", "\t(attr through_hole)")
    txt = txt.replace(
        '(pad "" thru_hole circle (at -2.90 -1.21) (size 0.60 0.60) (drill 0.60) (layers *.Cu *.Mask))',
        '(pad "" np_thru_hole circle (at -2.90 -1.21) (size 0.60 0.60) (drill 0.60) (layers *.Cu *.Mask))',
    )
    txt = txt.replace(
        '(pad "" thru_hole circle (at 2.90 -1.21) (size 0.60 0.60) (drill 0.60) (layers *.Cu *.Mask))',
        '(pad "" np_thru_hole circle (at 2.90 -1.21) (size 0.60 0.60) (drill 0.60) (layers *.Cu *.Mask))',
    )
    for pname, xcoord in [("A1B12", "-3.20"), ("B1A12", "3.20"), ("B4A9", "2.40"), ("A4B9", "-2.40")]:
        txt = re.sub(
            rf'\t\(pad {pname} smd custom \(at {re.escape(xcoord)} -2\.47 0\.00\).*?\n\t\)\n',
            f'\t(pad {pname} smd rect (at {xcoord} -2.47 0.00) (size 0.600 1.300) (layers F.Cu F.Paste F.Mask))\n',
            txt,
            flags=re.DOTALL,
        )
    usbc.write_text(txt, encoding="utf-8")

    # 2. TF-SMD_TF-15-15 (MicroSD): alignment pegs -> np_thru_hole
    tf = pretty_dir / "TF-SMD_TF-15-15.kicad_mod"
    txt = tf.read_text(encoding="utf-8")
    txt = txt.replace(
        '(pad "" thru_hole circle (at 5.60 4.75) (size 1.10 1.10) (drill 1.10) (layers *.Cu *.Mask))',
        '(pad "" np_thru_hole circle (at 5.60 4.75) (size 1.10 1.10) (drill 1.10) (layers *.Cu *.Mask))',
    )
    txt = txt.replace(
        '(pad "" thru_hole circle (at 5.60 -3.25) (size 1.10 1.10) (drill 1.10) (layers *.Cu *.Mask))',
        '(pad "" np_thru_hole circle (at 5.60 -3.25) (size 1.10 1.10) (drill 1.10) (layers *.Cu *.Mask))',
    )
    tf.write_text(txt, encoding="utf-8")

    # 3. HDMI-SMD_19P-P0.50-H-F: mixed SMD+PTH tabs -> attr through_hole for KiCad DRC
    hdmi = pretty_dir / "HDMI-SMD_19P-P0.50-H-F.kicad_mod"
    txt = hdmi.read_text(encoding="utf-8")
    txt = txt.replace("\t(attr smd)", "\t(attr through_hole)")
    hdmi.write_text(txt, encoding="utf-8")

    # 4. USB-A-SMD_AF180QT1.0: pure SMD connector + 2 NPTH plastic alignment pegs
    usba = pretty_dir / "USB-A-SMD_AF180QT1.0.kicad_mod"
    txt = usba.read_text(encoding="utf-8")
    txt = txt.replace(
        '(pad "" thru_hole circle (at -2.50 3.05) (size 1.30 1.30) (drill 1.30) (layers *.Cu *.Mask))',
        '(pad "" np_thru_hole circle (at -2.50 3.05) (size 1.30 1.30) (drill 1.30) (layers *.Cu *.Mask))',
    )
    txt = txt.replace(
        '(pad "" thru_hole circle (at 2.50 3.05) (size 1.30 1.30) (drill 1.30) (layers *.Cu *.Mask))',
        '(pad "" np_thru_hole circle (at 2.50 3.05) (size 1.30 1.30) (drill 1.30) (layers *.Cu *.Mask))',
    )
    usba.write_text(txt, encoding="utf-8")
    print("Patched footprints in libs/v1_hdmi.pretty successfully.")


if __name__ == "__main__":
    main()

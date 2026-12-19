# ESP32-HDMI32 (V2.0)

Custom 4-layer **KiCad 10** PCB that is **100% binary- and pinout-compatible** with the **LilyGO TTGO VGA32 v1.4** and **FabGL / FabGL2** (including `esp32-c64-fabgl2`). It integrates native **HDMI** video and audio output (`MacroSilicon MS9288C`), **Dual USB-A Host** (`WCH CH559L` running **HIDman**), a **push-push MicroSD** slot, and **USB-C** power/UART — engineered for **100% single-sided top SMD (`F.Cu`)** assembly on JLCPCB.

## PCB / PCBA Preview

![ESP32-HDMI32 V2.0 — Assembled PCBA Preview](docs/images/ESP32-HDMI32_PCBA_top.jpg)

![ESP32-HDMI32 V2.0 — 3D Bare PCB Preview](docs/images/ESP32-HDMI32_PCB_bare_3D.png)

---

## Key Features

- **MCU:** `ESP32-WROVER-E-N8R8` (8 MB Flash, 8 MB PSRAM) with a copper-free keep-out zone across all 4 layers beneath the PCB antenna.
- **Native HDMI Video & Audio:**
  - 2-bit-per-channel resistive RGB DAC (`390 Ω` MSB / `820 Ω` LSB / `75 Ω` termination, `0.700 Vpp` verified with `ngspice`) + RC low-pass audio filter on `GPIO25` → **`MacroSilicon MS9288C`** bridge (standalone mode with `24.576 MHz` crystal).
  - `2× ESD0524P` ESD protection arrays and `100 Ω` differential TMDS pairs routed on `F.Cu` (`0.000 mm` intra-pair skew, `0` vias).
- **Dual USB-A Host (`WCH CH559L` — `HIDman-mini` firmware):**
  - Hardware bridge from **2 SMD USB-A Host ports** (`AF180QT1.0`, LCSC `C404963`) to the ESP32 PS/2 interface.
  - Dedicated **`2× SY6280AAC`** current-limiting switches (`U7`, `U8`, LCSC `C55136`) with `ISET = 12 kΩ` (`~567 mA` per port), `100 µF 10 V (1206)` bulk + `100 nF` bypass capacitors on each `VBUS`, and `10 kΩ` pull-ups (`R46`, `R47`) on `EN` to `+5V_SYS`.
  - `2× USBLC6-2SC6` (`C7519`) ESD protection arrays placed right behind each connector.
  - ESP32 interface uses **`1 kΩ`** series protection resistors (`R42–R45`, Basic `C21190`) and **`10 kΩ`** pull-ups (`R12–R15`, Basic `C25804`) tied exclusively to **`+3V3_DIG`** (zero `+5V_SYS` pull-ups).
  - `P5.7/RST` (`U6:3`) is left floating (`NC`), relying on the internal POR monitoring `V33` (decoupled with `C49 = 100 nF`) and the internal pull-down.
- **USB-C Power, Auto-Reset UART & MicroSD:**
  - 16-pin USB-C connector (independent `5.1 kΩ` pull-downs on `CC1`/`CC2`), `1.5 A` resettable polyfuse, and `SS34` Schottky diode.
  - `3.3 V` `CH340K` USB-UART bridge with `EN`/`IO0` auto-reset (`2× SS8050`).
  - `AMS1117-3.3` and `AMS1117-1.8` regulators with dedicated ferrite-isolated `+3V3_ANA` and `+1V8_ANA` rails.
  - *Push-push* MicroSD card slot with **no pull-up on `GPIO12`** (`MOSI` strapping pin).
- **JLCPCB DFM / PCBA Optimization:**
  - **`90 × 65 mm`** outline, 4-layer **`JLC04161H-7628`** stackup (`1.6 mm` thickness, continuous `GND` plane on `In1.Cu`).
  - **`125` SMD parts** on the top side only (`F.Cu`), **`0` parts** on the bottom side (`B.Cu`). The only through-hole footprint is `J6` (`J_CH559_PROG`), marked **`DNP`** (excluded from PCBA BOM and CPL).

---

## `ESP32-WROVER-E` GPIO Pinout (1:1 TTGO VGA32 v1.4 / FabGL2)

| Function | Signal | ESP32 GPIO | Destination / Notes |
| :--- | :--- | :---: | :--- |
| **Red Video (2-bit)** | `R0` (LSB) / `R1` (MSB) | `GPIO21` / `GPIO22` | Resistive DAC network → `MS9288C` (`RIN`) |
| **Green Video (2-bit)** | `G0` (LSB) / `G1` (MSB) | `GPIO18` / `GPIO19` | Resistive DAC network → `MS9288C` (`GIN`) |
| **Blue Video (2-bit)** | `B0` (LSB) / `B1` (MSB) | `GPIO4` / `GPIO5` | Resistive DAC network → `MS9288C` (`BIN`) |
| **Sync** | `HSYNC` / `VSYNC` | `GPIO23` / `GPIO15` | `100 Ω` series → `MS9288C` (`HSYNC` / `VSYNC`) |
| **Audio (SID / DAC1)** | `AUDIO_OUT` | `GPIO25` | RC low-pass filter + AC coupling → `MS9288C` (`AIN_L` + `AIN_R`) |
| **PS/2 Keyboard (3.3 V)** | `KB_CLK` / `KB_DATA` | `GPIO33` / `GPIO32` | `CH559L` (`P0.5` / `P0.3`) via `1 kΩ` (`R42`/`R43`) + `10 kΩ` pull-up to `+3V3_DIG` |
| **PS/2 Mouse (3.3 V)** | `MS_CLK` / `MS_DATA` | `GPIO26` / `GPIO27` | `CH559L` (`P3.7` / `P4.3`) via `1 kΩ` (`R44`/`R45`) + `10 kΩ` pull-up to `+3V3_DIG` |
| **MicroSD (SPI)** | `MISO` / `MOSI` / `CLK` / `CS` | `GPIO2` / `GPIO12` / `GPIO14` / `GPIO13` | *Push-push* MicroSD slot. **No pull-up on `GPIO12`** |
| **UART / Flash** | `TXD0` / `RXD0` / `EN` / `IO0` | `GPIO1` / `GPIO3` / `EN` / `GPIO0` | `CH340K` + auto-reset circuit (`2× SS8050` + `10 kΩ`) |

---

## Initial `CH559L` Flashing (`HIDman` Firmware)

To flash the open-source **`HIDman-mini` (`OSC_INTERNAL`)** firmware from [rasteri/HIDman](https://github.com/rasteri/HIDman) using `ch55xtool`, use the dedicated **`J6` (`J_CH559_PROG`, `2.54 mm` pitch, `DNP`)** header:

| `J6` Pin | Signal | Notes |
| :---: | :--- | :--- |
| **1** | `USB0_DP` | Tapped in parallel between `U6:31` and `D5` |
| **2** | `USB0_DM` | Tapped in parallel between `U6:32` and `D5` |
| **3** | `GND` | Common ground *(no `VBUS` pin — prevents `+5V` contention with `U7`)* |

**ISP Flashing Procedure:**
1. Power the board through the main USB-C port (`J1`).
2. Connect only `D+`, `D-`, and `GND` from a PC USB cable to pins `1`, `2`, and `3` of `J6` (**do not** connect PC `+5V`).
3. Hold the **`SW3` (`CH559 BOOT`)** button to enter the `CH559L` USB ISP bootloader (`P4.6` pulled up to `CH559_V33` via `10 kΩ`).
4. Flash the firmware with `ch55xtool`.

---

## JLCPCB Production Files & Documentation

- **Schematics (PDF):** [output/ESP32-HDMI32_schematics.pdf](output/ESP32-HDMI32_schematics.pdf)
- **Gerbers + Drill ZIP (4-layer `JLC04161H-7628`):** [output/jlcpcb/ESP32-HDMI32_gerbers.zip](output/jlcpcb/ESP32-HDMI32_gerbers.zip)
- **JLCPCB PCBA BOM:** [output/jlcpcb/ESP32-HDMI32_BOM_JLCPCB.csv](output/jlcpcb/ESP32-HDMI32_BOM_JLCPCB.csv)
- **Pick & Place (CPL):** [output/jlcpcb/ESP32-HDMI32_CPL.csv](output/jlcpcb/ESP32-HDMI32_CPL.csv)
- **Full Project Context & LCSC Part Numbers:** [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)

---

## Automated Verification & Analog Simulation

- **Schematic & PCB Verification Suite (`ERC`, Netlist/BOM, `DRC`):**
  ```bash
  ./verify_pcb.sh
  ```
  Runs `kicad-cli sch erc --format json` (`0` violations), Python netlist/BOM assertions ([scripts/verify_netlist.py](scripts/verify_netlist.py)), and `kicad-cli pcb drc --format json` (`0` violations, `0` unconnected items).

- **RGB DAC & Audio Filter Analog Simulation (`ngspice`):**
  ```bash
  python3 scripts/simulate_analog.py
  ```
  Verifies the RGB output swing (`0.700 Vpp`) and RC audio filter response via `ngspice -b` ([output/spice_simulation_report.txt](output/spice_simulation_report.txt)).

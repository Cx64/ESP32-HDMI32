# Project Context: ESP32-HDMI32 (V2 — Essential HDMI + Dual USB-A Host, 100% SMD)

## 1. Project Goal
Design a custom **KiCad** PCB that is **100% binary- and pinout-compatible** with the **LilyGO TTGO VGA32 v1.4** and **FabGL2** (including the `esp32-c64-fabgl2` emulator), replacing the VGA connector and 3.5 mm audio jack with an onboard native **HDMI** output (`MS9288C`), **USB-C** power/UART, a *push-push* **MicroSD** slot, and **2 USB-A Host ports** managed by a **`WCH CH559L`** hardware co-processor running the open-source **HIDman** firmware (`HIDman-mini`, `OSC_INTERNAL`) wired directly to the ESP32 3.3 V PS/2 GPIOs.

## 2. Manufacturing & Cost Constraints (JLCPCB)
- **Target prototype batch:** **5 fabricated PCBs**, **2 assembled boards** targeting **JLCPCB Economic PCBA** (retaining `ESP32-WROVER-E-N8R8` `C2973667` to keep prototype costs down; on JLCPCB this module requires *Standard Only* for automated assembly, or it can be unchecked in the BOM table to remain on *Economic PCBA* and hand-soldered).
- **Assembly:** **100% single-sided SMD (`F.Cu`)** for automated PCBA (both Mini-DIN connectors and 5 V level shifters removed; the only through-hole footprint is `J6` `J_CH559_PROG`, marked **`DNP`** — unpopulated by JLCPCB, optional for initial ISP flashing).
- **PCB Stackup:** Standard JLCPCB 4-layer **`JLC04161H-7628`** (`1.6 mm` thickness, `1 oz` outer copper), board size `<= 100 × 100 mm` (`90 × 65 mm`).
- **BOM Optimization:** LCSC **Basic** parts for all passives (`12 kΩ` `C22790`, `10 kΩ` `C25804`, `1 kΩ` `C21190`, `100 Ω`, `100 nF`, `10 µF`, etc.), `AMS1117-3.3` regulator, `SS34`/`SS14` diodes, `SS8050` transistors, `TS-1187A-B-A-B` tactile switches (`3×`); single LCSC part number `C404963` shared across both SMD USB-A ports; `J6` (`J_CH559_PROG`) marked `DNP`.

---

## 3. `ESP32-WROVER-E` Pin Mapping (1:1 with TTGO VGA32 v1.4)
**Hard constraint:** Do not change any GPIO assignment, preserving drop-in compatibility with all existing FabGL2 firmware binaries.

| Function | Signal | ESP32 GPIO | Destination / Notes |
| :--- | :--- | :---: | :--- |
| **Red Video (2-bit)** | `R0` (LSB) / `R1` (MSB) | `GPIO21` / `GPIO22` | Resistive DAC network → `MS9288C` (`RIN`) |
| **Green Video (2-bit)** | `G0` (LSB) / `G1` (MSB) | `GPIO18` / `GPIO19` | Resistive DAC network → `MS9288C` (`GIN`) |
| **Blue Video (2-bit)** | `B0` (LSB) / `B1` (MSB) | `GPIO4` / `GPIO5` | Resistive DAC network → `MS9288C` (`BIN`) |
| **Sync** | `HSYNC` / `VSYNC` | `GPIO23` / `GPIO15` | `100 Ω` series → `MS9288C` (`HSYNC` / `VSYNC`) |
| **Audio (SID / DAC1)** | `AUDIO_OUT` | `GPIO25` | RC low-pass filter + AC coupling → `MS9288C` (`AIN_L` + `AIN_R`) |
| **PS/2 Keyboard (3.3 V)** | `KB_CLK` / `KB_DATA` | `GPIO33` / `GPIO32` | Direct open-drain `CH559L` (`P0.5` / `P0.3`) via `1 kΩ` (`C21190`) + `10 kΩ` pull-up to `+3V3_DIG` |
| **PS/2 Mouse (3.3 V)** | `MS_CLK` / `MS_DATA` | `GPIO26` / `GPIO27` | Direct open-drain `CH559L` (`P3.7` / `P4.3`) via `1 kΩ` (`C21190`) + `10 kΩ` pull-up to `+3V3_DIG` |
| **MicroSD (SPI)** | `MISO` / `MOSI` / `CLK` / `CS` | `GPIO2` / `GPIO12` / `GPIO14` / `GPIO13` | *Push-push* MicroSD slot. **NO pull-up on `GPIO12`** (strapping pin!) |
| **UART / Flash** | `TXD0` / `RXD0` / `EN` / `IO0` | `GPIO1` / `GPIO3` / `EN` / `GPIO0` | `CH340K` + auto-reset circuit (`2×` NPN + `10 kΩ`) |

---

## 4. Circuit Block Specifications

### A. Power Supply & USB-C
- **USB-C Connector (16-pin):** `CC1` → `5.1 kΩ` → `GND`; `CC2` → `5.1 kΩ` → `GND`.
- **VBUS Protection:** `1.5 A` resettable polyfuse + Schottky diode (`SS34`) feeding `+5V_SYS`.
- **Voltage Rails:**
  - `+5V_SYS` → `AMS1117-3.3` (`10 µF` + `100 nF` in/out) → `+3V3_DIG` (ESP32, MicroSD, pull-ups).
  - `+3V3_DIG` → Ferrite Bead (`600 Ω @ 100 MHz`) → `+3V3_ANA` (`MS9288C`).
  - `+3V3_DIG` → `AMS1117-1.8` → `+1V8` → Ferrite Bead → `+1V8_ANA` (`MS9288C`).
  - `+5V_SYS` → Schottky diode (`SS14`) → HDMI Pin 18 (`+5V_HDMI`).
- **USB-UART & Auto-Reset:** `CH340K` on USB-C `D+`/`D-` + `2× SS8050` transistors + `RESET` (`SW1`) and `BOOT` (`SW2`) buttons.

### B. MicroSD & Dual USB-A Host (`CH559L` HIDman — 100% SMD)
- **MicroSD *push-push*:** `10 kΩ` pull-ups to `+3V3_DIG` on `MISO`, `CLK`, and `CS`. **Leave `GPIO12` (`MOSI`) without a pull-up.**
- **`WCH CH559L` Controller (LQFP-48, `HIDman-mini` `OSC_INTERNAL` firmware):**
  - **Power & Reset:** `VIN5` (pin 41) → `+5V_SYS` with `10 µF` + `100 nF` to `GND`; `VDD33` (pin 42, internal 3.3 V regulator `CH559_V33`) decoupled with `100 nF` (`C49`) to `GND`; `GND/VSS` (pin 18) → `GND`; `P5.7/RST` (pin 3, active-HIGH with internal pull-down and integrated POR on `V33`) left **floating (`NC`)**.
  - **3.3 V Open-Drain PS/2 Interface to ESP32:**
    - `U6:35` (`P0.5`) → `1 kΩ` (`R42`, `C21190`) → `KB_CLK_3V3` (`ESP32 GPIO33` + `10 kΩ` pull-up `R12` to `+3V3_DIG`).
    - `U6:37` (`P0.3`) → `1 kΩ` (`R43`, `C21190`) → `KB_DATA_3V3` (`ESP32 GPIO32` + `10 kΩ` pull-up `R13` to `+3V3_DIG`).
    - `U6:13` (`P3.7`) → `1 kΩ` (`R44`, `C21190`) → `MS_CLK_3V3` (`ESP32 GPIO26` + `10 kΩ` pull-up `R14` to `+3V3_DIG`).
    - `U6:14` (`P4.3`) → `1 kΩ` (`R45`, `C21190`) → `MS_DATA_3V3` (`ESP32 GPIO27` + `10 kΩ` pull-up `R15` to `+3V3_DIG`).
    - Zero pull-ups to `+5V_SYS`: pins operate toward `+3V3_DIG`, and the `1 kΩ` series resistors limit any worst-case 5 V push-pull clamp current to `1.4 mA` while keeping $V_{OL} = 0.30\,\text{V}$.
  - **Bootloader & Dedicated ISP Header (`SW3` `CH559_BOOT` + `J6` `J_CH559_PROG`):** `U6:16` (`P4.6/XI/SCS_`) is pulled up with `10 kΩ` (`R41`) to `CH559_V33` (pin 42, **not 5 V**) and connected to `GND` via SMD tactile switch `SW3` (`C318884`). Header `J6` (`J_CH559_PROG`, 3-pin `2.54 mm`, **`DNP`**) exposes only `1 = USB0_DP`, `2 = USB0_DM`, and `3 = GND` (no `VBUS`) between `U6` and `D5`, allowing `ch55xtool` flashing while powered from the main USB-C port without `+5V` contention with `U7`.
- **2× SMD USB-A Host Ports (`J3` USB0, `J4` USB1):**
  - Each port uses its own **`SY6280AAC`** current-limiting switch (`U7`, `U8`, SOT-23-5): `IN` tied to `+5V_SYS` (+ `10 µF` input cap), `EN` pulled up to `+5V_SYS` via `10 kΩ` (`R46`, `R47`, Basic `C25804`), `ISET` to `GND` via **`R = 12 kΩ`** (`I_LIM = 6800 / 12000 = 567 mA`), and `VBUS_USB0`/`VBUS_USB1` output decoupled with a **`100 µF` 10 V (1206)** bulk cap + **`100 nF`**.
  - Dedicated **`USBLC6-2SC6`** ESD protection (`D5`, `D6`, SOT-23-6) right behind each connector on `USB0_DP/DM` (`U6:31`/`U6:32`) and `USB1_DP/DM` (`U6:29`/`U6:30`).

### C. Video/Audio DAC → `MS9288C` → HDMI
- **RGB DAC Network (identical for R, G, B):** `MSB` → `390 Ω` (1%), `LSB` → `820 Ω` (1%), `75 Ω` (1%) termination to `GND` + `100 nF` AC coupling into `RIN`/`GIN`/`BIN` (`0.700 Vpp` verified with `ngspice`).
- **SID Audio Filter (`GPIO25`):** `GPIO25` → `1 kΩ` → (`10 nF` to `GND`) → `1 µF` into `AIN_L` and `AIN_R`.
- **`MS9288C` Support (QFN-48):** Standalone mode, `24.576 MHz` crystal, `SWREF` `1 kΩ`, `VREF` `100 nF`, 3×3 exposed pad thermal vias, 4 TMDS pairs + `2× ESD0524P` → `HDMI-001`.

---

## 5. Key BOM & LCSC Part Numbers (`libs/v1_hdmi` Library)
Imported via `scripts/import_lcsc.py` (`easyeda2kicad` using `lceda.cn` mirror, `--full --project-relative --output=./libs/v1_hdmi`):

| Component | Function | LCSC ID | JLCPCB Category |
| :--- | :--- | :---: | :---: |
| `ESP32-WROVER-E-N8R8` | MCU 8 MB Flash / 8 MB PSRAM | `C2973667` | Extended *(Standard Only)* |
| `MacroSilicon MS9288C` | VGA+Audio → HDMI bridge (QFN-48) | `C2914316` | Extended |
| `WCH CH559L` | Dual USB Host → PS/2 bridge (LQFP-48, HIDman) | `C150548` | Extended |
| `USB-A SMD Female` (2×, `AF180QT1.0`) | USB Host ports 0 (`FLASH`) and 1 | `C404963` | Extended *(single PN × 2)* |
| `SY6280AAC` (2×, SOT-23-5) | VBUS limiters ~567 mA (`ISET = 12 kΩ`) | `C55136` | Extended *(single PN × 2)* |
| `USBLC6-2SC6` (2×, SOT-23-6L) | USB-A ESD protection | `C7519` | Extended / Preferred |
| `USB-C 16-pin SMD` (`TYPE-C-31-M-12`) | Power + UART | `C165948` | Extended |
| `WCH CH340K` | USB-UART bridge | `C968586` | Extended |
| `MicroSD Push-Push SMD` (`TF-15x15`) | Push-push SD card slot | `C111196` | Extended |
| `HDMI Type-A 19-pin SMD` (`HDMI-001`) | Video/audio output connector | `C138388` | Extended |
| `ESD0524P` (2×) | HDMI TMDS ESD protection | `C840786` | Extended |
| `24.576 MHz Crystal` (`X322524576MOB4SC`, 12 pF) | MS9288C clock | `C70568` | Extended |
| `AMS1117-1.8` | 1.8 V regulator for MS9288C core | `C347220` | Extended |
| `1.5 A Polyfuse` (`1206`) | USB-C VBUS protection | `C20802` | Extended |
| `100 µF 10 V 1206` (2×, `GRM31CR61A107ME05L`) | USB-A VBUS bulk output caps | `C312983` | Extended |
| `3× SMD Tactile Switch` (`TS-1187A-B-A-B`) | ESP32 `RESET`, `BOOT`, `CH559_BOOT` | `C318884` | Basic |
| `12 kΩ 0603` (2×) | `SY6280AAC` current limit (~567 mA) | `C22790` | Basic |
| `AMS1117-3.3` / `SS34` / `SS14` / `SS8050` / `0603`–`0805` Passives | Power, auto-reset, DAC, filter, pull-ups | `C6186` / `C8678` / `C2480` / `C2150` / *LCSC Basic* | Basic |

---

## 6. KiCad Rules (DRC, Stackup & Layout)
- **Stackup (`JLC04161H-7628`):**
  - `F.Cu`: SMD components + high-speed traces (HDMI TMDS + USB `D+`/`D-`).
  - `In1.Cu`: Continuous, unbroken `GND` plane (no splits beneath TMDS pairs).
  - `In2.Cu`: Power planes/rails (`+3V3_DIG`, `+5V_SYS`, `VBUS_USB*`) and inner routing.
  - `B.Cu`: Low-speed signals (zero SMD components on `B.Cu`).
- **Minimum DRC Constraints:** Track width `>= 0.15 mm`, clearance `>= 0.15 mm`, vias `0.5 mm / 0.3 mm`.
- **`HDMI_DIFF` Net Class (`100 Ω` differential on `JLC04161H-7628`):** Width `0.16 mm`, gap `0.15 mm`, intra-pair length matching `< 0.15 mm`, `0` vias on TMDS pairs.
- **ESP32 Antenna:** Full 4-layer copper *keep-out zone* beneath and around the `U4` PCB antenna.
- **Verification:** Run `./verify_pcb.sh` (`erc.json`, `verify_netlist.py`, `drc.json`).

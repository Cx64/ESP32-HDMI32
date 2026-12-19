# Project Context: ESP32-HDMI32 (V2 — Cost-Optimized HDMI + Dual USB-A Host)

## 1. Project Goal
Design a custom **KiCad** PCB that is **100% binary- and pinout-compatible** with the **LilyGO TTGO VGA32 v1.4** and **FabGL2** (including the `esp32-c64-fabgl2` emulator), replacing the VGA connector and 3.5 mm audio jack with an onboard native **HDMI** output (`MS9288C`), **USB-C** power/UART, a *push-push* **MicroSD** slot, and **2 USB-A Host ports** managed by a **`WCH CH559L`** hardware co-processor running the open-source **HIDman** firmware (`HIDman-mini`, `OSC_INTERNAL`) wired directly to the ESP32 3.3 V PS/2 GPIOs.

## 2. Manufacturing & Cost Constraints (JLCPCB)
- **Target prototype batch:** **5 fabricated PCBs**, **2 turnkey assembled boards** on **JLCPCB Standard PCBA** (single-sided top SMD). `ESP32-WROVER-E-N8R8` (`C2973667`) and the mechanical anchor connectors (`J1–J5`) trigger *Standard Only* on JLCPCB, so the BOM has been aggressively consolidated to **33 unique BOM lines (23 Basic, only 10 Extended)** — cutting 5 Extended feeder lines (`C312983`, `C840786`, `C7519`, `C20802`, `C55136`) while preserving full turnkey factory assembly (`115` assembled top-side SMD parts, `0` bottom-side parts).
- **Assembly:** **100% single-sided SMD (`F.Cu`)** for automated PCBA; `J6` (`J_CH559_PROG` 3-pin header) and flow-through ESD protection footprints `D3–D6` (`ESD0524P`, `USBLC6-2SC6`) are marked **`DNP`** (unpopulated by JLCPCB, pads remain routed on PCB for optional manual population).
- **PCB Stackup:** Standard JLCPCB 4-layer **`JLC04161H-7628`** (`1.6 mm` thickness, `1 oz` outer copper), board size `<= 100 × 100 mm` (`90 × 65 mm`).
- **BOM Optimization:** LCSC **Basic** parts for all passives (`0 Ω 1206` `C17888`, `600 Ω @ 100 MHz 0805 500 mA` ferrite bead `C1017`, `22 µF 0805` `C45783`, `10 kΩ` `C25804`, `1 kΩ` `C21190`, `100 Ω`, `100 nF`, `10 µF`, etc.), `AMS1117-3.3` regulator, `SS34`/`SS14` diodes, `SS8050` transistors, and `TS-1187A-B-A-B` tactile switches (`3×`); single LCSC part number `C404963` shared across both SMD USB-A ports.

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
| **UART / Flash** | `TXD0` / `RXD0` / `EN` / `IO0` | `GPIO1` / `GPIO3` / `EN` / `GPIO0` | `CH340K` (`C18208922`) + auto-reset circuit (`2×` NPN + `10 kΩ`) |

---

## 4. Circuit Block Specifications

### A. Power Supply & USB-C
- **USB-C Connector (16-pin):** `CC1` → `5.1 kΩ` → `GND`; `CC2` → `5.1 kΩ` → `GND`.
- **VBUS Series Feed & Reverse Protection:** `R48` (`0 Ω 1206` Basic `C17888`; `1206` footprint also accepts an optional `1.5 A` resettable polyfuse) → Schottky diode (`SS34`) feeding `+5V_SYS`.
- **Voltage Rails:**
  - `+5V_SYS` → `AMS1117-3.3` (`10 µF` + `100 nF` in/out) → `+3V3_DIG` (ESP32, MicroSD, pull-ups).
  - `+3V3_DIG` → `FB1` (`600 Ω @ 100 MHz, 500 mA` `0805` Basic `C1017`) → `+3V3_ANA` (`MS9288C`).
  - `+3V3_DIG` → `AMS1117-1.8` → `+1V8` → `FB2` (`600 Ω @ 100 MHz, 500 mA` `0805` Basic `C1017`) → `+1V8_ANA` (`MS9288C`).
  - `+5V_SYS` → Schottky diode (`SS14`) → HDMI Pin 18 (`+5V_HDMI`).
- **USB-UART & Auto-Reset:** `CH340K` (`C18208922`) on USB-C `D+`/`D-` + `2× SS8050` transistors + `RESET` (`SW1`) and `BOOT` (`SW2`) buttons.

### B. MicroSD & Dual USB-A Host (`CH559L` HIDman)
- **MicroSD *push-push*:** `10 kΩ` pull-ups to `+3V3_DIG` on `MISO`, `CLK`, and `CS`. **Leave `GPIO12` (`MOSI`) without a pull-up.**
- **`WCH CH559L` Controller (LQFP-48, `HIDman-mini` `OSC_INTERNAL` firmware):**
  - **Power & Reset:** `VIN5` (pin 41) → `+5V_SYS` with `10 µF` + `100 nF` to `GND`; `VDD33` (pin 42, internal 3.3 V regulator `CH559_V33`) decoupled with `100 nF` (`C49`) to `GND`; `GND/VSS` (pin 18) → `GND`; `P5.7/RST` (pin 3, active-HIGH with internal pull-down and integrated POR on `V33`) left **floating (`NC`)**.
  - **3.3 V Open-Drain PS/2 Interface to ESP32:**
    - `U6:35` (`P0.5`) → `1 kΩ` (`R42`, `C21190`) → `KB_CLK_3V3` (`ESP32 GPIO33` + `10 kΩ` pull-up `R12` to `+3V3_DIG`).
    - `U6:37` (`P0.3`) → `1 kΩ` (`R43`, `C21190`) → `KB_DATA_3V3` (`ESP32 GPIO32` + `10 kΩ` pull-up `R13` to `+3V3_DIG`).
    - `U6:13` (`P3.7`) → `1 kΩ` (`R44`, `C21190`) → `MS_CLK_3V3` (`ESP32 GPIO26` + `10 kΩ` pull-up `R14` to `+3V3_DIG`).
    - `U6:14` (`P4.3`) → `1 kΩ` (`R45`, `C21190`) → `MS_DATA_3V3` (`ESP32 GPIO27` + `10 kΩ` pull-up `R15` to `+3V3_DIG`).
    - Zero pull-ups to `+5V_SYS`: pins operate toward `+3V3_DIG`, and the `1 kΩ` series resistors limit any worst-case 5 V push-pull clamp current to `1.4 mA` while keeping $V_{OL} = 0.30\,\text{V}$.
  - **Bootloader & Dedicated ISP Header (`SW3` `CH559_BOOT` + `J6` `J_CH559_PROG`):** `U6:16` (`P4.6/XI/SCS_`) is pulled up with `10 kΩ` (`R41`) to `CH559_V33` (pin 42, **not 5 V**) and connected to `GND` via SMD tactile switch `SW3` (`C318884`). Header `J6` (`J_CH559_PROG`, 3-pin `2.54 mm`, **`DNP`**) exposes only `1 = USB0_DP`, `2 = USB0_DM`, and `3 = GND` (no `VBUS`) between `U6` and `D5`, allowing `ch55xtool` flashing while powered from the main USB-C port without `+5V` contention.
- **2× SMD USB-A Host Ports (`J3` USB0, `J4` USB1):**
  - Each port is fed from `+5V_SYS` via a **`500 mA` `0805` Ferrite Bead** (`FB3`, `FB4`, `600 Ω @ 100 MHz`, Basic `C1017` — same part number as `FB1`/`FB2` for zero extra feeder fees) and decoupled with **`22 µF 0805` Basic** (`C52`, `C53`, `C45783`) + **`100 nF 0603` Basic** (`C54`, `C55`, `C14663`).
  - Flow-through **`USBLC6-2SC6`** ESD footprints (`D5`, `D6`, SOT-23-6) remain routed behind each connector on `USB0_DP/DM` (`U6:31`/`U6:32`) and `USB1_DP/DM` (`U6:29`/`U6:30`) and are marked **`DNP`** for prototype cost savings.

### C. Video/Audio DAC → `MS9288C` → HDMI
- **RGB DAC Network (identical for R, G, B):** `MSB` → `390 Ω` (1%), `LSB` → `820 Ω` (1%), `75 Ω` (1%) termination to `GND` + `100 nF` AC coupling into `RIN`/`GIN`/`BIN` (`0.700 Vpp` verified with `ngspice`).
- **SID Audio Filter (`GPIO25`):** `GPIO25` → `1 kΩ` → (`10 nF` to `GND`) → `1 µF` into `AIN_L` and `AIN_R`.
- **`MS9288C` Support (QFN-48):** Standalone mode, `24.576 MHz` crystal, `SWREF` `1 kΩ`, `VREF` `100 nF`, 3×3 exposed pad thermal vias, 4 TMDS pairs routed directly through `D3`/`D4` flow-through ESD footprints (`DNP`) → `HDMI-001`.

---

## 5. Key BOM & LCSC Part Numbers (`libs/v1_hdmi` Library)
Imported via `scripts/import_lcsc.py` (`easyeda2kicad` using `lceda.cn` mirror, `--full --project-relative --output=./libs/v1_hdmi`):

| Component | Function | LCSC ID | JLCPCB Category |
| :--- | :--- | :---: | :---: |
| `ESP32-WROVER-E-N8R8` | MCU 8 MB Flash / 8 MB PSRAM | `C2973667` | Extended *(Standard Only)* |
| `MacroSilicon MS9288C` | VGA+Audio → HDMI bridge (QFN-48) | `C2914316` | Extended |
| `WCH CH559L` | Dual USB Host → PS/2 bridge (LQFP-48, HIDman) | `C150548` | Extended |
| `USB-A SMD Female` (2×, `AF180QT1.0`) | USB Host ports 0 (`FLASH`) and 1 | `C404963` | Extended *(single PN × 2)* |
| `USB-C 16-pin SMD` (`TYPE-C-31-M-12`) | Power + UART | `C165948` | Extended |
| `WCH CH340K` | USB-UART bridge (kept populated) | `C18208922` | Extended |
| `MicroSD Push-Push SMD` (`TF-15x15`) | Push-push SD card slot | `C111196` | Extended |
| `HDMI Type-A 19-pin SMD` (`HDMI-001`) | Video/audio output connector | `C138388` | Extended |
| `24.576 MHz Crystal` (`X322524576MOB4SC`, 12 pF) | MS9288C clock | `C70568` | Extended |
| `AMS1117-1.8` | 1.8 V regulator for MS9288C core | `C347220` | Extended |
| `0 Ω 1206` (`R48`, `1206W4F0000T5E`) | USB-C VBUS jumper (optional `1.5 A` polyfuse footprint) | `C17888` | Basic |
| `4× Ferrite Bead 0805` (`FB1–FB4`, `600 Ω @ 100 MHz, 500 mA`) | `+3V3_ANA`, `+1V8_ANA`, `VBUS_USB0`, `VBUS_USB1` | `C1017` | Basic |
| `2× 22 µF 25 V 0805` (`C52`, `C53`) | USB-A VBUS bulk decoupling | `C45783` | Basic |
| `3× SMD Tactile Switch` (`TS-1187A-B-A-B`) | ESP32 `RESET`, `BOOT`, `CH559_BOOT` | `C318884` | Basic |
| `AMS1117-3.3` / `SS34` / `SS14` / `SS8050` / `0603`–`0805` Passives | Power, auto-reset, DAC, filter, pull-ups | `C6186` / `C8678` / `C2480` / `C2150` / *LCSC Basic* | Basic |
| `ESD0524P` (`D3`, `D4`) / `USBLC6-2SC6` (`D5`, `D6`) | Optional flow-through ESD protection | `C840786` / `C7519` | **`DNP`** *(excluded from PCBA)* |
| `J_CH559_PROG` (`J6`, 1×03 `2.54 mm`) | Optional ISP flashing header (`D+`/`D-`/`GND`) | — | **`DNP`** *(excluded from PCBA)* |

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

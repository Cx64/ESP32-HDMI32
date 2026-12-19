# ESP32-HDMI32 (V2.0)

*Custom 4-layer KiCad 10 PCB — 100% binary & pinout compatible with LilyGO TTGO VGA32 v1.4 / FabGL2, featuring native HDMI output (`MS9288C`), dual USB-A Host (`WCH CH559L` HIDman), push-push MicroSD, and USB-C.*

Scheda custom a 4 strati progettata in **KiCad 10**, compatibile al **100% a livello binario e pinout** con la **LilyGO TTGO VGA32 v1.4** e la libreria **FabGL / FabGL2** (incluso `esp32-c64-fabgl2`). Integra uscita **HDMI nativa** (`MS9288C`), **Dual USB-A Host** (`WCH CH559L` con firmware **HIDman**), slot **MicroSD *push-push*** e alimentazione/UART **USB-C**, ottimizzata per assemblaggio **100% SMD su lato singolo (`F.Cu`)** su JLCPCB.

## Anteprima PCB / PCBA

![ESP32-HDMI32 V2.0 — Anteprima PCBA Assemblata](docs/images/ESP32-HDMI32_PCBA_top.jpg)

![ESP32-HDMI32 V2.0 — Anteprima 3D PCB](docs/images/ESP32-HDMI32_PCB_bare_3D.png)

---

## Caratteristiche Principali

- **MCU:** `ESP32-WROVER-E-N8R8` (8 MB Flash, 8 MB PSRAM) con *keep-out zone* priva di rame su tutti e 4 gli strati sotto l'antenna PCB.
- **Video & Audio HDMI nativo:**
  - DAC RGB resistivo 2-bit per canale (`390 Ω` MSB / `820 Ω` LSB / `75 Ω` terminazione, `0,700 Vpp` verificato con `ngspice`) + filtro audio RC passa-basso su `GPIO25` → bridge **`MacroSilicon MS9288C`** (modalità standalone con quarzo `24,576 MHz`).
  - Protezioni ESD `2× ESD0524P` e coppie differenziali TMDS `100 Ω` su `F.Cu` (`0.000 mm` skew intra-coppia, `0` via).
- **Dual USB-A Host (`WCH CH559L` — firmware `HIDman-mini`):**
  - Bridge hardware da **2 porte USB-A Host SMD** (`AF180QT1.0`, LCSC `C404963`) verso i segnali PS/2 dell'ESP32.
  - Limitatori di corrente dedicati **`2× SY6280AAC`** (`U7`, `U8`, LCSC `C55136`) con `ISET = 12 kΩ` (`~567 mA` per porta), condensatore bulk `100 µF 10 V (1206)` + `100 nF` su ogni `VBUS` e pull-up `10 kΩ` (`R46`, `R47`) su `EN` verso `+5V_SYS`.
  - Protezioni ESD `2× USBLC6-2SC6` (`C7519`) a ridosso dei connettori.
  - Interfaccia verso ESP32 con resistenze serie **`1 kΩ`** (`R42–R45`, Basic `C21190`) e pull-up **`10 kΩ`** (`R12–R15`, Basic `C25804`) esclusivamente verso **`+3V3_DIG`** (nessun pull-up a `+5V_SYS`).
  - Pin `P5.7/RST` (`U6:3`) lasciato flottante (`NC`), sfruttando POR interno su `V33` (disaccoppiato con `C49 = 100 nF`) e pull-down interno.
- **Alimentazione USB-C, UART Auto-Reset & MicroSD:**
  - Connettore USB-C 16-pin (`5,1 kΩ` indipendenti su `CC1`/`CC2`), fusibile autoripristinante `1,5 A` e diodo Schottky `SS34`.
  - Bridge USB-UART `CH340K` alimentato a `3,3 V` con auto-reset `EN`/`IO0` (`2× SS8050`).
  - Regolatori `AMS1117-3.3` e `AMS1117-1.8` con filtri in ferrite dedicati per `+3V3_ANA` e `+1V8_ANA`.
  - Slot MicroSD *push-push* con `GPIO12` (`MOSI`) privo di pull-up (strapping pin).
- **Design DFM / PCBA JLCPCB:**
  - Formato **`90 × 65 mm`**, stackup 4 strati **`JLC04161H-7628`** (spessore `1,6 mm`, piano `GND` continuo su `In1.Cu`).
  - **`125` componenti SMD** sul solo lato superiore (`F.Cu`), **`0` componenti** sul lato inferiore (`B.Cu`). Unico header passante: `J6` (`J_CH559_PROG`), marcato **`DNP`** (escluso da BOM e CPL PCBA).

---

## Mappatura GPIO `ESP32-WROVER-E` (1:1 TTGO VGA32 v1.4 / FabGL2)

| Funzione | Segnale | GPIO ESP32 | Destinazione / Note |
| :--- | :--- | :---: | :--- |
| **Video Rosso (2-bit)** | `R0` (LSB) / `R1` (MSB) | `GPIO21` / `GPIO22` | Rete DAC resistiva → `MS9288C` (`RIN`) |
| **Video Verde (2-bit)** | `G0` (LSB) / `G1` (MSB) | `GPIO18` / `GPIO19` | Rete DAC resistiva → `MS9288C` (`GIN`) |
| **Video Blu (2-bit)** | `B0` (LSB) / `B1` (MSB) | `GPIO4` / `GPIO5` | Rete DAC resistiva → `MS9288C` (`BIN`) |
| **Sincronismi** | `HSYNC` / `VSYNC` | `GPIO23` / `GPIO15` | Serie `100 Ω` → `MS9288C` (`HSYNC` / `VSYNC`) |
| **Audio (SID / DAC1)** | `AUDIO_OUT` | `GPIO25` | Filtro RC passa-basso + cap AC → `MS9288C` (`AIN_L` + `AIN_R`) |
| **PS/2 Tastiera (3,3 V)** | `KB_CLK` / `KB_DATA` | `GPIO33` / `GPIO32` | `CH559L` (`P0.5` / `P0.3`) via `1 kΩ` (`R42`/`R43`) + pull-up `10 kΩ` a `+3V3_DIG` |
| **PS/2 Mouse (3,3 V)** | `MS_CLK` / `MS_DATA` | `GPIO26` / `GPIO27` | `CH559L` (`P3.7` / `P4.3`) via `1 kΩ` (`R44`/`R45`) + pull-up `10 kΩ` a `+3V3_DIG` |
| **MicroSD (SPI)** | `MISO` / `MOSI` / `CLK` / `CS` | `GPIO2` / `GPIO12` / `GPIO14` / `GPIO13` | Slot MicroSD *push-push*. **Nessun pull-up su `GPIO12`** |
| **UART / Flash** | `TXD0` / `RXD0` / `EN` / `IO0` | `GPIO1` / `GPIO3` / `EN` / `GPIO0` | `CH340K` + circuito auto-reset (`2× SS8050` + `10 kΩ`) |

---

## Programmazione Iniziale del `CH559L` (Firmware `HIDman`)

Per caricare il firmware open-source **`HIDman-mini` (`OSC_INTERNAL`)** di [rasteri/HIDman](https://github.com/rasteri/HIDman) tramite `ch55xtool` è presente l'header dedicato **`J6` (`J_CH559_PROG`, passo `2,54 mm`, marcato `DNP`)**:

| Pin `J6` | Segnale | Note |
| :---: | :--- | :--- |
| **1** | `USB0_DP` | Parallelo tra `U6:31` e `D5` |
| **2** | `USB0_DM` | Parallelo tra `U6:32` e `D5` |
| **3** | `GND` | Massa comune *(nessun pin `VBUS` — evita collisioni `+5V` con `U7`)* |

**Procedura di flash ISP:**
1. Alimentare la scheda tramite la porta USB-C principale (`J1`).
2. Collegare solo `D+`, `D-` e `GND` di un cavo USB verso il PC sui pin `1`, `2`, `3` di `J6` (**non** collegare i `+5V` del PC).
3. Tenere premuto il pulsante **`SW3` (`CH559 BOOT`)** per attivare il bootloader USB ISP del `CH559L` (`P4.6` tirato verso `CH559_V33` con `10 kΩ`).
4. Eseguire il flash con `ch55xtool`.

---

## File di Produzione JLCPCB & Documentazione

- **Schemi elettrici (PDF):** [output/ESP32-HDMI32_schematics.pdf](output/ESP32-HDMI32_schematics.pdf)
- **Gerber + Drill ZIP (4 strati `JLC04161H-7628`):** [output/jlcpcb/ESP32-HDMI32_gerbers.zip](output/jlcpcb/ESP32-HDMI32_gerbers.zip)
- **BOM JLCPCB PCBA:** [output/jlcpcb/ESP32-HDMI32_BOM_JLCPCB.csv](output/jlcpcb/ESP32-HDMI32_BOM_JLCPCB.csv)
- **Pick & Place (CPL):** [output/jlcpcb/ESP32-HDMI32_CPL.csv](output/jlcpcb/ESP32-HDMI32_CPL.csv)
- **Specifiche di progetto complete e codici LCSC:** [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md)

---

## Verifica Automatica & Simulazione

- **Suite di verifica PCB & schema (`ERC`, netlist/BOM, `DRC`):**
  ```bash
  ./verify_pcb.sh
  ```
  Esegue `kicad-cli sch erc --format json` (`0` violazioni), la validazione Python di netlist/BOM ([scripts/verify_netlist.py](scripts/verify_netlist.py)) e `kicad-cli pcb drc --format json` (`0` violazioni, `0` unconnected).

- **Simulazione analogica DAC RGB & filtro audio (`ngspice`):**
  ```bash
  python3 scripts/simulate_analog.py
  ```
  Verifica via `ngspice -b` il livello di uscita RGB (`0,700 Vpp`) e la risposta del filtro audio RC (`output/spice_simulation_report.txt`).

# Project Context: ESP32-HDMI32 (V2 — Essential HDMI + Dual USB-A Host, 100% SMD)

## 1. Obiettivo del Progetto
Progettare una scheda PCB custom in **KiCad** compatibile al **100% a livello binario e pinout** con la **LilyGO TTGO VGA32 v1.4** e la libreria **FabGL2** (incluso l'emulatore `esp32-c64-fabgl2`), sostituendo l'uscita VGA + Jack audio 3,5 mm con un'uscita **HDMI nativa** integrata su PCB (`MS9288C`), alimentazione **USB-C**, slot **MicroSD push-push** e **2 porte USB-A Host** gestite da un co-processore hardware **`WCH CH559L`** con firmware open-source **HIDman** (`HIDman-mini`, `OSC_INTERNAL`) collegato direttamente ai GPIO PS/2 a 3,3 V dell'ESP32.

## 2. Vincoli di Produzione e Costi (JLCPCB)
- **Lotto prototipo target:** **5 PCB fabbricati**, **2 schede assemblate** su **JLCPCB Economic PCBA** (mantenendo `ESP32-WROVER-E-N8R8` `C2973667` per contenere i costi del prototipo; su JLCPCB questo modulo richiede *Standard Only* per l'assemblaggio automatico oppure può essere deselezionato in tabella per restare in *Economic PCBA* saldandolo manualmente).
- **Montaggio:** **100% SMD su lato singolo (`F.Cu`)** per la PCBA automatica (rimossi entrambi i connettori Mini-DIN e relativi traslatori 5 V; unico header passante è `J6` `J_CH559_PROG` marcato **`DNP`** — non popolato da JLCPCB, opzionale per il flash ISP iniziale).
- **Stackup PCB:** 4 strati standard JLCPCB **`JLC04161H-7628`** (spessore 1,6 mm, rame esterno 1 oz), dimensioni `<= 100 × 100 mm` (`90 × 65 mm`).
- **Ottimizzazione BOM:** Componenti **Basic** LCSC per tutti i passivi (`12 kΩ` `C22790`, `10 kΩ` `C25804`, `1 kΩ` `C21190`, `100 Ω`, `100 nF`, `10 µF`, ecc.), regolatore `AMS1117-3.3`, diodi `SS34`/`SS14`, transistor `SS8050`, pulsanti `TS-1187A-B-A-B` (`3×`); stesso codice LCSC `C404963` per entrambe le porte USB-A SMD; `J6` (`J_CH559_PROG`) marcato `DNP`.

---

## 3. Mappatura Pin `ESP32-WROVER-E` (1:1 con TTGO VGA32 v1.4)
**Vincolo assoluto:** Non modificare l'assegnazione dei GPIO per garantire compatibilità immediata con tutti i firmware FabGL2 esistenti.

| Funzione | Segnale | GPIO ESP32 | Destinazione / Note |
| :--- | :--- | :---: | :--- |
| **Video Rosso (2-bit)** | `R0` (LSB) / `R1` (MSB) | `GPIO21` / `GPIO22` | Rete DAC resistiva → `MS9288C` (`RIN`) |
| **Video Verde (2-bit)** | `G0` (LSB) / `G1` (MSB) | `GPIO18` / `GPIO19` | Rete DAC resistiva → `MS9288C` (`GIN`) |
| **Video Blu (2-bit)** | `B0` (LSB) / `B1` (MSB) | `GPIO4` / `GPIO5` | Rete DAC resistiva → `MS9288C` (`BIN`) |
| **Sincronismi** | `HSYNC` / `VSYNC` | `GPIO23` / `GPIO15` | Serie `100 Ω` → `MS9288C` (`HSYNC`/`VSYNC`) |
| **Audio (SID/DAC1)** | `AUDIO_OUT` | `GPIO25` | Filtro RC passa-basso + cap AC → `MS9288C` (`AIN_L` + `AIN_R`) |
| **PS/2 Tastiera (3,3 V)** | `KB_CLK` / `KB_DATA` | `GPIO33` / `GPIO32` | Diretto open-drain `CH559L` (`P0.5` / `P0.3`) via serie `1 kΩ` (`C21190`) + pull-up `10 kΩ` a `+3V3_DIG` |
| **PS/2 Mouse (3,3 V)** | `MS_CLK` / `MS_DATA` | `GPIO26` / `GPIO27` | Diretto open-drain `CH559L` (`P3.7` / `P4.3`) via serie `1 kΩ` (`C21190`) + pull-up `10 kΩ` a `+3V3_DIG` |
| **MicroSD (SPI)** | `MISO` / `MOSI` / `CLK` / `CS` | `GPIO2` / `GPIO12` / `GPIO14` / `GPIO13` | Slot MicroSD *push-push*. **NO pull-up su `GPIO12`** (strapping pin!) |
| **UART / Flash** | `TXD0` / `RXD0` / `EN` / `IO0` | `GPIO1` / `GPIO3` / `EN` / `GPIO0` | `CH340K` + circuito auto-reset (2× NPN + `10 kΩ`) |

---

## 4. Specifiche Circuitali per Blocchi

### A. Alimentazione & USB-C
- **Connettore USB-C (16 pin):** `CC1` → `5,1 kΩ` → `GND`; `CC2` → `5,1 kΩ` → `GND`.
- **Protezione VBUS:** Fusibile autoripristinante `1,5 A` + diodo Schottky (`SS34`) verso rail `+5V_SYS`.
- **Rail di tensione:**
  - `+5V_SYS` → `AMS1117-3.3` (`10 µF` + `100 nF` in/out) → `+3V3_DIG` (ESP32, MicroSD, pull-up).
  - `+3V3_DIG` → Ferrite Bead (`600 Ω @ 100 MHz`) → `+3V3_ANA` (`MS9288C`).
  - `+3V3_DIG` → `AMS1117-1.8` → `+1V8` → Ferrite Bead → `+1V8_ANA` (`MS9288C`).
  - `+5V_SYS` → Diodo Schottky (`SS14`) → Pin 18 HDMI (`+5V_HDMI`).
- **USB-UART & Auto-Reset:** `CH340K` su `D+`/`D-` USB-C + 2 transistor `SS8050` + pulsanti `RESET` (`SW1`) e `BOOT` (`SW2`).

### B. MicroSD & Dual USB-A Host (`CH559L` HIDman — 100% SMD)
- **MicroSD *push-push*:** Pull-up `10 kΩ` a `+3V3_DIG` su `MISO`, `CLK`, `CS`. **Lasciare `GPIO12` (`MOSI`) privo di pull-up.**
- **Controller `WCH CH559L` (LQFP-48, firmware `HIDman-mini` `OSC_INTERNAL`):**
  - **Alimentazione & Reset:** `VIN5` (pin 41) → `+5V_SYS` con `10 µF` + `100 nF` verso `GND`; `VDD33` (pin 42, regolatore interno 3,3 V `CH559_V33`) disaccoppiato con `100 nF` (`C49`) verso `GND`; `GND/VSS` (pin 18) → `GND`; `P5.7/RST` (pin 3, attivo ALTO con pull-down interno e POR integrato su `V33`) lasciato **flottante (`NC`)**.
  - **Interfaccia PS/2 open-drain verso ESP32 a 3,3 V:**
    - `U6:35` (`P0.5`) → `1 kΩ` (`R42`, `C21190`) → `KB_CLK_3V3` (`ESP32 GPIO33` + pull-up `10 kΩ` `R12` a `+3V3_DIG`).
    - `U6:37` (`P0.3`) → `1 kΩ` (`R43`, `C21190`) → `KB_DATA_3V3` (`ESP32 GPIO32` + pull-up `10 kΩ` `R13` a `+3V3_DIG`).
    - `U6:13` (`P3.7`) → `1 kΩ` (`R44`, `C21190`) → `MS_CLK_3V3` (`ESP32 GPIO26` + pull-up `10 kΩ` `R14` a `+3V3_DIG`).
    - `U6:14` (`P4.3`) → `1 kΩ` (`R45`, `C21190`) → `MS_DATA_3V3` (`ESP32 GPIO27` + pull-up `10 kΩ` `R15` a `+3V3_DIG`).
    - Nessun pull-up a `+5V_SYS`: i pin lavorano verso `+3V3_DIG`, e le serie `1 kΩ` limitano eventuale corrente push-pull a 5 V a `1,4 mA` mantenendo $V_{OL} = 0{,}30\,\text{V}$.
  - **Bootloader & Header ISP dedicato (`SW3` `CH559_BOOT` + `J6` `J_CH559_PROG`):** `U6:16` (`P4.6/XI/SCS_`) tirato su con `10 kΩ` (`R41`) verso `CH559_V33` (pin 42, **non 5 V**) e collegato a `GND` tramite pulsante SMD `SW3` (`C318884`). Il connettore `J6` (`J_CH559_PROG`, 3-pin 2,54 mm, **`DNP`**) espone solo `1 = USB0_DP`, `2 = USB0_DM`, `3 = GND` (senza `VBUS`) tra `U6` e `D5`, permettendo il flash con `ch55xtool` mentre la scheda è alimentata dalla USB-C principale senza collisione `+5V` con `U7`.
- **2× Porte USB-A Host SMD (`J3` USB0, `J4` USB1):**
  - Ogni porta ha un proprio limitatore di corrente **`SY6280AAC`** (`U7`, `U8`, SOT-23-5): `IN` su `+5V_SYS` (+ `10 µF` in ingresso), `EN` tirato su a `+5V_SYS` tramite `10 kΩ` (`R46`, `R47`, Basic `C25804`), `ISET` verso `GND` con **`R = 12 kΩ`** (`I_LIM = 6800 / 12000 = 567 mA`), uscita `VBUS_USB0`/`VBUS_USB1` con condensatore bulk **`100 µF` 10 V (1206)** + **`100 nF`**.
  - Protezione ESD dedicata **`USBLC6-2SC6`** (`D5`, `D6`, SOT-23-6) a ridosso di ogni connettore sulle coppie `USB0_DP/DM` (`U6:31`/`U6:32`) e `USB1_DP/DM` (`U6:29`/`U6:30`).

### C. Video/Audio DAC → `MS9288C` → HDMI
- **Rete DAC RGB (identica per R, G, B):** `MSB` → `390 Ω` (1%), `LSB` → `820 Ω` (1%), terminazione `75 Ω` (1%) a `GND` + `100 nF` AC verso `RIN`/`GIN`/`BIN` (`0,700 Vpp` verificato con `ngspice`).
- **Filtro Audio SID (`GPIO25`):** `GPIO25` → `1 kΩ` → (`10 nF` a `GND`) → `1 µF` verso `AIN_L` e `AIN_R`.
- **Contorno `MS9288C` (QFN-48):** Standalone, quarzo `24,576 MHz`, `SWREF` `1 kΩ`, `VREF` `100 nF`, EP 3×3 via, 4 coppie TMDS + 2× `ESD0524P` → `HDMI-001`.

---

## 5. BOM Principale e Codici LCSC (Libreria `libs/v1_hdmi`)
Importati tramite `scripts/import_lcsc.py` (`easyeda2kicad` con mirror `lceda.cn`, `--full --project-relative --output=./libs/v1_hdmi`):

| Componente | Funzione | LCSC ID | Categoria JLCPCB |
| :--- | :--- | :---: | :---: |
| `ESP32-WROVER-E-N8R8` | MCU 8 MB Flash / 8 MB PSRAM | `C2973667` | Extended *(Standard Only)* |
| `MacroSilicon MS9288C` | Bridge VGA+Audio → HDMI (QFN-48) | `C2914316` | Extended |
| `WCH CH559L` | Dual USB Host → PS/2 bridge (LQFP-48, HIDman) | `C150548` | Extended |
| `USB-A SMD Femmina` (2×, `AF180QT1.0`) | Porte USB Host 0 (`FLASH`) e 1 | `C404963` | Extended *(1 solo codice × 2)* |
| `SY6280AAC` (2×, SOT-23-5) | Limitatori VBUS ~567 mA (`ISET = 12 kΩ`) | `C55136` | Extended *(1 solo codice × 2)* |
| `USBLC6-2SC6` (2×, SOT-23-6L) | Protezione ESD porte USB-A | `C7519` | Extended / Preferred |
| `USB-C 16-pin SMD` (`TYPE-C-31-M-12`) | Alimentazione + UART | `C165948` | Extended |
| `WCH CH340K` | Bridge USB-UART | `C968586` | Extended |
| `MicroSD Push-Push SMD` (`TF-15x15`) | Slot scheda SD Push-Push | `C111196` | Extended |
| `HDMI Type-A 19-pin SMD` (`HDMI-001`) | Connettore uscita video/audio | `C138388` | Extended |
| `ESD0524P` (2×) | Protezione ESD linee TMDS HDMI | `C840786` | Extended |
| `Quarzo 24,576 MHz` (`X322524576MOB4SC`, 12 pF) | Clock per MS9288C | `C70568` | Extended |
| `AMS1117-1.8` | Regolatore 1,8 V core MS9288C | `C347220` | Extended |
| `Polyfuse 1,5 A` (`1206`) | Protezione VBUS USB-C | `C20802` | Extended |
| `100 µF 10 V 1206` (2×, `GRM31CR61A107ME05L`) | Bulk output VBUS USB-A | `C312983` | Extended |
| `3× Pulsante tattile SMD` (`TS-1187A-B-A-B`) | `RESET`, `BOOT` ESP32, `CH559_BOOT` | `C318884` | Basic |
| `12 kΩ 0603` (2×) | Impostazione corrente `SY6280AAC` (~567 mA) | `C22790` | Basic |
| `AMS1117-3.3` / `SS34` / `SS14` / `SS8050` / Passivi `0603`–`0805` | Alimentazione, auto-reset, DAC, filtro, pull-up | `C6186` / `C8678` / `C2480` / `C2150` / *LCSC Basic* | Basic |

---

## 6. Regole KiCad (DRC, Stackup e Layout)
- **Stackup (`JLC04161H-7628`):**
  - `F.Cu`: Componenti SMD + piste ad alta velocità (HDMI TMDS + USB `D+`/`D-`).
  - `In1.Cu`: Piano `GND` continuo e ininterrotto (nessun taglio sotto le coppie TMDS).
  - `In2.Cu`: Piani/piste di alimentazione (`+3V3_DIG`, `+5V_SYS`, `VBUS_USB*`) e segnali interni.
  - `B.Cu`: Segnali a bassa velocità (zero componenti SMD su `B.Cu`).
- **Vincoli DRC minimi:** Track width `>= 0,15 mm`, Clearance `>= 0,15 mm`, Via `0,5 mm / 0,3 mm`.
- **Net Class `HDMI_DIFF` (100 Ω differenziale su `JLC04161H-7628`):** Width `0,16 mm`, Gap `0,15 mm`, length matching intra-coppia `< 0,15 mm`, 0 via sulle coppie TMDS.
- **Antenna ESP32:** *Keep-out zone* totale (nessun rame su tutti e 4 i layer) sotto e attorno all'antenna PCB di `U4`.
- **Verifica:** Eseguire `./verify_pcb.sh` (`erc.json`, `verify_netlist.py`, `drc.json`).

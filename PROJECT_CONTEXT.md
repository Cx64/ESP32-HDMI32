# Project Context: ESP32-HDMI32 (V1 — Essential HDMI)

## 1. Obiettivo del Progetto
Progettare una scheda PCB custom in **KiCad** compatibile al **100% a livello binario e pinout** con la **LilyGO TTGO VGA32 v1.4** e la libreria **FabGL2** (incluso l'emulatore `esp32-c64-fabgl2`), sostituendo l'uscita VGA + Jack audio 3,5 mm con un'uscita **HDMI nativa** integrata su PCB, alimentazione **USB-C** e slot **MicroSD push-push**, mantenendo le **2 porte PS/2** (tastiera e mouse).

## 2. Vincoli di Produzione e Costi (JLCPCB)
- **Service target:** JLCPCB **Economic PCBA** (lotti prototipo da 5 PCB, 2–5 assemblati).
- **Montaggio:** **100% SMD su lato singolo (`F.Cu`)** per restare in fascia *Economic*.
- **Connettori THT:** I 2 connettori Mini-DIN 6-pin (PS/2) saranno saldati a mano (DNP in BOM PCBA, ma con footprint THT sul PCB) per evitare il sovrapprezzo THT e ridurre le fee *Extended*.
- **Stackup PCB:** 4 strati standard JLCPCB **`JLC04161H-7628`** (spessore 1,6 mm, rame esterno 1 oz), dimensioni target `<= 100 × 100 mm`.
- **Ottimizzazione BOM:** Usare esclusivamente componenti **Basic** o **Preferred Extended** LCSC per tutti i passivi, regolatori standard, MOSFET e connettore USB-C; limitare i codici **Extended** solo ai chip/connettori indispensabili.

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
| **PS/2 Tastiera** | `KB_CLK` / `KB_DATA` | `GPIO33` / `GPIO32` | Traslatore `BSS138` (3,3 V ↔ 5 V) → Mini-DIN KB |
| **PS/2 Mouse** | `MS_CLK` / `MS_DATA` | `GPIO26` / `GPIO27` | Traslatore `BSS138` (3,3 V ↔ 5 V) → Mini-DIN MS |
| **MicroSD (SPI)** | `MISO` / `MOSI` / `CLK` / `CS` | `GPIO2` / `GPIO12` / `GPIO14` / `GPIO13` | Slot MicroSD *push-push*. **NO pull-up su `GPIO12`** (strapping pin!) |
| **UART / Flash** | `TXD0` / `RXD0` / `EN` / `IO0` | `GPIO1` / `GPIO3` / `EN` / `GPIO0` | `CH340K` + circuito auto-reset (2× NPN + `10 kΩ`) |

---

## 4. Specifiche Circuitali per Blocchi

### A. Alimentazione & USB-C
- **Connettore USB-C (16 pin):** `CC1` → `5,1 kΩ` → `GND`; `CC2` → `5,1 kΩ` → `GND` (resistenze separate obbligatorie per USB-C PD).
- **Protezione VBUS:** Fusibile autoripristinante `1,5 A` + diodo Schottky (`SS34`) verso rail `+5V_SYS`.
- **Rail di tensione:**
  - `+5V_SYS` → `AMS1117-3.3` (`10 µF` + `100 nF` in/out) → `+3V3_DIG` (ESP32, MicroSD, pull-up).
  - `+3V3_DIG` → Ferrite Bead (`600 Ω @ 100 MHz`) → `+3V3_ANA` (alimentazione analogica `MS9288C`).
  - `+3V3_DIG` → `AMS1117-1.8` / `XC6206-1.8` → `+1V8` (core `MS9288C`).
  - `+5V_SYS` → Diodo Schottky (`SS14`) → Pin 18 HDMI (`+5V_HDMI`, protezione contro back-powering dalla TV).
- **USB-UART & Auto-Reset:** `CH340K` su `D+`/`D-` dell'USB-C; circuito auto-reset classico a 2 transistor NPN (`S8050` + `10 kΩ`) tra `DTR`/`RTS` e `EN`/`GPIO0`. Aggiungere 2 pulsanti tattili SMD (`RESET` e `BOOT`).

### B. MicroSD & 2× PS/2
- **MicroSD *push-push*:** Pull-up `10 kΩ` a `+3V3_DIG` su `MISO`, `CLK`, `CS`. **Lasciare `GPIO12` (`MOSI`) privo di pull-up** per evitare conflitti di bootstrap della flash a 3,3 V.
- **PS/2 (Tastiera + Mouse):**
  - Alimentazione pin 4 dei due Mini-DIN da `+5V_SYS` tramite fusibile autoripristinante dedicato da `500 mA`.
  - Traslazione di livello bidirezionale su tutte e 4 le linee (`KB_CLK`, `KB_DATA`, `MS_CLK`, `MS_DATA`): MOSFET `BSS138` con `Gate` → `+3V3_DIG`, `Source` → GPIO ESP32 (+ `10 kΩ` a `+3V3_DIG`), `Drain` → pin Mini-DIN (+ `10 kΩ` a `+5V_SYS`).

### C. Video/Audio DAC → `MS9288C` → HDMI
- **Rete DAC RGB (identica per R, G, B):**
  - `MSB` → `390 Ω` (1%), `LSB` → `820 Ω` (1%) uniti al nodo analogico.
  - Terminazione `75 Ω` (1%) verso `GND` + condensatore di accoppiamento AC `100 nF` verso `RIN`/`GIN`/`BIN` dell'`MS9288C`.
  - Posizionare la rete resistiva il più vicino possibile ai pin di ingresso dell'`MS9288C`.
- **Filtro Audio SID (`GPIO25`):** `GPIO25` → `1 kΩ` → (`10 nF` a `GND`) → `1 µF` in serie verso entrambi `AIN_L` e `AIN_R` dell'`MS9288C` (mono sdoppiato su L+R).
- **Contorno `MS9288C` (QFN-48):**
  - Funzionamento standalone (nessuna inizializzazione I2C da ESP32).
  - Quarzo `24,576 MHz` su `XIN`/`XOUT` con condensatori di carico verso `GND`.
  - Resistenza pull-down `1 kΩ` su `SWREF`.
  - Exposed Pad (EP) centrale saldato a `GND` con matrice 3×3 di via termici verso `In1.Cu`.
  - Linee `DDC_SCL`/`DDC_SDA` con pull-up a `+5V_HDMI` e linea `HPD` secondo datasheet.
  - 4 coppie differenziali TMDS (`CLK±`, `D0±`, `D1±`, `D2±`) protette da 2× `ESD0524P` posti a ridosso del connettore HDMI Type-A.

---

## 5. BOM Principale e Codici LCSC (Libreria `libs/v1_hdmi`)
Importati tramite `scripts/import_lcsc.py` (`easyeda2kicad` con mirror `lceda.cn`, `--full --project-relative --output=./libs/v1_hdmi`):

| Componente | Funzione | LCSC ID | Categoria JLCPCB |
| :--- | :--- | :---: | :---: |
| `ESP32-WROVER-E-N8R8` | MCU 8 MB Flash / 8 MB PSRAM | `C2973667` | Extended |
| `MacroSilicon MS9288C` | Bridge VGA+Audio → HDMI (QFN-48) | `C2914316` | Extended |
| `USB-C 16-pin SMD` (`TYPE-C-31-M-12`) | Alimentazione + UART | `C165948` | Extended |
| `WCH CH340K` | Bridge USB-UART | `C968586` | Extended |
| `MicroSD Push-Push SMD` (`TF-15x15`) | Slot scheda SD Push-Push | `C111196` | Extended |
| `HDMI Type-A 19-pin SMD` (`HDMI-001`) | Connettore uscita video/audio | `C138388` | Extended |
| `ESD0524P` (2×) | Protezione ESD linee TMDS HDMI | `C840786` | Extended |
| `Quarzo 24,576 MHz` (`X322524576MOB4SC`, 12 pF) | Clock per MS9288C | `C70568` | Extended |
| `AMS1117-1.8` | Regolatore 1,8 V core MS9288C | `C347220` | Extended |
| `2× Pulsante tattile SMD` (`TS-1187A-B-A-B`) | RESET e BOOT | `C318884` | Basic |
| `AMS1117-3.3` / `SS34` / `SS14` / `SS8050` / Passivi `0603`–`0805` | Alimentazione, auto-reset, DAC, filtro | `C6186` / `C8678` / `C2480` / `C2150` / *LCSC Basic* | Basic |
| `BSS138` (4×) / Polyfuse `1,5 A` & `500 mA` | Level shifter PS/2 e protezioni | `C78284` / `C20802` / `C69688` | Extended |
| `2× Mini-DIN 6-pin THT` (`DIN-603`) | PS/2 Tastiera e Mouse | `C7428703` (*DNP — saldatura manuale*) | — |

---

## 6. Regole KiCad (DRC, Stackup e Layout)
- **Stackup (`JLC04161H-7628`):**
  - `F.Cu`: Componenti SMD + piste ad alta velocità (HDMI TMDS).
  - `In1.Cu`: Piano `GND` continuo e ininterrotto (nessun taglio sotto le coppie TMDS).
  - `In2.Cu`: Piani di alimentazione (`+5V_SYS`, `+3V3_DIG`, `+3V3_ANA`, `+1V8`).
  - `B.Cu`: Segnali a bassa velocità (PS/2, SPI, pulsanti).
- **Vincoli DRC minimi:** Track width `>= 0,15 mm`, Clearance `>= 0,15 mm`, Via `0,5 mm / 0,3 mm`.
- **Net Class `HDMI_DIFF` (100 Ω differenziale su `JLC04161H-7628`):** Width `0,16 mm`, Gap `0,15 mm`, length matching intra-coppia `< 0,15 mm`, evitare via sulle coppie TMDS.
- **Antenna ESP32:** Posizionare il modulo `ESP32-WROVER-E` sul bordo scheda con *keep-out zone* totale (nessun rame su tutti e 4 i layer) sotto e attorno all'antenna PCB.
- **Export:** Tramite plugin KiCad **Fabrication Toolkit** / **JLCPCB Tools** per generare `Gerber`, `BOM` e `CPL` (verificando sempre le rotazioni di `MS9288C`, `ESP32`, `CH340K` e connettori prima dell'ordine).

---

## 7. Istruzioni Operative per l'Assistente (Antigravity)
- Lavora in modo deterministico sui file testuali di KiCad (`.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, `sym-lib-table`, `fp-lib-table`) e script Python/bash di supporto.
- Prima di generare collegamenti verso `MS9288C` (`C2914316`) o `ESP32-WROVER-E` (`C2973667`), ispeziona sempre i nomi esatti e i numeri di pin nei simboli scaricati in `./libs/v1_hdmi.kicad_sym`.
- Mantieni lo schema modulare (fogli gerarchici o blocchi ben etichettati: `Power_USB`, `ESP32_SD_PS2`, `Video_Audio_HDMI`) e verifica che non ci siano ERC/DRC bloccanti.
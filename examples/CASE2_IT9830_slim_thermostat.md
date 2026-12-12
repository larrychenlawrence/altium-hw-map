# Case Study 2 - IT9830 Slim Thermostat (MIPI/Touch + Motor Valves)

> - Facts: `RAW_HW_FACTS.json` (190 components / 125 nets / 190 placements)
> - Source: `slim_thermostat.SchDoc` + `slim_thermostat.pcb`
> - No front-panel SVG: zero board-mounted LEDs/keys (display + touch are on the FPC panel module).
> - All designators, pins and nets below are grounded in extracted facts; physical assumptions marked *(needs scope/confirm)*.

---

## 0. Board Identity & Architecture

Control board for the slim vertical thermostat (V1.3). Same ITE SoC family as the sibling heat-pump board (IT9832), but smaller: motor/valve drivers instead of mains relays, Tuya WiFi module, I²C temperature/humidity sensor. Display attaches via FPC1 30P carrying **MIPI-DSI / LVDS** + capacitive-touch I²C — **not** a segment LCD, so Step 1d segment-LCD deep parsing does not apply.

| Block | Part | Role |
|---|---|---|
| Main SoC | **U7 = IT9830** (75 pins incl. EPAD) | ARM SoC: MIPI/LVDS display, QSPI boot, USB, SAR ADC (NTC/sensor), 5× motor GPIO, RF, WiFi bridge, RS485 |
| Motor/valve driver | **U10 = ULN2003A** (SOP16) | 7-channel Darlington sink driver; 5 channels used (MOT1–5), outputs to J5–J10 / P1 headers |
| WiFi module | **U2 = CB3S** (Tuya) | UART bridge (TYWE1S_TXD/RXD/RST) |
| RF | **RF1 = CON16 / SOD_RFM42B** | Sub-GHz module, 5-wire control from U7 (CMT2300_*) |
| Temp/Humidity sensor | **U3 = GXHTV4 / SHT40** | I²C (IS_SCL/IS_SDA) on U7 XAIN7/6 |
| RS485 | **U4 = 485** | Half-duplex, direction `RS485_RE` (U7.36) |
| Op-amp | **U5 = LM358** | Analog conditioning (share 358/485 footprint) |
| Boot flash | **U9 = W25Q128** | QSPI BK1, U7.26–32 (incl. SCK on U7.32) |
| Backlight | **U1 = SGM3752** | LED boost/PWM from U7.52 `LCD_LED_PWM` |
| DCDC | U6/U8 = MP1470 | Step-down rails |
| Display + touch | FPC1 30P | MIPI/LVDS lanes U7.58–63 + touch I²C/INT/RST U7.64–67 |
| Clock / RTC | Y1 12 MHz, Y2 (RTC 32.768 kHz) | Two crystals |
| ADC inputs | EXT_DI0/EXT_AD (U7.5/6), NTC/NTC_REF (U7.7/8) | External digital/analog + NTC thermistor |

---

## 1. Power / Ground (folded)

| Rail | Origin / regulation | Notes |
|---|---|---|
| `V3.3` | U6/U8 MP1470 step-down; 61 endpoints (all U7 VDD33*, U2/U3/U9, FPC1, sensor) | System 3.3 V |
| `V1.2` | U7 core/mem/PLL rail via L6, feedback R40 | SoC core 1.2 V (note: the sibling board used 1.1 V; this board is 1.2 V) |
| `1.8V` | U7 VDD18_MEM-1/2/3 (pins 22/30/37) | Internal memory 1.8 V (C52/53/54/80/81/82) |
| `NetC35_1` | L5 ferrite → U7.2 VDD33A_SAR | Isolated analog/SAR supply |
| `12V` | Motor/driver supply: U10.9 VDD, C11/C14/C15/C17/C31/C32 | ULN2003 supply + motor rail |
| `NetD2_2` | D2 cathode + R46 → U7.41 VDD33_RTC | RTC backup, diode-OR from V3.3 |
| GND | Common, incl. U7.77 EPAD | — |

---

## 2. Main SoC (U7 = IT9830) Signal IO Table

Power/ground folded (§1). Pin numbers from extracted netlist.

| Pin | Pin Name | Net | Connected Devices & Values | Engineering Notes |
|---|---|---|---|---|
| 3 | XAIN7_GPIO37 | IS_SCL | U3.2(SCL), R21 | I²C clock to SHT40 sensor |
| 4 | XAIN6_GPIO38 | IS_SDA | U3.1(SDA), R22 | I²C data to SHT40 |
| 5 | XAIN5_GPIO39 | EXT_DI0 | C60, R56, R58 | External digital/ADC input, divider |
| 6 | XAIN4_GPIO40 | EXT_AD | C58, R55, R57 | External analog input, divider |
| 7 | XAIN3_GPIO41 | NTC | C85, R66 | Thermistor ADC (with NTC_REF) |
| 8 | XAIN2_GPIO42 | NTC_REF | NTC1.1, R64 | NTC reference / bias |
| 9 | XAIN1_GPIO43 | MOT1 | U10.1(1B), J5.1 | Motor/valve channel 1 |
| 10 | XAIN0_GPIO44 | MOT2 | U10.2(2B), J6.1 | Motor/valve channel 2 |
| 11 | GPIO35 | MOT3 | U10.3(3B) | Motor channel 3 |
| 12 | GPIO36 | MOT4 | U10.4(4B) | Motor channel 4 |
| 13 | GPIO0 | GPIO0 | R50 | GPIO / pull |
| 14 | GPIO1 | GPIO1 | R51 | GPIO / pull |
| 15 | GPIO2 | GPIO2 | R52 | GPIO / pull |
| 16 | GPIO3 | GPIO3 | R53, R62 | GPIO / pull |
| 18 | USBDM | USB_B | C71, R71 | USB data− |
| 19 | USBDP | USB_A | C70, R70 | USB data+ |
| 23 | GPIO45 | MOT5 | U10.5(5B), R33 | Motor channel 5 |
| 24 | RSTN | RSTN | C28 | Reset, RC to GND |
| 25 | GPIO4 | GPIO4 | R26, R54 | GPIO |
| 26 | GPIO5 | QUADSPI_BK1_NCS | U9.1(CS), R41 | QSPI chip select |
| 27 | GPIO6 | QUADSPI_BK1_IO0 | U9.5(SI) | QSPI IO0 |
| 28 | GPIO7 | QUADSPI_BK1_IO1 | U9.2(SO) | QSPI IO1 |
| 29 | GPIO8 | QUADSPI_BK1_IO2 | U9.3(WP), R44 | QSPI IO2/WP |
| 31 | GPIO9 | QUADSPI_BK1_IO3 | U9.7(HOLD), R45 | QSPI IO3/HOLD |
| 32 | GPIO10 | GPIO10 | U9.6(SCK), R61 | QSPI SCK (also GPIO-capable — see §11) |
| 34 | GPIO11 | IT9830_TX | U4.4(D), Q3.3(C), R18 | RS485 TX via level/shift Q3 |
| 35 | GPIO12 | IT9830_RX | U4.1(R), R3, R5 | RS485 RX |
| 36 | GPIO46 | RS485_RE | U4.2(RE), U4.3(DE), R23 | RS485 direction |
| 39 | OSCIO | RTC_XOUT | Y2.1, C51 | RTC crystal |
| 40 | OSCI | RTC_XIN | Y2.2, C57 | RTC crystal |
| 43 | EXTPWRUP | NetR43_2 | R43 | External wake/strapping |
| 44 | GPIO13 | TYWE1S_TXD | U2.15(RXD1) | WiFi UART TX |
| 45 | GPIO14 | TYWE1S_RXD | U2.16(TXD1) | WiFi UART RX |
| 46 | GPIO15 | TYWE1S_RST | U2.1(RST) | WiFi reset control |
| 47 | GPIO16 | CMT2300_SDA | RF1.6 | RF data |
| 48 | GPIO17 | CMT2300_CLK | RF1.5 | RF clock |
| 49 | GPIO18 | CMT2300_CSB | RF1.4 | RF chip select |
| 50 | GPIO19 | CMT2300_IRQ | RF1.3 | RF interrupt |
| 51 | GPIO20 | CMT2300_FCSB | RF1.2 | RF FCSB |
| 52 | GPIO21 | LCD_LED_PWM | U1.4(EN/PWM), R8, R10 | Backlight brightness |
| 54 | GPIO23 | RST | RP2.4 | Display reset |
| 55 | GPIO24 | GPIO24 | R59, R60 | GPIO |
| 58 | MIPIDN0/GPIO25 | MIPI_1P | RP1.1 | MIPI/LVDS display lane |
| 59 | MIPIDP0/GPIO26 | MIPI_1N | RP1.2 | Display lane |
| 60 | MIPIDN1/GPIO27 | MIPI_0P | RP1.3 | Display lane |
| 61 | MIPIDP1/GPIO28 | MIPI_0N | RP1.4 | Display lane |
| 62 | MIPICKN/LVDSN2/GPIO29 | MIPI_CKP | RP2.2 | Display clock |
| 63 | MIPICKP/LVDSP2/GPIO30 | MIPI_CKN | RP2.3 | Display clock |
| 64 | MIPIDN2/GPIO31 | TOUCH_SCL | FPC1.25(TP_SCL), R11 | **MIPI lane2N shared with touch I²C SCL** — see §11 |
| 65 | MIPIDP2/GPIO32 | TOUCH_SDA | FPC1.26(TP_SDA), R9 | **MIPI lane2P shared with touch I²C SDA** — see §11 |
| 66 | MIPIDN3/GPIO33 | TOUCH_RST | FPC1.27(TP_RST) | **MIPI lane3N shared with touch reset** |
| 67 | MIPIDP3/GPIO34 | TOUCH_INT | FPC1.28(TP-INT) | **MIPI lane3P shared with touch interrupt** |
| 70 | XOUT | 12MHZ_XOUT | Y1.1, C56, R47 | Core 12 MHz |
| 71 | XIN | 12MHZ_XIN | Y1.3, C55, R47 | Core crystal |
| 74 | DACOUT1 | NetTE1_1 | TE1.1 | DAC output (test/analog point) |
| 75 | DACOUT0 | NetTE2_1 | TE2.1 | DAC output (test/analog point) |

---

## 3. Functional / Bus Grouping

* **Display / Backlight / Touch**: MIPI/LVDS U7.58–63 → FPC1 via RP1/RP2 networks; backlight U7.52 → U1 SGM3752; touch I²C/INT/RST U7.64–67 → FPC1.25–28 (shared with MIPI lanes 2/3).
* **Boot / Storage**: QSPI BK1 U7.26–32 → U9 W25Q128 (SCL on U7.32).
* **Motor / Valve**: U7.9–12, 23 (MOT1–5) → U10 ULN2003A → J5/J6/J7/J8/J10 + P1 header; outputs `/MOT1../MOT7` to J1–J15 connectors.
* **Sensing**: U7.3/4 I²C → U3 SHT40 (temp/humidity); U7.5/6 EXT_DI0/EXT_AD (external inputs); U7.7/8 NTC thermistor divider.
* **WiFi**: U7.44–46 UART → U2 CB3S (Tuya), with reset control.
* **RF**: U7.47–51 → RF1 CMT2300 module (5-wire).
* **RS485**: U7.34–36 → U4 485 (TX via Q3 level shift, direction RE/DE).
* **USB**: U7.18/19 (factory/programming).
* **Clock / Reset**: Y1 12 MHz, Y2 RTC; RSTN C28; EXTPWRUP R43.

---

## 4. Motor / Valve Driver Topology Reasoning (U10 = ULN2003A)

ULN2003A is a 7-channel Darlington **sink** driver (inputs B, outputs C, common diode pin COM — here pin 9 labeled VDD tied to `12V`). U7 GPIO high → corresponding output sinks current through the load to GND. Loads (motor/valve coils) sit between an external supply and the ULN output; flyback diodes are internal (to pin 9 COM = 12 V) *(confirm pin 9 wiring as COM vs supply)*.

| Ch | MCU drive | U10 in | U10 out | Load connector |
|---|---|---|---|---|
| 1 | U7.9 XAIN1 | 1B (pin1) | 1C (pin16) `/MOT1` | J5, P1.8, Q1 collector |
| 2 | U7.10 XAIN0 | 2B (pin2) | 2C (pin15) `/MOT2` | J6, J15 |
| 3 | U7.11 GPIO35 | 3B (pin3) | 3C (pin14) | J7 |
| 4 | U7.12 GPIO36 | 4B (pin4) | 4C (pin13) | J8 |
| 5 | U7.23 GPIO45 | 5B (pin5) | 5C (pin12) | J10 |

Channels 6–7 of ULN2003 not driven from U7 (may be unused). Note the `/MOT1../MOT7` nets are active-low sink outputs; `MOT*` nets are the MCU-side inputs. Firmware drives `MOT*` high to energize the corresponding `/MOT*` output. Intermediate connectors J1–J15 and P1 break the loads out — verify which are valves vs motors against the panel harness *(needs scope/confirm)*.

---

## 5. PCB Spatial Orientation & Mirroring

No user-facing LEDs/keys on this board → no front-panel mirror analysis. Display/touch are on the FPC panel module; orientation is a panel concern. *(needs scope/confirm if panel-relative placement matters)*

---

## 9. Electrical Polarity & Drive Mode

* **Motor/valve (U10 ULN2003A sink)**: U7 `MOT1..5` high → U10 channel sinks → load energized. Outputs are active-low (`/MOT1..`). **Safe idle**: all `MOT*` low → all outputs off. *(ULN2003 active-high input confirmed by topology; pin 9 = COM for internal flyback, verify wiring)*
* **Q1 (8050 NPN)** on `/MOT1` net, base via R15/R1 — motor-1 branch has an extra transistor stage; check whether Q1 is a driver or sense *(needs scope/confirm)*.
* **NTC sensing**: U7.7 `NTC` (C85/R66) + U7.8 `NTC_REF` (NTC1/R64) — ratiometric divider. Sample only after bias settled; NTC_REF is the reference leg.
* **SHT40 (U3) I²C**: U7.3/4 with pull-ups R21/R22; sensor is 3.3 V. Respect I²C bus voltage; do not drive SCL/SDA as GPIO.
* **Backlight**: U7.52 PWM → U1 SGM3752 EN/PWM; ramp duty from 0. **Safe idle**: PWM 0%.
* **WiFi (U2 CB3S)**: U7.44/45 UART, active-high reset U7.46 `TYWE1S_RST` — hold low to keep module in reset. CB3S is 3.3 V; do not apply 5 V to UART.
* **RF (RF1 CMT2300)**: 5-wire CMT2300_SDA/CLK/CSB/IRQ/FCSB from U7.47–51. Safe idle: CSB/FCSB high.
* **RS485 (U4)**: U7.36 RE/DE tied → transmitter enabled when asserted; TX path via Q3 (PNP 2907, level shift) + R18. De-assert during receive.
* **Reset / boot**: U7.24 RSTN with C28 RC; U7.32 GPIO10/QSPI SCK (boot relevance — see §11); U7.43 EXTPWRUP via R43.
* **DAC outs**: U7.74/75 → TE1/TE2 test points; no downstream load found — likely factory calibration/analog monitors.

---

## 10. Power-Up, Enable & Sampling Timing Contracts

1. **Core sequence**: V3.3 (U6/U8) → V1.2 core via L6, 1.8 V mem rail → wait all stable → release RSTN (C28 RC power-on reset). Do not toggle GPIO before rails settle.
2. **RTC**: VDD33_RTC (U7.41) from NetD2_2 (D2 diode-OR from V3.3); Y2 starts independently — wait for XIN stability before RTC access.
3. **Display enable order**: assert display power → de-assert FPC reset (U7.54→RP2.4) → MIPI link training → ramp U7.52 `LCD_LED_PWM`. Touch I²C (U7.64/65) shares MIPI lanes 2/3 — initialize display lane config before touch; reverse at shutdown.
4. **Sensor sampling**: SHT40 (U3) needs I²C settle after power; NTC (U7.7/8) is ratiometric — read NTC and NTC_REF together after RC (C85/C58) settles; do not sample during motor switching (12 V rail noise).
5. **Motor/valve**: U10 supply on `12V` (pin 9); assert `MOT*` only after 12 V stable. Stagger channels to avoid 12 V sag; internal flyback to pin 9 COM.
6. **WiFi**: release TYWE1S_RST after V3.3 stable, wait for module boot (CB3S ~hundreds of ms) before UART commands.
7. **RF**: set CSB/FCSB idle high, release from shutdown, wait for CMT2300 crystal lock, then SPI init.
8. **Multi-rail / back-powering**: U10 pin9 tied to 12 V while its logic inputs are 3.3 V — ensure 12 V does not back-feed into U7 GPIO through the driver (ULN inputs are high-impedance, but verify). RS485 is field voltage — respect U4 limits.

---

## 11. Pinmux Conflicts & Population / BOM Caveats

| # | Pins / Parts | Conflict or caveat |
|---|---|---|
| 1 | U7.64/65 (MIPI lane2N/2P) → TOUCH_SCL/SDA | MIPI lane 2 shared with touch I²C — a 4-lane MIPI config will collide with touch. Use 2-lane display + touch partition. |
| 2 | U7.66/67 (MIPI lane3N/3P) → TOUCH_RST/INT | Same: lane 3 shared with touch control. Lock lane count before enabling touch. |
| 3 | U7.32 GPIO10 shared with U9.6 QSPI SCK | Boot flash clock on a GPIO-capable pin — check ITE boot strapping; avoid re-purposing at boot. |
| 4 | U7.44–46 WiFi UART/RST | CB3S pins must not be driven by QSPI/MIPI alternates; ensure dedicated. |
| 5 | U7.34/35 RS485 TX/RX via Q3 | Q3 (2907 PNP) level shift — confirm direction and that GPIO alternate functions don't conflict. |
| 6 | J1–J15 / P1 headers, `/MOT1../MOT7` | Many motor/valve connectors; `/MOT6`, `/MOT7` exist with no U10 channel — external/driven elsewhere *(needs scope/confirm)*. |
| 7 | U4/U5 share footprint `358/485` | U4=485, U5=LM358 on same footprint — verify actual populated part per designator. |
| 8 | R33 (MOT5 path) pin "2" empty in netlist | Some resistor pin labels are blank (`R33.2()`, `R26.2()`) — extraction artifact, not a fault; trace by net. |
| 9 | Board variant folder | This map is V1.3 (the board revision); Tuya/485 sibling variants exist in same folder — do not mix. |
| 10 | MIPI lanes 0/1 via RP1, clock via RP2 | Display lane resistor networks — confirm panel lane count (RP1/RP2 populated per variant). |

---

## 12. Symptom-to-Debug Index (Grounded in Extracted Facts)

| Symptom | Check point (net / pin / part) | Likely cause from facts |
|---|---|---|
| No display / black | U7.54 `RST` → RP2.4; MIPI lanes U7.58–63 → RP1/RP2 → FPC1 | Display reset held or MIPI lane config wrong. |
| Backlight dark | U7.52 `LCD_LED_PWM` → U1.4 EN/PWM, R8/R10 | PWM 0 or SGM3752 not boosting. |
| Touch not working | U7.64/65 TOUCH_SCL/SDA → FPC1.25/26 (R11/R9); U7.66/67 RST/INT → FPC1.27/28 | Lane2/3 mux conflict with MIPI; touch I²C pulls. |
| Motor/valve ch1 dead | U7.9 MOT1 → U10.1(1B) → U10.16(1C) `/MOT1` → J5/P1.8/Q1 | Drive GPIO, ULN channel, 12 V, or Q1 stage. |
| Motor channels 2–5 dead | U7.10/11/12/23 → U10.2/3/4/5 → U10.15/14/13/12 → J6/J7/J8/J10 | ULN input/output, 12 V pin9, connector. |
| Multiple motors drop | U10.9 = 12 V common, internal flyback to pin9 | 12 V sag on simultaneous drive — stagger. |
| Temp/humidity read fails | U7.3/4 IS_SCL/IS_SDA → U3 SHT40, pulls R21/R22 | I²C pulls or bus mux; confirm SHT40 address. |
| NTC reading offset | U7.7 NTC (C85/R66), U7.8 NTC_REF (NTC1/R64) | Ratiometric pair — sample together after RC settles. |
| WiFi offline | U7.44/45 TYWE1S_TXD/RXD → U2.15/16; U7.46 RST → U2.1 | Module in reset, UART mux, or CB3S boot wait. |
| RF link down | U7.47–51 CMT2300_* → RF1.2/3/4/5/6 | CSB/FCSB idle, IRQ service, module power. |
| RS485 no traffic | U7.36 RS485_RE → U4.2/3; U7.34 TX→Q3→U4.4; U7.35 RX←U4.1 | Direction pin, Q3 shift, field wiring. |
| No boot / brick | U7.32 SCK/QSPI U9, U7.24 RSTN/C28, U7.43 EXTPWRUP | Boot strapping, QSPI flash, reset RC. |
| RTC loses time | U7.41 VDD33_RTC via D2/R46, Y2 crystal C51/C57 | RTC backup diode or crystal. |

---

## 13. Design Warnings (bring-up priority)

1. **MIPI/touch pin sharing** (U7.64–67) — lock 2-lane display config; 4-lane MIPI collides with touch I²C/RST/INT.
2. **ULN2003 sink topology** — outputs active-low (`/MOT*`), pin 9 as COM/flyback to 12 V; verify wiring before driving inductive loads.
3. **Relay-vs-motor difference** — unlike the heat-pump board (relays), this board drives motors/valves; firmware semantics differ.
4. **U4/U5 footprint sharing** (`358/485`) — confirm LM358 vs 485 per designator.
5. **`/MOT6`,`/MOT7` have no U10 channel** — driven externally; do not assume 7 usable channels.
6. **Variant hygiene** — V1.3 only; Tuya/485 sibling variants in folder, do not mix artifacts.
7. **QSPI SCK on GPIO10** (U7.32) — boot strapping relevance; do not repurpose at boot.
8. **No segment LCD** — display is FPC MIPI/LVDS TFT + touch; do not apply Step 1d deep parsing.
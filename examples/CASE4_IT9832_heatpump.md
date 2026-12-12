# Case Study 4 - IT9832FN Heat-Pump Controller (MIPI + Relays + RS485)

> - Facts: `RAW_HW_FACTS.json` (210 components / 169 nets / 212 placements)
> - Source: `heatpump_v1.SchDoc` + `heatpump_v1.PcbDoc`
> - No front-panel SVG: this board has zero user-facing LEDs/keys (relay/power/comm mainboard; panel is a separate touch board).
> - All designators, pins and nets below are grounded in the extracted facts. Physical assumptions are marked *(needs scope/confirm)*.

---

## 0. Board Identity & Architecture

This is the main control board of a heat-pump thermostat. It is **not** a segment-LCD board: the display attaches via a 30-pin FPC (FPC1) carrying **MIPI-DSI / LVDS** lanes from the IT9832's built-in display controller (the companion spec `ST7789S_SPEC.pdf` in the folder suggests an SPI/RGB TFT option on a variant). Step 1d segment-LCD deep parsing does not apply.

Functional blocks:

| Block | Part | Role |
|---|---|---|
| Main MCU / SoC | **U6 = IT9832FN** (ITE, 69 pins incl. EPAD) | ARM SoC: built-in MIPI/LVDS display, QSPI boot, USB, 5× relay GPIO, RF SPI, RS485 |
| Touch-key MCU | **U4 = SC92F8481** (16 pin) | Capacitive-touch keys TK0–TK5/TK8/TK9/TK12–TK21, bridges to U6 via K0–K3 |
| Relay driver | **U9 = LNK2003** (12 pin) | 5-channel relay driver, U6.8–12 → U9.1–5 → relay coils |
| Relays | K1–K5 = HRS4H-S-DC12V / HF5F | Load switching; K1/K2 changeover (COM/NO/NC), K3–K5 to `/L`, `SWL*` |
| RF | **U11 = CMT2300A** (16 pin) | Sub-GHz RF transceiver, SPI from U6 (RF42_*) |
| RS485 | **U10 = 485** (8 pin) | Half-duplex, direction via U6.3 `RS485_RE` |
| Boot flash | **U8 = W25Q128JVSQ / GD25Q127CSIGR** | QSPI BK1, U6.26–32 |
| Display | FPC1 30P | MIPI DSI/LVDS lanes U6.58–67 + backlight `LCD_LED_PWM` + reset U6.54 |
| Power | AC mains → 12V → V3.3/V1.1; +24V rail; supercap C72 | Multiple DCDC (U3/U5 MP1470, U2 SGM3752 backlight/LED, U7 TPP36208) + LDO from Q5/Q6 |
| Clock | Y1 = 12 MHz (core), Y3 = 32.768 kHz (RTC), Y2 = 26 MHz (RF?) | Three crystals |
| Protection | FUSE1, TVS1–3 (SMBJ6.5CA), R61 (7D471K MOV), DB1 bridge | Mains/RF surge protection |

---

## 1. Power / Ground (folded — do not list per-row in signal tables)

| Rail | Origin / regulation | Notes |
|---|---|---|
| `L` / `N` | AC mains via P2/P4 terminals, FUSE1, DB1 bridge, R61 MOV | PE on P2.5/8, P3.6/7/8, P4.5/10 |
| `12V` | From mains stage; feeds D2, K1–K5 coil common, U3/U5 VIN, U9.9, L4 | Main relay/supply rail |
| `+24V` | Separate rail: C60/C61/C64/C65, D5/D7, Q1 (P-C2301), U7.3 VIN | Q1 gate `NetQ1_1` via R29/R30 — switched 24 V domain |
| `V3.3` | U3/U5 MP1470 from 12 V; 56 endpoints (all U6 VDD33*, U4 VDD, FPC1, flash) | System 3.3 V |
| `V1.1` | U6 core/mem/PLL rail, L3 from V3.3; R13 feedback | SoC core 1.1 V |
| `NetD10_2` | D10 cathode + R73 → U6.41 `VDD33_RTC` | RTC backup domain, diode-ORed |
| `+3.3LED` | Q6 (PMOS) drain → JP1.4; gate `NetQ5_3` driven by Q5 | Separate LED/backlight supply, Q5/Q6 enable chain |
| `V3.3` → `NetC47_1` | L1 ferrite to U6.2 `VDD33A_SAR` | Isolated analog/SAR supply |
| `V3.3` → `NetC54/55/53_1` | U6.22/30/37 `VDD18_MEM*` | Internal mem 1.8 V decoupling |
| GND | Common ground incl. U6.77 EPAD | — |

---

## 2. Main MCU (U6 = IT9832FN) Signal IO Table

Power/ground pins (VDD33*, VDD11*, VDD18*, EPAD, OSC) folded into §1. Signal pins below, pin number from extracted netlist.

| Pin | Pin Name | Net | Connected Devices & Values | Engineering Notes |
|---|---|---|---|---|
| 3 | XAIN7_GPIO37 | RS485_RE | U10.2(RE), U10.3(DE), R48 | RS485 direction, active level per U10 datasheet *(confirm)* |
| 5 | XAIN5_GPIO39 | LCD_LED_PWM | U2.4(EN/PWM), R34, R36 | Backlight brightness via SGM3752 U2; R36 to ground |
| 6 | XAIN4_GPIO40 | TX2 | R31 → Q2 base (`NetQ2_1`) | Q2 (8050) NPN switch domain |
| 7 | XAIN3_GPIO41 | RX2 | U4.8(TK18/AIN8), R23/R25/R28/C44/C45 | UART to touch MCU U4; RC network on line |
| 8 | XAIN2_GPIO42 | relay5 | U9.5 | Relay 5 drive |
| 9 | XAIN1_GPIO43 | relay4 | U9.4 | Relay 4 drive |
| 10 | XAIN0_GPIO44 | relay3 | U9.3 | Relay 3 drive |
| 11 | GPIO35 | relay2 | U9.2 | Relay 2 drive |
| 12 | GPIO36 | relay1 | U9.1 | Relay 1 drive |
| 13 | GPIO0 | GPIO0 | R33 | SSPI_MOSI pull path (R33 on J3.3 net) |
| 14 | GPIO1 | GPIO1 | R35 | SSPI_CSN pull path |
| 15 | GPIO2 | GPIO2 | R37 | SSPI_MOSI path |
| 16 | GPIO3 | GPIO3 | R40, R49 | SSPI_MISO path + pull |
| 18 | USBDM | USB_B | R44, C3 | USB data− |
| 19 | USBDP | USB_A | R27, C37 | USB data+ |
| 24 | RSTN | RSTN | C56 | Reset, cap to GND (RC power-on reset) |
| 25 | GPIO4 | GPIO4 | R43 | GPIO |
| 26 | GPIO5 | QUADSPI_BK1_NCS | U8.1(CS), R54 | QSPI chip select (boot flash) |
| 27 | GPIO6 | QUADSPI_BK1_IO0 | U8.5(SI) | QSPI IO0 |
| 28 | GPIO7 | QUADSPI_BK1_IO1 | U8.2(SO) | QSPI IO1 |
| 29 | GPIO8 | QUADSPI_BK1_IO2 | U8.3(WP), R55 | QSPI IO2 / WP |
| 31 | GPIO9 | QUADSPI_BK1_IO3 | U8.7(HOLD), R56 | QSPI IO3 / HOLD |
| 32 | GPIO10 | BOOT_CFG1 | JP2.1, R79, U8.6(SCK) | **Boot strapping** + QSPI SCK — see §11 |
| 39 | OSCIO | RTC_XOUT | Y2.1, Y3.2, C51 | RTC 32.768 kHz / 26 MHz network |
| 40 | OSCI | RTC_XIN | Y2.4, Y3.1, C52 | RTC crystal input |
| 43 | EXTPWRUP | NetR46_2 | R46 | External power-up/wake strapping |
| 44 | GPIO13 | RF42_NIRQ | U11.16(GPIO1) | RF interrupt |
| 45 | GPIO14 | RF42_SDN | R78 | RF shutdown control |
| 46 | GPIO15 | RF42_NSEL | R77 | RF SPI chip select |
| 47 | GPIO16 | RF42_SDI | R76 | RF SPI data in |
| 48 | GPIO17 | RF42_SCK | R75 | RF SPI clock |
| 49 | GPIO18 | EN | R74 → Q5 base (`NetQ5_1`) | System enable → Q5/Q6 LED power chain |
| 50 | GPIO19 | K0 | U4.12(P2.1/MISO/TK9) | Touch MCU link 0 |
| 51 | GPIO20 | K1 | U4.11(P2.4/AIN2/TK12) | Touch MCU link 1 |
| 52 | GPIO21 | K2 | U4.10(P2.5/PWM3/TK13) | Touch MCU link 2 |
| 53 | GPIO22 | K3 | U4.9(P2.6/PWM4/TK14) | Touch MCU link 3 |
| 54 | GPIO23 | RST | FPC1.8 | Display reset |
| 55 | GPIO24 | GPIO24 | R47 | GPIO |
| 58 | MIPIDN0/LVDSN0/GPIO25 | P1.4 | U4.7(TK19/AIN9) | **MIPI lane 0N shared with touch / connector** — see §11 |
| 59 | MIPIDP0/LVDSP0/GPIO26 | (unconnected net "59") | — | MIPI lane 0P, no endpoint *(confirm board variant)* |
| 60 | MIPIDN1/LVDSN1/GPIO27 | MIPI_1P | R10 → FPC1.10 | Display lane |
| 61 | MIPIDP1/LVDSP1/GPIO28 | MIPI_1N | R11 → FPC1.11 | Display lane |
| 62 | MIPICKN/LVDSN2/GPIO29 | MIPI_CKP | R9.4 → FPC1.13 | Display clock |
| 63 | MIPICKP/LVDSP2/GPIO30 | MIPI_CKN | R9.3 → FPC1.14 | Display clock |
| 64 | MIPIDN2/LVDSN3/GPIO31 | MIPI_0P | R9.2 → FPC1.16 | Display lane |
| 65 | MIPIDP2/LVDSP3/GPIO32 | MIPI_0N | R9.1 → FPC1.17 | Display lane |
| 66 | MIPIDN3/LVDSN4/GPIO33 | RS485_RX0 | U10.1(R) | **MIPI lane 3N shared with RS485 RX** — see §11 |
| 67 | MIPIDP3/LVDSP4/GPIO34 | RS485_TX0 | U10.4(D) | **MIPI lane 3P shared with RS485 TX** — see §11 |
| 70 | XOUT | 12MHZ_XOUT | Y1.1, C39, R15 | Core 12 MHz crystal |
| 71 | XIN | 12MHZ_XIN | Y1.3, C38, R15 | Core crystal input |

---

## 3. Functional / Bus Grouping

* **Display / Backlight**: MIPI/LVDS lanes U6.58–67 → FPC1 (with R9 resistor network, R10/R11), reset U6.54→FPC1.8, backlight U6.5 `LCD_LED_PWM` → U2 SGM3752.
* **Boot / Storage**: QSPI BK1 U6.26–32 → U8 W25Q128/GD25Q127 (R54/R55/R56 pulls).
* **Keys**: capacitive touch U4 SC92F8481 (TK0–TK5, TK8/9/12–21) ↔ U6 via K0–K3 (U4.9–12 ↔ U6.50–53).
* **Relays / Actuators**: U6.8–12 → U9 LNK2003 → K1–K5 coils; mains load contacts via P1–P4 screw terminals.
* **RF**: U6.44–48 → U11 CMT2300A (Sub-GHz).
* **RS485 / Wire comm**: U6.3 (RE/DE), U6.66/67 (RX/TX) → U10; SSPI header J3 (U6.13–16 via R33/35/37/40).
* **USB**: U6.18/19 USBDM/DP (factory/programming port).
* **Clock / Reset / Boot**: Y1 12 MHz, Y3 32.768 kHz RTC, Y2 26 MHz; RSTN C56; BOOT_CFG1 JP2/R79; EXTPWRUP R46.
* **Power domain control**: Q1 (24 V P-MOS), Q2/Q5 (8050 NPN), Q6 (PMOS LED).

---

## 4. Relay / Driver Topology Reasoning

U9 (LNK2003) is a 5-channel relay driver. Inputs U9.1–5 (`relay1..5`) come from U6 GPIO; outputs U9.12–16 (`relay5/..relay1/`) sink the K1–K5 coil returns; coil common on `12V` (K1.4/K2.4/K3.4/K4.4/K5.4). This is a **low-side sink** topology: MCU drives U9 input high → corresponding output conducts → coil energized *(confirm U9 polarity/datasheet)*.

| Channel | MCU drive | U9 in | U9 out | Relay | Contact nets |
|---|---|---|---|---|---|
| relay1 | U6.12 GPIO36 | U9.1 | U9.16 | K3 | `SWL1` (K3.2) / `/L` (K3.1) |
| relay2 | U6.11 GPIO35 | U9.2 | U9.15 | K4 | `SWL3` (K4.2) / `/L` (K4.1) |
| relay3 | U6.10 GPIO44 | U9.3 | U9.14 | K5 | `SWL2` (K5.2) / `/L` (K5.1) |
| relay4 | U6.9 GPIO43 | U9.4 | U9.13 | K1 | COM1 (K1.1) / NO1 (K1.2) / NC1 (K1.3) |
| relay5 | U6.8 GPIO42 | U9.5 | U9.12 | K2 | COM2 (K2.1) / NO2 (K2.2) / NC2 (K2.3) |

Note the cross-mapping: `relay1→K3`, `relay2→K4`, `relay3→K5`, `relay4→K1`, `relay5→K2`. Firmware must not assume relay index == K index.

---

## 5. PCB Spatial Orientation & Mirroring

No user-facing LEDs/keys on this board → no front-panel mirror analysis. Relay/terminal physical placement is functional, not visual; refer to PCB silkscreen for enclosure orientation. *(needs scope/confirm if panel-relative placement matters)*

---

## 9. Electrical Polarity & Drive Mode

* **Relays (U9 sink driver)**: U6 GPIO high → U9 channel conducts → coil (between `12V` and U9 out) energized. K1/K2 are SPDT (COM/NO/NC), K3–K5 are SPST to `/L`. **Safe idle**: all `relay1..5` low at boot → coils de-energized → K1/K2 COM–NC, K3–K5 open. Mains contacts are hazardous — enforce firmware interlocks. *(U9 active-high assumed from topology; confirm datasheet)*
* **Relay coil common** = `12V` (K1–K5 pin4), so energizing pulls coil return low through U9. Flyback path via D2 (K14 SOD-123) on 12 V *(confirm D2 is across the coil bus)*.
* **Key inputs (U4 touch)**: capacitive touch pins TK0–TK21 on U4 SC92F8481; TK0/P0.0 and TK1/P0.1 have COM0/COM1 options (R17/R19 pull paths). U4↔U6 K0–K3 is a 4-wire link; pin directions per port mux. *(active level/protocol needs firmware confirm)*
* **Backlight / LED power**: U6.5 `LCD_LED_PWM` drives U2 SGM3752 EN/PWM (backlight boost). Q5 (NPN, base `EN` U6.49 via R74) pulls Q6 (PMOS) gate `NetQ5_3` → Q6 sources `+3.3LED` to JP1.4. **Q5 on → Q6 on → LED rail enabled**; safe idle: `EN` low, `LCD_LED_PWM` 0% *(confirm Q6 source/drain orientation)*.
* **24 V domain**: Q1 P-C2301 (source `+24V`, gate `NetQ1_1` via R29/R30, drain `NetD3_2` → D3/R18/R21/R24/R26 to `BUS`). Gate low turns Q1 on. `BUS` feeds P1.4/5; R21/R24/R26 are **NC** variants → check which are populated. *(confirm polarity)*
* **RS485**: U10 RE/DE tied (U6.3 `RS485_RE`) → transmitter enabled when asserted; RX/TX on U6.66/67. Half-duplex; de-assert DE when receiving.
* **RF (U11 CMT2300A)**: SPI from U6 (NSEL/NIRQ/SDI/SCK) + `RF42_SDN` shutdown. Safe idle: SDN asserted (RF off), NSEL high.
* **Reset / boot**: U6.24 RSTN with C56 RC to GND; U6.32 BOOT_CFG1 strapping via JP2/R79 (shared with QSPI SCK U8.6); U6.43 EXTPWRUP via R46.
* **Protection**: FUSE1 in mains L; TVS1–3 SMBJ6.5CA on A/B/PE lines; R61 7D471K MOV across `/L`; DB1 bridge rectifier.

---

## 10. Power-Up, Enable & Sampling Timing Contracts

1. **Core power sequence**: AC → 12 V → U3/U5 MP1470 → `V3.3`; U6 internal regulators → `V1.1` (core/mem/PLL via L3) and `VDD18_MEM*` (C53/54/55). Wait for all rails stable before releasing RSTN (C56 RC provides power-on reset).
2. **RTC domain**: `VDD33_RTC` (U6.41) fed from `NetD10_2` via D10 (diode-OR from V3.3); Y3 32.768 kHz starts independently — firmware must wait for XIN stability before RTC reads.
3. **Display enable order**: assert U6.49 `EN` → Q5/Q6 → `+3.3LED` stable → de-assert FPC reset (U6.54) → MIPI link training → then `LCD_LED_PWM` ramp. Turning LED rail off before display saves power; reverse the order at shutdown.
4. **Backlight**: U6.5 PWM → U2 SGM3752; ramp duty from 0 to avoid inrush; U2 OVP pin tied to FPC1.1/C42/D4.
5. **Relay power**: coils share `12V`; U9.9 supply. Assert relay GPIO only after 12 V stable. Stagger K1–K5 energizing to avoid 12 V sag (5 coils on one rail).
6. **RF power domain**: U11 powered from V3.3 (no separate switch found); control via `RF42_SDN` — release SDN, wait for crystal/settle, then SPI init. Back-powering risk: MIPI pins 66/67 also carry RS485; do not drive RS485 and MIPI simultaneously (see §11).
7. **Multi-rail boundaries**: `+24V` (Q1-switched) and `12V` share return but are separate domains; `BUS` (P1.4/5) is downstream of Q1/D3. Level mismatch: U4 touch MCU is 3.3 V, U6 GPIO is 3.3 V, RS485 is field voltage — respect transceiver limits.
8. **QSPI boot**: U8 shares U6.32 (BOOT_CFG1 strapping) with SCK — boot sampling at reset sees JP2/R79 state; do not drive SCK as GPIO at boot.

---

## 11. Pinmux Conflicts & Population / BOM Caveats

| # | Pins / Parts | Conflict or caveat |
|---|---|---|
| 1 | U6.58 (MIPIDN0/GPIO25) ↔ U4.7 (TK19/AIN9) | MIPI lane 0N shared with touch MCU P1.4 and connector P1.4 — display and that touch channel are mutually exclusive. |
| 2 | U6.66/67 (MIPID3/LVDS4/GPIO33/34) ↔ U10.1/4 (RS485 RX/TX) | MIPI lanes 3N/3P doubled as RS485 — cannot enable 4-lane MIPI and RS485 at once. Likely 2-lane display config; confirm panel. |
| 3 | U6.59 (MIPIDP0/GPIO26) | Net name is literally "59", no endpoint — lane 0P unconnected; suggests 1/2-lane or LVDS single-ended variant. *(confirm with panel schematic)* |
| 4 | U6.32 (GPIO10/BOOT_CFG1) ↔ U8.6 (QSPI SCK) | Boot strapping pin also used as QSPI clock — JP2 must set correct boot source at reset; avoid toggling. |
| 5 | U6.39/40 (OSCIO/OSCI) ↔ Y2 (26 MHz?) + Y3 (32.768 kHz) | Two crystals on RTC pins — verify which is RTC vs RF reference; driving both loads may detune. |
| 6 | USB (U6.18/19) vs QSPI/RF | ITE boot may prioritize USB download vs QSPI — check BOOT_CFG1. |
| 7 | R21/R24/R26 = NC, R36/R59 = NC-ish (`10K/NC`, `1K5%/NC`) | NC/DNP parts — no BOM population assumption; verify before assuming BUS pull paths or LED divider. |
| 8 | `=Value` placeholders: C41/C44/C45/C57/C58/C59/C60/C61, R23/R25/R28/R52 | Unresolved values in schematic — BOM must resolve; do not assume. |
| 9 | Multiple regulators U3/U5/U2 all `MP1470`-class, U2 value SGM3752 but footprint MP1470 | **Identity conflict** (value vs footprint) — U2 likely backlight boost, confirm actual part before trusting OVP/EN pinout. |
| 10 | FPC1 pins 1/2 shorted, 4/5 shorted, 6 = GND, 20 = V3.3 | Connector pin pairs tied on-board — confirm with panel pinout before assigning signals; FPC1.8 = display reset (U6.54). |
| 11 | board variants in the folder | `heatpump_v1_1.PcbDoc` also exists — this map is for V1.1(3)(1).PcbDoc + V1.1(4).SchDoc; do not mix revisions. |

---

## 12. Symptom-to-Debug Index (Grounded in Extracted Facts)

| Symptom | Check point (net / pin / part) | Likely cause from facts |
|---|---|---|
| No display / black screen | U6.49 `EN` → Q5 base R74; Q6 gate `NetQ5_3`; `+3.3LED` at JP1.4 | LED rail not enabled — Q5/Q6 chain or SGM3752 U2 off. |
| Display backlight dark but image present | U6.5 `LCD_LED_PWM` → U2.4 EN/PWM; R34/R36 | PWM duty 0 or U2 not boosting. |
| Display reset stuck | U6.54 → FPC1.8 `RST` | Reset line held low; check FPC seating. |
| MIPI lanes dead / partial display | U6.58–67, R9 network (FPC1.13–17), R10/R11 (FPC1.10/11) | Lane count / R9 terminations; lanes 3 shared with RS485 (§11 #2). |
| RS485 no traffic | U6.3 `RS485_RE` → U10.2/3; U6.66 `RS485_RX0`→U10.1; U6.67 `RS485_TX0`→U10.4 | Direction pin or shared MIPI lanes conflict. |
| RF link down | U6.48 `RF42_SCK`/R75, U6.46 `RF42_NSEL`/R77, U6.44 `RF42_NIRQ`→U11.16, U6.45 `RF42_SDN`/R78 | SDN asserted, SPI pulls, or NIRQ not serviced. |
| Touch keys unresponsive | U4 TK pins; K0–K3 (U4.9–12 ↔ U6.50–53); U4.4 RST/C40/R16 | U4 reset or K-link; TK19 on MIPI lane 0 shared (§11 #1). |
| Relay does not click | U6.8–12 `relay5..1` → U9.1–5 → U9.12–16 → K1–K5 coil; `12V` at K*.4 | Drive GPIO, U9 supply U9.9, or 12 V rail. |
| Wrong relay fires | Cross-map relay1→K3, relay2→K4, relay3→K5, relay4→K1, relay5→K2 | Firmware assumed index==K number (§4). |
| 12 V sag / multiple relays drop | 5 coils share `12V`; D2, U9.9 | Inrush — stagger energizing; check D2/12 V capacity. |
| No boot / brick | U6.32 BOOT_CFG1 / JP2 / R79, U8 QSPI U6.26–32, RSTN C56 | Boot strapping wrong or QSPI flash not responds. |
| RTC loses time | U6.41 `VDD33_RTC` via D10/R73, Y3 32.768 kHz C51/C52 | RTC backup diode/backup path or crystal. |
| 24 V load absent | Q1 (P-C2301) gate `NetQ1_1` R29/R30; drain NetD3_2 → D3; `BUS` P1.4/5 | Q1 gate not pulled low, or NC R21/R24/R26 in path. |
| Mains input dead | FUSE1, DB1, R61 MOV, L/N on P2/P4, PE | Fuse open / MOV / bridge — hazardous, power off before probing. |

---

## 13. Design Warnings (bring-up priority)

1. **MIPI/RS485/touch pin sharing** (U6.58/66/67) — lock the display lane config before enabling RS485 or the shared touch channel; a 4-lane MIPI setup will collide with RS485.
2. **Relay cross-map** — relay1→K3 etc. (§4); get this wrong and firmware switches the wrong mains load.
3. **U2 identity conflict** — value SGM3752, footprint MP1470; confirm before trusting backlight OVP/EN behavior.
4. **NC placeholder parts** — R21/R24/R26/R36/R59 NC, and several `=Value` unresolved; do not infer populated BOM from schematic.
5. **board revision** — two PCB revisions in folder; this map is V1.1(3)(1). Keep artifacts revision-tagged.
6. **Mains voltage** — L/N/PE on P2/P4, 12 V/24 V domains present; follow isolation/creepage and discharge before probing.
7. **Boot strapping on QSPI SCK** — U6.32 shared with U8.6; JP2 must be correct at reset.
8. **No LCD segment map needed** — display is FPC MIPI/LVDS TFT, not segment glass; do not apply Step 1d deep parsing here.
---
name: altium-hw-map
description: Extract deterministic hardware facts from Altium Designer / Protel schematics and PCBs, render gated panel layout SVGs with visual rotation self-checks, guide optional segment-LCD parsing, audit jumper/solder-bridge cross-links, and generate firmware-ready HW_MAP.md contracts in Chinese or English.
agent_created: true
---

# Altium Hardware-to-Firmware Mapping Skill (`altium-hw-map`)

## Prerequisites & Environment Setup
- Target Python: **CPython 3.12–3.14** (standard non-free-threaded build).
- Install the pinned `altium-monkey==2026.11.26` in your active virtual environment (`pip install -r requirements.txt`), and verify with `python -c "import altium_monkey; print('ok')"`. Pinning matters: upstream may remove `AltiumDesign.to_json()` after 2026-12-25; these scripts use `to_netlist()` / `from_prjpcb` / `from_schdoc` / `from_pcbdoc`, not `to_json()`.
- Most parsing workflows run headless without an Altium Designer GUI session; `altium-monkey` is licensed under AGPL-3.0 upstream (repository code is MIT; see LICENSE + NOTICE).

## Architecture & Operating Principle
Follow a strict two-layer separation:
1. **Deterministic Mechanical Extraction (`scripts/extract_hw_facts.py`)**: Extract exact components, values, footprints, pin-level nets, and PCB coordinates (`layer`, `x_mil`, `y_mil`, `rotation_deg`) into `RAW_HW_FACTS.json` with zero semantic guessing.
2. **Semantic Synthesis & Verification (LLM)**: Infer electrical polarity, drive topologies, enable/sampling timing, pinmux conflicts, jumper/solder-bridge cross-links, panel orientation, and optional LCD mappings strictly grounded in `RAW_HW_FACTS.json` and confirmed visual/datasheet artifacts.
3. **Strict Pin-to-Net Fidelity**: Copy `pin` ↔ `net` mappings verbatim from `RAW_HW_FACTS.json`. Never reorder or assume sequential numbering (e.g., `MIPI_1P/1N` vs `MIPI_0P/0N`, or `relay1..5` vs `K1..K5`).
4. **Adaptive Output Language (Chinese / English)**:
   - Honor explicit user language requests first (e.g., Chinese, English, or bilingual).
   - Otherwise, automatically match the language of the user's prompt (output `HW_MAP.md` and `LCD_SEG_MAP.md` in Simplified Chinese when prompted in Chinese, and in English when prompted in English).
   - **Preserve Hardware Identifiers Verbatim**: Regardless of prose language, keep all component designators, raw net names, part numbers, original pin names, and `NC`/`DNP` flags exact as extracted—never translate net or pin identifiers.

---

## Step 1: Deterministic Fact Extraction
Run `<SKILL_DIR>/scripts/extract_hw_facts.py` against the target `.PrjPcb`, `.SchDoc`/`.PcbDoc`, or legacy `.Sch`/`.PCB` files to generate `RAW_HW_FACTS.json`. `<SKILL_DIR>` is the absolute path of this skill folder; the agent's own working directory is the user's CAD project, so relative `scripts/...` paths will NOT resolve. It accepts `--pcb PATH`, `--override PATH`, and `--rotate 0|90|180|270`; all paths are supplied via CLI (no hardcoded machine paths). Keep `extract_hw_facts.py` and `render_panel_svg.py` in the same folder—the extractor imports the renderer from beside itself.

- **Input preference**: use the `.PrjPcb` when available. A single `.SchDoc` on a multi-sheet/hierarchical design yields an incomplete netlist (the script emits a warning); supplement with the project file or flag the gap. Legacy `.Sch`/`.PCB` (Protel 99SE) parse via the same `from_schdoc` / `from_pcbdoc` entry points.
- **Path errors are loud**: an explicit `--pcb` / `--override` path that does not exist raises an error; it is never silently skipped.
- **Output fields**: `schematic.duplicate_designators` lists repeated位号. `pin_count` counts CONNECTED pins only (`pin_count_is_connected_only: true`); floating pins may be absent from the upstream netlist, so never assume an NC pin is a missing extraction. `source_file` / `pcb_file` store basenames only.

---

## Step 1b: Gated Panel Layout Visualization & Manual Override (`PANEL_LAYOUT.svg`)
- **Gate Threshold**: Only generate `PANEL_LAYOUT.svg` when user-facing discrete LEDs or 7-segment/dot-matrix LED displays are detected. Do **not** treat LCD glass connectors, Schottky/rectifier diodes, or relays as panel LEDs.
- **Coordinate & Layer Alignment**: Render from the user-facing front view by horizontally mirroring each `BOTTOM`-layer placement individually (`x -> -x` per item) so mixed TOP/BOTTOM boards are correct. Layer strings are normalized (`Bottom Layer` / `BottomLayer` / `BOTTOM` all match). Mirror is a no-op on TOP-layer items.
- **Manual Correction Loop**: If `PANEL_OVERRIDE.json` is provided, apply its label, role, mirror, or `rotation_deg` overrides deterministically. Two override schemas are supported (see `examples/PANEL_OVERRIDE.example.json`): the recommended component-centric form `{"mirror_bottom": bool, "rotation_deg": int, "components": {"<DESIG>": {"label": ..., "role": ...}}}` and the legacy `{"mirror_x", "labels", "roles"}` form (still fully compatible). Roles are normalized in BOTH forms: `indicator`/`led`/`icon` → round icon LED; `digit`/`digit_h`/`digit_v` → segment bars; `key`/`button`/`switch` → key; `hidden` → omit. An explicit role overrides the rotation heuristic and can add a missed part or suppress a false positive. Use `--override PATH` to select the file explicitly; otherwise the one next to `RAW_HW_FACTS.json` is auto-loaded.
- **Rotation Support**: `<SKILL_DIR>/scripts/render_panel_svg.py` supports `--rotate 0|90|180|270` (clockwise), rotating around the unrotated content center and translating the rotated bounding box into the target board frame so elements never clip out of bounds. CLI `--rotate` overrides `rotation_deg` in the override file. `--lang zh|en` selects the SVG's prose language (identifiers are never translated).

---

## Step 1c: Visual Inspection & Rotation Check (When LEDs Are Present)
- Whenever `PANEL_LAYOUT.svg` is generated, inspect the rendered layout visually.
- Check whether digit orientation (e.g., segment A on top, D on bottom), horizontal/vertical segment alignment, left/right key placement, and icon rows match a natural upright reading orientation or the target product mounting.
- If the layout appears upside-down or sideways (requiring `90°`, `180°`, or `270°` clockwise rotation), re-run `<SKILL_DIR>/scripts/render_panel_svg.py --rotate <deg>` (or set `"rotation_deg"` in `PANEL_OVERRIDE.json`), inspect the rotated diagram again to confirm, record the chosen angle in `HW_MAP.md`, and base all left/right/top/bottom spatial descriptions on the confirmed orientation.

---

## Step 1d: Optional Segment-LCD Detection & Guided Deep-Parsing
When raw extraction and initial analysis complete, check whether the board shows **segment/panel LCD characteristics** without a discrete LED/7-segment dot-matrix array—for example:
- Net names or pin names containing `SEG*`, `COM*`, `LCD*`, `VLCD*`, or built-in MCU LCD controller pins, or
- Connectors, footprints, or descriptions mentioning zebra strips (`导电胶条` / `斑马条`), FPC/glass connectors, or LCD glass packages without discrete LED matrices.

If such LCD signs are present (**non-blocking, optional enhancement**):
1. **Offer optional deep parsing**: Let the user know that an LCD interface was detected and ask if they want to provide the LCD drawing/datasheet (such as a `.dwg` export to PNG/JPG/PDF, `.dxf`, or segment truth table/pinout) for deeper segment-level parsing.
2. **If no LCD drawing is provided**: Do **not** block workflow completion. Generate `HW_MAP.md` normally with the complete MCU-to-LCD connector `COM`/`SEG` pin table, multiplexing conflicts, and a note that segment-to-icon bitmasks require the glass datasheet.
3. **If an LCD drawing or segment table is provided**: Perform deep LCD parsing first—cross-checking glass pin numbering order (including reversed `N + 1 - pin` mappings), `COM × SEG` truth tables, separate digit bitmasks for upper/lower rows, icon coordinates, and display orientation—to produce `LCD_SEG_MAP.md` before firmware generation.

---

## Step 2: Deep Hardware-to-Firmware Contract Rules (`HW_MAP.md`)

### Semantic & Netlist Grounding Sub-rules (§1–§4 补充细则)
Apply these four grounding rules while reading `RAW_HW_FACTS.json`, before writing any contract section below:

1. **1-Hop Passive Penetration**: When a signal line passes through a series resistor, ferrite bead, inductor, or divider/current-limit element, penetrate through it to the next-stage key device or net—never stop at the first passive. Trace to the actual destination IC / connector / rail (e.g. `U4.2(CLK) via R21(100K)`, `VBAT → R4(100K 1%) / R5(100K 1%) → ADC`). A branch described only by its first resistor is incomplete.

2. **RC Branch Written Through to the Capacitor**: For RC networks on keys, rotary encoders, reset, sampling, or filter branches, write both ends of the resistor AND the capacitor—never omit the shunt/ground capacitor or the intermediate filter node. Trace source → series element → intermediate net → capacitor, e.g. `/RESET → R100(10K) → NetC101_1 → C101(100nF) → GND`. A resistor-only description hides whether the branch is a debounce filter, a reset delay, or an ADC sampling node.

3. **Parallel-Channel Asymmetry Comparison**: For N identical/similar channels (multiple relays, motor drivers, key/sample channels, LED digits), compare their connections one by one. Actively hunt for index/order mismatches (e.g. `relay1..5` ≠ `K1..K5`, specifically `relay1 → K3`), missing connections, channel-unique components, and parameter differences (unequal resistor/cap values). Explicitly flag index crossover (e.g. `relay1 → K3`), channel-unique parts, and unconnected/unpopulated channels (e.g. nets `/MOT6`, `/MOT7` that exist but have no driver channel). State clearly wherever channels are NOT symmetric and name the missing capability (e.g. "motor 2 has no ADC tap → no current feedback / stall detection").

4. **Component Identity Field Conflicts — Dual Listing**: When a component's `value`, `footprint`, `description`, or `lib_reference` disagree, or when a footprint is shared across different chip functions (e.g. `value=SGM66051-3.3` but `description=SGM6603-3.3`; `U2` labeled `SGM3752` but footprint `MP1470`; `U4`/`U5` sharing one `358/485` footprint for a 485 transceiver and a dual op-amp), list BOTH identifiers side by side and flag the item as hardware/BOM-to-verify. Never silently pick one identifier or assume a cross-chip pinout.

When generating `HW_MAP.md` from `RAW_HW_FACTS.json` (and any confirmed panel/LCD artifacts), include these four engineering-grade sections grounded strictly in extracted facts:

1. **Electrical Polarity & Drive Mode**:
   - Explicitly state active polarity and drive topology for keys/rotary encoders (active-high/low, pull-up/pull-down/floating, RC filters), transistors/MOSFETs/relays/ULN drivers/H-bridges, backlights, and power enables.
   - Include safe power-up/idle states (especially for latching relays, motors, or lines shared with programming pins) and current-sense/filter components.

2. **Power-Up, Enable & Sampling Timing Contracts**:
   - Document enable dependencies and settling order for gated rails, voltage dividers, NTC/sensor bias networks, display drivers, and RF/WiFi/peripheral power domains (including whether an enable must be asserted before sampling/communication and de-asserted afterward to save power).
   - Highlight multi-rail boundaries, isolation diodes/switches, and potential back-powering or logic-level mismatch risks.

3. **Pinmux Conflicts, Jumper/Solder-Bridge Short Points & BOM Caveats**:
   - **Pinmux Conflicts**: Call out shared pins and peripheral conflicts (e.g., UART/I2C/SPI/ADC/PWM/MIPI-LVDS vs Touch/RS485/LCD `COM`-`SEG`/strapping/XTAL/ISP-SWD programming pins) so firmware does not enable mutually conflicting functions simultaneously.
   - **Jumper / Solder-Bridge Audit (`JP` / `J*` / `SB` / `NT` Short Points)**: Consume `RAW_HW_FACTS.json`'s `schematic.jumpers` array first—`extract_hw_facts.py` deterministically classifies candidates by designator (`JP*`/`TMP*`/`JMP*`/`SB*`/`NT*`/`NETTIE*`), jumper footprint/text, or 0-ohm value. Each entry gives `designator`, `footprint`, `matched_by`, `category` (`short_point`, `zero_ohm_link`, or `multi_pin_header`), `pin_count` (connected pins), `physical_pin_count`, `pin_count_is_connected_only`, `pin_nets` (exact `pin` ↔ `net` pairs), and `bridged_nets` (deduped). Tabulate every bridged net pair—especially jumpers shorting power/GND, boot strapping (`BOOT_CFG*`), field buses (`485+`/`485-`), or actuator/ADC lines (`/MOT*`, `EXT_*`), and near-duplicate nets (`/MOT2` vs `//MOT2`). Flag `multi_pin_header` entries separately so they are not misread as intentional short points. Because floating pins may be absent upstream, **spot-check** the source design for `SB*`/`NT*`/0-ohm `R*`/bare 2-pin `J*` not present in `jumpers` and note any you find, rather than assuming the array is exhaustive.
   - **Population / BOM Caveats**: List `NC`/`DNP` parts, unresolved `=Value` placeholders, entries in `schematic.duplicate_designators`, shared footprints (e.g., `358/485`), or schematic-vs-PCB designator mismatches without inventing unverified BOM assumptions. Remember `pin_count` is connected-only; do not diagnose an NC pin from its absence in `pins`.

4. **Symptom-to-Debug Index (Grounded in Extracted Facts)**:
   - Provide a concise troubleshooting lookup table mapping common bring-up/field symptoms (e.g., flashing/programming glitches, noisy or offset ADC readings, display missing/mirrored/wrong segments, RF/WiFi/RS485/actuator/key faults) to exact nets, pins, jumpers, and check points from the extracted facts.
   - Every referenced designator, pin, and net must exist in `RAW_HW_FACTS.json` or confirmed user inputs; mark unverified physical assumptions explicitly.

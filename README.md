# altium-hw-map

[![Tests](https://github.com/larrychenlawrence/altium-hw-map/actions/workflows/tests.yml/badge.svg)](https://github.com/larrychenlawrence/altium-hw-map/actions/workflows/tests.yml)

> **Deterministic Hardware Fact Extraction + LLM Semantic Decision-Making** for Altium Designer / Protel schematics and PCBs — so embedded firmware engineers no longer need to manually trace schematics and PCB layouts before writing drivers or debugging hardware.

**Explain your board once.** The generated `HW_MAP.md` is your board's hardware
contract — drop it in the firmware repo and every agent session after that starts
already knowing your pinout, polarities, and enable sequences, ready to write
drivers. No more re-explaining which IO connects to what, once per chat.

## Why `altium-hw-map`?

Dumping raw schematic or PCB primitives directly into an LLM context often causes hallucinations on pin multiplexing, active polarity, mirrored `BOTTOM`-layer displays, and multi-hop enable dependencies.

`altium-hw-map` separates **mechanical fact extraction** from **semantic hardware reasoning**:

1. **Deterministic Extraction (`scripts/extract_hw_facts.py`)**: Extracts exact component values, footprints, pin-level netlists, and PCB coordinates (`TOP`/`BOTTOM`, `X/Y`, rotation) into `RAW_HW_FACTS.json` without guessing.
2. **Gated Panel SVG Visualization (`scripts/render_panel_svg.py`)**: Automatically generates `PANEL_LAYOUT.svg` when discrete LEDs or 7-segment displays are detected—automatically mirroring `BOTTOM`-layer components to a front-facing view, supporting `PANEL_OVERRIDE.json` corrections, and rotating (`0° / 90° / 180° / 270°`) after visual orientation inspection.
3. **Guided Segment-LCD Deep Parsing**: When `COM`/`SEG`/`LCD` nets or zebra-strip/glass footprints are detected without discrete LED matrices, prompts the user to supply the LCD drawing (`.dwg` image/PDF export, DXF, or segment truth table), parses pin/segment mappings first, and outputs `LCD_SEG_MAP.md` before firmware generation.
4. **Hardware-to-Firmware Contract (`HW_MAP.md`)**: Produces an actionable firmware guide covering electrical polarity & drive topologies, power-up/enable/sampling timing contracts, pinmux & `NC/DNP` population caveats, and a fact-grounded symptom-to-debug lookup table.

---

## Real-World Case Studies

Four sanitized outputs from production boards show the traps this skill surfaces
that a plain netlist dump would miss — relay index ≠ relay designator
(`relay1 -> K3`), MIPI lanes reused as touch I2C, `DIG3` turning out to be
indicator LEDs rather than a third digit, and programming pins shared with a
relay. Start with the [case-study index](examples/CASE_STUDIES_README.md).

---

## Repository Structure

```text
altium-hw-map/
├── LICENSE
├── README.md
├── README.zh-CN.md
├── SKILL.md
├── requirements.txt
├── NOTICE
├── .gitignore
├── scripts/
│   ├── extract_hw_facts.py
│   └── render_panel_svg.py
├── tests/
│   └── test_pure_functions.py
├── .github/workflows/
│   └── tests.yml
└── examples/
    ├── CASE_STUDIES_README.md
    ├── CASE1_N76E616_rotary_thermostat.md
    ├── CASE2_IT9830_slim_thermostat.md
    ├── CASE3_ESP32H2_TRV.md
    ├── CASE4_IT9832_heatpump.md
    ├── PANEL_OVERRIDE.example.json
    ├── RAW_HW_FACTS.example.json
    ├── PANEL_LAYOUT.example.svg
    └── SAMPLE_HW_MAP.md
```

[中文说明](README.zh-CN.md)

---

## Install / Use

This repository is an **agent skill package**. Copy it into your agent's skills
directory (for WorkBuddy: `~/.workbuddy/skills/altium-hw-map/`) or point your agent
at the `SKILL.md` file. The agent reads `SKILL.md` and follows the workflow; you
do not normally run the scripts by hand.

To run the scripts directly (from the repo root; swap `scripts/` for the absolute
`<SKILL_DIR>/scripts/` path if invoking from a CAD project directory):

```bash
python -m pip install -r requirements.txt

# 1. Extract raw facts (also auto-renders PANEL_LAYOUT.svg if LEDs exist)
python scripts/extract_hw_facts.py path/to/project.PrjPcb -o RAW_HW_FACTS.json

# 2. Re-render the panel view with an override file, rotated 180 degrees clockwise
python scripts/render_panel_svg.py RAW_HW_FACTS.json \
    --override PANEL_OVERRIDE.json --rotate 180 --lang zh -o PANEL_LAYOUT.svg
```

The extractor also accepts a single `.SchDoc` / `.PcbDoc` / legacy `.Sch` / `.PCB`,
plus explicit `--pcb PATH`, `--override PATH`, and `--rotate 0|90|180|270` options.
Prefer the `.PrjPcb`: a lone `.SchDoc` from a multi-sheet/hierarchical design can
produce an incomplete netlist (the script warns). All paths come from CLI arguments —
no machine-specific absolute paths are hardcoded, and `source_file` stores only a
basename. An explicit `--pcb` / `--override` path that does not exist is an error,
never silently skipped. Set `HWMAP_DEBUG=1` to surface renderer tracebacks.

See [`examples/SAMPLE_HW_MAP.md`](examples/SAMPLE_HW_MAP.md) for the layout of a
generated contract.

---

## Manual Panel Correction

Drop a `PANEL_OVERRIDE.json` next to `RAW_HW_FACTS.json`, or pass it explicitly with
`--override` (see [`examples/PANEL_OVERRIDE.example.json`](examples/PANEL_OVERRIDE.example.json)):

```json
{
  "mirror_bottom": true,
  "rotation_deg": 90,
  "components": {
    "LED1": { "label": "PWR", "role": "indicator" },
    "SW1": { "label": "MODE", "role": "key" }
  }
}
```

`mirror_bottom` mirrors each BOTTOM-layer placement individually (mixed TOP/BOTTOM
boards stay correct). `rotation_deg` accepts `0 | 90 | 180 | 270` (clockwise);
`--rotate` on the CLI takes precedence. Role tokens are normalised in BOTH schemas:
`indicator`/`led`/`icon` → round icon LED, `digit`/`digit_h`/`digit_v` → segment
bar, `key`/`button`/`switch` → key, `hidden` → omit. An explicit role overrides the
rotation heuristic and can add a missed part or hide a false positive. The legacy
schema (`mirror_x` / `labels` / `roles`) remains fully supported. `--lang zh|en`
selects the SVG prose language (hardware identifiers are never translated).

---

## Requirements

- CPython 3.12–3.14 (standard, non-free-threaded build; isolated venv recommended)
- `altium-monkey==2026.11.26` (pinned to the validated version via `requirements.txt`)

Most parsing workflows run headless without an Altium Designer GUI session.
Pure helper functions can be unit-tested without the dependency:
`python -m unittest discover -s tests -v`.

---

## License

Original code in this repository: MIT — see [LICENSE](LICENSE).
The runtime dependency `altium-monkey` is AGPL-3.0; see [NOTICE](NOTICE). Its terms
apply to that dependency and are not superseded by this MIT license.

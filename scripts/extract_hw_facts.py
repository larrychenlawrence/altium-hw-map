"""Deterministically extract raw hardware facts from Altium / Protel designs.

Design rules:
- Zero semantic guessing: values, nets, pins and identifiers are copied verbatim.
- Only genuine mojibake (GBK bytes misread as Latin-1) is repaired; legitimate
  Latin-1 engineering symbols such as u / degree / plus-minus are preserved.
- The upstream parser is imported lazily in main() so the pure functions below
  can be unit-tested without altium_monkey installed.
"""
import argparse
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path


# Latin-1 characters that legitimately appear in engineering schematics/BOMs.
# They must NOT be re-decoded as GBK (e.g. "4.7uF" -> bogus CJK, "25 C" -> bogus CJK).
_LEGIT_LATIN1 = set("\u00b5\u03bc\u00b0\u00b1\u00d7\u00f7\u03a9\u2103\u2116\u00a7")


def natural_key(val: str):
    parts = re.split(r"(\d+)", str(val or ""))
    return [int(p) if p.isdigit() else p.lower() for p in parts]


def fix_mojibake(s: str) -> str:
    """Repair GBK-as-Latin-1 mojibake, but only when it is unambiguous.

    A string is treated as mojibake only if:
      1. it has >=2 high chars (U+0080..U+00FF) with at least one ADJACENT
         pair (GBK Chinese mojibake comes in byte pairs) and no real CJK yet,
      2. at least one high char is NOT a known-good engineering symbol
         (so "4.7uF" / "25 C" / "+/-5%" / "eclair" are left untouched),
      3. encoding to latin1 then decoding as GBK yields CJK text with no
         control characters.
    Anything uncertain is returned unchanged, preserving the verbatim contract.
    """
    if not s:
        return ""
    high_positions = [i for i, ch in enumerate(s) if 0x80 <= ord(ch) <= 0xFF]
    if len(high_positions) < 2:
        return s
    if not any(b - a == 1 for a, b in zip(high_positions, high_positions[1:])):
        return s  # no adjacent high-byte pair -> not GBK mojibake
    high = [s[i] for i in high_positions]
    if any(ord(ch) > 0xFF for ch in s):  # already has real CJK -> assume correct
        return s
    if all(ch in _LEGIT_LATIN1 for ch in high):  # all legit symbols -> keep verbatim
        return s
    try:
        decoded = s.encode("latin1").decode("gbk")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
    if not any("\u4e00" <= ch <= "\u9fff" for ch in decoded):
        return s
    if any(ord(ch) < 0x20 for ch in decoded):
        return s
    return decoded


def parse_mils(val) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return round(float(val), 2)
    m = re.match(r"^\s*([+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?)\s*(mil|mils|mm)?\s*$", str(val), re.I)
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "mil").lower()
    return round(num / 0.0254 if unit == "mm" else num, 2)


def _footprint_pin_count(fp: str) -> int | None:
    """Best-effort physical pin count from a connector/jumper footprint name."""
    f = (fp or "").upper()
    for pat in (r"CONN_01X(\d+)", r"0?1X(\d+)", r"PIN(\d+)"):
        m = re.search(pat, f)
        if m:
            return int(m.group(1))
    return None


def classify_jumpers(sorted_comps: list[dict]) -> list[dict]:
    """Deterministically classify jumper/solder-bridge parts and the nets they bridge.

    Detection uses designator tokens (JP/TMP/JMP/SB/NT/NETTIE), then explicit
    jumper tokens in footprint / lib_reference / description, then 0-ohm links.
    Plain J<n> connectors and free-text "short" matches are only accepted for
    <=2-pin parts, so multi-pin headers and relays are not misclassified.

    `pin_nets` lists CONNECTED pins only; `pin_count_is_connected_only` marks
    that floating pins may be absent from the upstream netlist.
    """
    designator_tokens = (
        r"(?:JP|TMP|JMP)\d*[A-Z]?",
        r"SB\d*[A-Z]?",
        r"(?:NT|NETTIE)\d*[A-Z]?",
    )
    text_tokens = (
        "JUMPER", "JUMP", "跳线", "焊桥", "SOLDER BRIDGE", "SOLDER_BRIDGE",
        "SOLDERJUMPER", "NET TIE", "NETTIE", "短接",
    )
    zero_ohm_tokens = ("0R", "0 OHM", "0OHM", "0\u03a9", "零欧")
    jumpers = []
    for comp in sorted_comps:
        desig = (comp.get("designator") or "").strip().upper()
        fp = (comp.get("footprint") or "").strip().upper()
        lib_ref = (comp.get("lib_reference") or "").strip().upper()
        desc = (comp.get("description") or "").strip().upper()
        val = (comp.get("value") or "").strip().upper()
        text = f"{fp} {lib_ref} {desc}"

        pin_nets = [
            {
                "pin": str(p.get("pin", "") or ""),
                "pin_name": str(p.get("pin_name", "") or ""),
                "net": str(p.get("net", "") or ""),
            }
            for p in (comp.get("pins") or [])
            if p.get("net")
        ]
        bridged = []
        for entry in pin_nets:
            if entry["net"] not in bridged:
                bridged.append(entry["net"])

        connected = len(pin_nets)
        fp_pins = _footprint_pin_count(fp)
        # Physical pin count from footprint when available; else connected count.
        total_pins = fp_pins if fp_pins else connected

        matched_by = None
        category = None
        if any(re.fullmatch(tok, desig) for tok in designator_tokens):
            matched_by = "designator"
        elif re.fullmatch(r"J\d+", desig) and any(t in text for t in text_tokens):
            matched_by = "designator+footprint/text"
        elif any(t in text for t in text_tokens) and total_pins <= 2:
            matched_by = "footprint/text"
        elif any(t in val for t in zero_ohm_tokens) and connected >= 2 and total_pins <= 2:
            matched_by = "value(0-ohm)"
            category = "zero_ohm_link"
        if not matched_by:
            continue
        if category is None:
            category = "short_point" if total_pins <= 2 else "multi_pin_header"

        jumpers.append({
            "designator": comp.get("designator"),
            "footprint": comp.get("footprint", ""),
            "value": comp.get("value", ""),
            "matched_by": matched_by,
            "category": category,
            "pin_count": connected,
            "physical_pin_count": fp_pins,
            "pin_count_is_connected_only": True,
            "pin_nets": pin_nets,
            "bridged_nets": bridged,
        })
    return jumpers


def _layer_name(layer) -> str:
    """Normalise a layer value to 'TOP' / 'BOTTOM' / stripped raw string."""
    s = str(layer or "").upper().replace(" ", "").replace("_", "")
    if "BOTTOM" in s:
        return "BOTTOM"
    if "TOP" in s:
        return "TOP"
    return str(layer or "").strip()


def extract_schematic_facts(design) -> dict:
    components = {}
    duplicate_designators = []
    for c in getattr(design, "components", []) or []:
        desig = str(getattr(c, "designator", "") or "").strip()
        if not desig:
            continue
        comment = str(getattr(c, "comment", "") or "").strip()
        lib_ref = str(getattr(c, "lib_reference", "") or getattr(c, "source_lib_reference", "") or "").strip()
        desc = str(getattr(c, "description", "") or "").strip()
        params = getattr(c, "parameters", None) or {}
        clean_params = {}
        if isinstance(params, dict):
            for k, v in params.items():
                if v is not None and str(v).strip():
                    clean_params[str(k)] = fix_mojibake(str(v).strip())

        val = ""
        for k in ("Value", "VALUE", "Part Number", "Comment"):
            if clean_params.get(k):
                val = clean_params[k]
                break
        if not val:
            val = fix_mojibake(comment if comment and comment != "*" else lib_ref)

        if desig in components:
            # Do not silently overwrite duplicate designators (M6): SKILL.md
            # asks the LLM to report them, so keep an explicit record.
            duplicate_designators.append(desig)

        components[desig] = {
            "designator": desig,
            "value": val,
            "lib_reference": fix_mojibake(lib_ref),
            "description": fix_mojibake(desc),
            "footprint": fix_mojibake(str(getattr(c, "footprint", "") or "").strip()),
            "parameters": clean_params,
            "pins": [],
        }

    netlist = design.to_netlist()
    nets = []
    seen_comp_pins = defaultdict(set)

    for net in getattr(netlist, "nets", []) or []:
        nname = fix_mojibake(str(getattr(net, "name", "") or "(UNNAMED)"))
        endpoints = []
        for t in getattr(net, "terminals", []) or []:
            d = str(getattr(t, "designator", "") or "").strip()
            p = str(getattr(t, "pin", "") or "").strip()
            pn = fix_mojibake(str(getattr(t, "pin_name", "") or "").strip())
            if not d:
                continue
            endpoints.append({
                "designator": d,
                "pin": p,
                "pin_name": pn,
            })
            if d in components and p not in seen_comp_pins[d]:
                seen_comp_pins[d].add(p)
                components[d]["pins"].append({
                    "pin": p,
                    "pin_name": pn,
                    "net": nname,
                })

        endpoints.sort(key=lambda x: (natural_key(x["designator"]), natural_key(x["pin"])))
        nets.append({
            "name": nname,
            "endpoint_count": len(endpoints),
            "endpoints": endpoints,
        })

    for d in components:
        components[d]["pins"].sort(key=lambda x: natural_key(x["pin"]))
        # This counts CONNECTED pins only. Floating pins may be absent from the
        # upstream netlist; see pin_count_is_connected_only (M5).
        components[d]["pin_count"] = len(components[d]["pins"])
        components[d]["pin_count_is_connected_only"] = True

    sorted_comps = [components[k] for k in sorted(components.keys(), key=natural_key)]
    nets.sort(key=lambda x: natural_key(x["name"]))
    jumpers = classify_jumpers(sorted_comps)

    return {
        "component_count": len(sorted_comps),
        "net_count": len(nets),
        "jumper_count": len(jumpers),
        "duplicate_designators": sorted(set(duplicate_designators), key=natural_key),
        "components": sorted_comps,
        "nets": nets,
        "jumpers": jumpers,
    }


def extract_pcb_facts(pcbdoc) -> dict:
    placements = []
    for c in getattr(pcbdoc, "components", []) or []:
        desig = str(getattr(c, "designator", "") or "").strip()
        if not desig:
            continue
        rot_raw = getattr(c, "rotation", None)
        if rot_raw is None or (isinstance(rot_raw, str) and not rot_raw.strip()):
            rot = None
        else:
            try:
                rot = round(float(rot_raw), 1)  # 0 / 0.0 now preserved as 0.0
            except (TypeError, ValueError):
                rot = str(rot_raw).strip() or None

        placements.append({
            "designator": desig,
            "layer": _layer_name(getattr(c, "layer", "") or ""),
            "x_mil": parse_mils(getattr(c, "x", None)),
            "y_mil": parse_mils(getattr(c, "y", None)),
            "rotation_deg": rot,
            "footprint": fix_mojibake(str(getattr(c, "footprint", "") or "").strip()),
            "lib_reference": fix_mojibake(str(getattr(c, "source_lib_reference", "") or "").strip()),
            "description": fix_mojibake(str(getattr(c, "description", "") or "").strip()),
        })

    placements.sort(key=lambda x: natural_key(x["designator"]))
    return {
        "placement_count": len(placements),
        "placements": placements,
    }


def main():
    import altium_monkey as am  # lazy import: pure functions stay unit-testable

    parser = argparse.ArgumentParser(description="Deterministically extract raw hardware facts from Altium files to JSON.")
    parser.add_argument("input_path", help="Path to .SchDoc/.PrjPcb/.PcbDoc or legacy Protel .Sch/.PCB")
    parser.add_argument("--pcb", default="", help="Optional path to associated .PcbDoc")
    parser.add_argument("-o", "--output", default="", help="Output JSON path (default: RAW_HW_FACTS.json)")
    parser.add_argument("--override", default="", help="Optional PANEL_OVERRIDE.json path for panel rendering")
    parser.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=None,
                        help="Clockwise rotation applied to the auto-rendered PANEL_LAYOUT.svg")
    args = parser.parse_args()

    in_path = Path(args.input_path)
    if not in_path.exists():
        raise FileNotFoundError(f"Input file not found: {in_path}")

    # Explicit user paths must not be silently ignored (M8).
    explicit_pcb = Path(args.pcb) if args.pcb else None
    if explicit_pcb and not explicit_pcb.exists():
        raise FileNotFoundError(f"--pcb file not found: {explicit_pcb}")
    explicit_override = Path(args.override) if args.override else None
    if explicit_override and not explicit_override.exists():
        raise FileNotFoundError(f"--override file not found: {explicit_override}")

    suffix = in_path.suffix.lower()
    payload = {
        "source_file": in_path.name,  # basename only: never leak local paths (m4)
        "schematic": None,
        "pcb": None,
    }
    pcb_path = explicit_pcb

    if suffix in (".prjpcb", ".schdoc", ".sch"):
        if suffix == ".schdoc":
            print("WARNING: a single .SchDoc may yield an incomplete netlist for "
                  "multi-sheet/hierarchical designs; prefer the .PrjPcb when available.",
                  file=sys.stderr)
        design = (
            am.AltiumDesign.from_prjpcb(str(in_path))
            if suffix == ".prjpcb"
            else am.AltiumDesign.from_schdoc(str(in_path))
        )
        payload["schematic"] = extract_schematic_facts(design)
        if not pcb_path and getattr(design, "pcbdoc", None) is not None:
            fp = getattr(design.pcbdoc, "filepath", None)
            if fp and Path(fp).exists():
                pcb_path = Path(fp)
    elif suffix in (".pcbdoc", ".pcb"):
        pcb_path = pcb_path or in_path
    else:
        raise ValueError(f"Unsupported file extension: {suffix}")

    if pcb_path and pcb_path.exists():
        p_design = am.AltiumDesign.from_pcbdoc(str(pcb_path))
        payload["pcb_file"] = pcb_path.name
        payload["pcb"] = extract_pcb_facts(p_design.pcbdoc)

    out_path = Path(args.output) if args.output else in_path.with_name("RAW_HW_FACTS.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)  # m5
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Extracted raw hardware facts to: {out_path}")

    try:
        from render_panel_svg import _normalize_overrides, generate_panel_svg

        ov = None
        override_path = explicit_override or out_path.with_name("PANEL_OVERRIDE.json")
        if override_path.exists():
            ov = json.loads(override_path.read_text(encoding="utf-8"))
        ov = _normalize_overrides(ov)
        if args.rotate is not None:
            ov["rotation_deg"] = args.rotate
        svg_path = generate_panel_svg(payload, out_path.with_name("PANEL_LAYOUT.svg"), overrides=ov)
        if svg_path:
            print(f"Generated panel layout SVG: {svg_path}")
    except Exception as exc:  # never let the optional renderer break extraction
        if os.environ.get("HWMAP_DEBUG"):
            raise
        print(f"Panel SVG skipped ({exc})", file=sys.stderr)


if __name__ == "__main__":
    main()

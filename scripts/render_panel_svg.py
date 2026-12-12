"""Render a front-panel LED/key layout SVG from RAW_HW_FACTS.json.

Pure standard library, zero extra dependencies. Used by extract_hw_facts.py and
can also be invoked standalone:

    python render_panel_svg.py RAW_HW_FACTS.json

Auto-loads PANEL_OVERRIDE.json next to the FACTS file (or --override path) when
`overrides` is None. SVG prose follows the `lang` setting (zh / en).
"""

import argparse
import html
import json
import math
import re
from pathlib import Path


# Canonical role tokens. Friendly aliases collapse to the renderer's primitives.
_ROLE_ALIASES = {
    "icon": "icon", "indicator": "icon", "led": "icon", "lamp": "icon",
    "digit": "digit", "digit_h": "digit_h", "digit_v": "digit_v",
    "seg": "digit", "bar": "digit", "bar_h": "digit_h", "bar_v": "digit_v",
    "key": "key", "button": "key", "switch": "key",
    "hidden": "hidden", "hide": "hidden", "none": "hidden",
}


def _norm_role(value) -> str | None:
    if value is None:
        return None
    token = str(value).strip().lower()
    return _ROLE_ALIASES.get(token, token)


def _rotate_point(x: float, y: float, cx: float, cy: float, angle_deg: int) -> tuple[float, float]:
    """Clockwise rotation about (cx, cy); SVG Y grows downward."""
    ang = angle_deg % 360
    if ang == 0:
        return x, y
    rad = math.radians(ang)
    dx, dy = x - cx, y - cy
    rx = dx * math.cos(rad) - dy * math.sin(rad)
    ry = dx * math.sin(rad) + dy * math.cos(rad)
    return cx + rx, cy + ry


def _load_override(path: str | Path | None) -> dict | None:
    if not path:
        return None
    ov_path = Path(path)
    if not ov_path.exists():
        return None
    try:
        return json.loads(ov_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _normalize_overrides(ov: dict | None) -> dict:
    """Normalize both override schemas into the renderer's internal schema.

    Legacy schema (still fully supported):
        {"mirror_x": bool, "rotation_deg": int,
         "labels": {desig: text}, "roles": {desig: role}}

    Component-centric schema (recommended, examples/PANEL_OVERRIDE.example.json):
        {"mirror_bottom": bool, "rotation_deg": int,
         "components": {desig: {"label": text, "role": role}}}

    `mirror_bottom` aliases `mirror_x`. Role aliases are normalised for BOTH
    schemas (M4): indicator/led -> icon, button/switch -> key, etc.
    """
    if ov is None:
        src = {}
    elif isinstance(ov, dict):
        src = dict(ov)
    else:
        raise ValueError("PANEL_OVERRIDE must be a JSON object, got "
                         f"{type(ov).__name__}")

    out: dict = {}
    if "mirror_x" in src:
        out["mirror_x"] = bool(src["mirror_x"])
    elif "mirror_bottom" in src:
        out["mirror_x"] = bool(src["mirror_bottom"])

    if "rotation_deg" in src:
        out["rotation_deg"] = src["rotation_deg"]
    if "lang" in src:
        out["lang"] = str(src["lang"]).strip().lower()

    labels = {str(k): str(v) for k, v in (src.get("labels") or {}).items()} \
        if isinstance(src.get("labels"), dict) else {}
    roles: dict[str, str] = {}
    legacy_roles = src.get("roles")
    if isinstance(legacy_roles, dict):
        for k, v in legacy_roles.items():
            norm = _norm_role(v)
            if norm:
                roles[str(k)] = norm
    components = src.get("components")
    if isinstance(components, dict):
        for desig, entry in components.items():
            if not isinstance(entry, dict):
                continue
            if "label" in entry:
                labels[str(desig)] = str(entry["label"])
            if "role" in entry:
                norm = _norm_role(entry["role"])
                if norm:
                    roles[str(desig)] = norm
    if labels:
        out["labels"] = labels
    if roles:
        out["roles"] = roles
    return out


def _is_bottom(layer) -> bool:
    s = str(layer or "").upper().replace(" ", "").replace("_", "")
    return "BOTTOM" in s


def _is_led_item(comp_meta: dict, placement: dict) -> bool:
    desig = (placement.get("designator") or "").upper()
    fp = (placement.get("footprint") or "").upper()
    lib_ref = (comp_meta.get("lib_reference") or placement.get("lib_reference") or "").upper()
    val = (comp_meta.get("value") or "").upper()
    desc = (comp_meta.get("description") or placement.get("description") or "").upper()
    identity = f"{fp} {lib_ref} {val} {desc}"

    # LED driver ICs / backlight drivers are not panel LEDs (M11).
    if any(t in identity for t in ("DRIVER", "DRV", "BACKLIGHT", "背光驱动", "升压驱动")) \
            and not re.match(r"^(D|LED|DS)\d+", desig):
        return False
    if re.match(r"^DS\d+", desig) or "7SEG" in fp or "DOTMATRIX" in fp or "数码管" in desc:
        return True
    if desig.startswith("LED") or "LED" in fp or "LED" in lib_ref or "LED" in val or "发光" in desc:
        return True
    return False


def _is_key_item(comp_meta: dict, placement: dict) -> bool:
    desig = (placement.get("designator") or "").upper()
    fp = (placement.get("footprint") or "").upper()
    lib_ref = (comp_meta.get("lib_reference") or placement.get("lib_reference") or "").upper()
    val = (comp_meta.get("value") or "").upper()
    desc = (comp_meta.get("description") or "").upper()
    identity = f"{fp} {lib_ref} {val} {desc}"

    # Relays / KEYSTONE holders / load switches are not user keys (M11).
    if any(k in identity for k in (
            "RELAY", "HFD", "G5LE", "G6K", "SRD", "JQC", "电磁继电器",
            "KEYSTONE", "LOAD SWITCH", "负载开关")):
        return False
    if re.match(r"^(KEY|SW|BTN)\d+$", desig):
        return True
    if re.match(r"^K\d+$", desig):
        return any(k in identity for k in ("KEY", "SW", "BUTTON", "按键", "轻触"))
    return any(k in identity for k in (
        "SW-PB", "SW_PUSH", "TACT", "BUTTON", "按键", "轻触", "KEY"))


def _is_vertical_rot(rot) -> bool:
    try:
        r = abs(float(rot)) % 180.0
        return 75.0 <= r <= 105.0
    except (TypeError, ValueError):
        return False


def _tr(lang: str, zh: str, en: str) -> str:
    return zh if lang == "zh" else en


def generate_panel_svg(
    facts: dict,
    out_svg_path: str | Path,
    min_leds: int = 1,
    mirror_x: bool | None = None,
    overrides: dict | None = None,
    facts_path: str | Path | None = None,
) -> Path | None:
    """Generate a lightweight front-panel LED/key layout SVG (stdlib only).

    - Emits nothing unless >= `min_leds` positioned LEDs are detected.
    - BOTTOM-layer parts are mirrored per item for a front view; a per-item
      approach (M1) avoids corrupting mixed TOP/BOTTOM boards.
    - `mirror_x`: None/True -> mirror BOTTOM items; False -> mirror nothing.
    - `overrides`: normalized dict (see _normalize_overrides). When None, loads
      PANEL_OVERRIDE.json next to `facts_path` (or the output SVG as fallback).
    - `lang`: 'zh' or 'en', from overrides["lang"] (SVG prose only; hardware
      identifiers are never translated).
    """
    pcb_data = facts.get("pcb") or {}
    placements = pcb_data.get("placements") or []
    if not placements:
        return None

    if overrides is None:
        ov_file = facts_path and Path(facts_path).with_name("PANEL_OVERRIDE.json")
        overrides = _load_override(ov_file) or _load_override(
            Path(out_svg_path).with_name("PANEL_OVERRIDE.json"))
    overrides = _normalize_overrides(overrides)
    lang = "zh" if str(overrides.get("lang", "zh")).startswith("zh") else "en"
    label_overrides = overrides.get("labels") or {}
    forced_roles = overrides.get("roles") or {}

    sch_comps = {
        c["designator"]: c
        for c in ((facts.get("schematic") or {}).get("components") or [])
    }

    # Role overrides are applied FIRST (M3): they can promote a missed part,
    # hide a false positive, or force the shape of a vertical LED.
    leds: list[dict] = []
    keys: list[dict] = []
    for p in placements:
        x, y = p.get("x_mil"), p.get("y_mil")
        if x is None or y is None:
            continue
        desig = p.get("designator", "")
        meta = sch_comps.get(desig, {})
        item = {**p, "meta": meta}
        forced = forced_roles.get(desig)
        if forced == "hidden":
            continue
        if forced == "key":
            keys.append(item)
        elif forced in ("icon", "digit", "digit_h", "digit_v"):
            leds.append(item)
        elif _is_led_item(meta, p):
            leds.append(item)
        elif _is_key_item(meta, p):
            keys.append(item)

    if len(leds) < min_leds:
        return None

    if mirror_x is None:
        mirror_x = bool(overrides.get("mirror_x")) if "mirror_x" in overrides else None

    try:
        rot_deg = int(overrides.get("rotation_deg", 0)) % 360
    except (TypeError, ValueError):
        rot_deg = 0
    if rot_deg not in (0, 90, 180, 270):
        rot_deg = 0
    swap_wh = rot_deg in (90, 270)

    def item_mirror(item: dict) -> bool:
        if mirror_x is False:
            return False
        # None (auto) and True both mirror BOTTOM-layer items only.
        return _is_bottom(item.get("layer"))

    all_items = leds + keys
    xs = [float(i["x_mil"]) for i in all_items]
    ys = [float(i["y_mil"]) for i in all_items]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    span_x = max(max_x - min_x, 100.0)
    span_y = max(max_y - min_y, 100.0)
    eff_span_x = span_y if swap_wh else span_x
    eff_span_y = span_x if swap_wh else span_y

    margin_x, margin_top, margin_bottom = 90.0, 95.0, 80.0
    scale = min(760.0 / eff_span_x, 460.0 / eff_span_y)
    scale = max(0.35, min(scale, 1.2))

    inner_w = eff_span_x * scale
    inner_h = eff_span_y * scale
    svg_w = inner_w + margin_x * 2
    svg_h = inner_h + margin_top + margin_bottom

    raw_w = span_x * scale
    raw_h = span_y * scale
    raw_cx = margin_x + raw_w / 2.0
    raw_cy = margin_top + raw_h / 2.0

    def _raw_point(item: dict) -> tuple[float, float]:
        x_mil, y_mil = float(item["x_mil"]), float(item["y_mil"])
        nx = (max_x - x_mil) if item_mirror(item) else (x_mil - min_x)
        ny = max_y - y_mil  # SVG Y down, PCB Y up
        return margin_x + nx * scale, margin_top + ny * scale

    def _rot_point(item: dict) -> tuple[float, float]:
        px, py = _raw_point(item)
        return _rotate_point(px, py, raw_cx, raw_cy, rot_deg)

    if rot_deg:
        rot_pts = [_rot_point(i) for i in all_items]
        rx_min, rx_max = min(p[0] for p in rot_pts), max(p[0] for p in rot_pts)
        ry_min, ry_max = min(p[1] for p in rot_pts), max(p[1] for p in rot_pts)
        dx = (margin_x + (inner_w - (rx_max - rx_min)) / 2.0) - rx_min
        dy = (margin_top + (inner_h - (ry_max - ry_min)) / 2.0) - ry_min
    else:
        dx = dy = 0.0

    def map_pt(item: dict) -> tuple[float, float]:
        px, py = _rot_point(item)
        return px + dx, py + dy

    mirrored_view = any(item_mirror(i) for i in all_items)
    if mirrored_view:
        view_title = _tr(lang,
                         "产品正面外观视角（BOTTOM 层已水平镜像）",
                         "Front view (BOTTOM-layer parts mirrored)")
    else:
        view_title = _tr(lang,
                         "PCB 俯视视角（未镜像）",
                         "PCB top view (not mirrored)")
    if rot_deg:
        view_title += _tr(lang, f" | 旋转: {rot_deg}°（顺时针）",
                          f" | rotated {rot_deg} deg (clockwise)")
    src_name = Path(facts.get("source_file", "PCB")).name
    font_stack = '"Segoe UI", "Microsoft YaHei", "DejaVu Sans", sans-serif'

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w:.0f}" height="{svg_h:.0f}" viewBox="0 0 {svg_w:.0f} {svg_h:.0f}">',
        '  <defs>',
        '    <style>',
        '      .bg { fill: #141820; }',
        '      .board { fill: #1e2530; stroke: #384454; stroke-width: 1.5; }',
        f'      .title {{ fill: #f1f5f9; font: bold 15px {font_stack}; }}',
        f'      .sub {{ fill: #94a3b8; font: 12px {font_stack}; }}',
        '      .lbl-led { fill: #fde68a; font: bold 11px Consolas, monospace; text-anchor: middle; }',
        '      .lbl-icon { fill: #7dd3fc; font: bold 11px Consolas, monospace; text-anchor: middle; }',
        '      .lbl-key { fill: #86efac; font: bold 11px Consolas, monospace; text-anchor: middle; }',
        '      .seg-digit { fill: #f97316; stroke: #fed7aa; stroke-width: 1.2; opacity: 0.92; }',
        '      .seg-icon { fill: #0ea5e9; stroke: #bae6fd; stroke-width: 1.2; opacity: 0.92; }',
        '      .key-box { fill: #166534; stroke: #4ade80; stroke-width: 1.5; }',
        '    </style>',
        '  </defs>',
        '  <rect class="bg" x="0" y="0" width="100%" height="100%" />',
        f'  <rect class="board" x="{margin_x - 36:.1f}" y="{margin_top - 32:.1f}" width="{inner_w + 72:.1f}" height="{inner_h + 64:.1f}" rx="12" />',
        f'  <text class="title" x="24" y="30">{html.escape(_tr(lang, "面板 LED 与按键空间排布图", "Panel LED / key layout") + " - " + src_name)}</text>',
        f'  <text class="sub" x="24" y="50">{html.escape(view_title)} | '
        f'{_tr(lang, "LED", "LED")}: {len(leds)} | {_tr(lang, "按键", "Key")}: {len(keys)}</text>',
    ]

    for k in keys:
        desig = k["designator"]
        cx, cy = map_pt(k)
        lbl = html.escape(str(label_overrides.get(desig, desig)))
        kw, kh = (28.0, 44.0) if swap_wh else (44.0, 28.0)
        svg_lines.append(
            f'  <rect class="key-box" x="{cx - kw / 2:.1f}" y="{cy - kh / 2:.1f}" width="{kw:.0f}" height="{kh:.0f}" rx="6" />')
        svg_lines.append(f'  <text class="lbl-key" x="{cx:.1f}" y="{cy + 4:.1f}">{lbl}</text>')

    for led in leds:
        desig = led["designator"]
        cx, cy = map_pt(led)
        is_vert = _is_vertical_rot(led.get("rotation_deg"))
        if swap_wh:
            is_vert = not is_vert
        forced = forced_roles.get(desig)
        # Explicit role wins over the rotation heuristic (M3).
        if forced in ("digit_h", "digit_v"):
            is_vert = forced == "digit_v"
        elif forced == "icon":
            is_vert = False
        elif forced == "digit":
            pass  # keep rotation-derived orientation
        lbl = html.escape(str(label_overrides.get(desig, desig)))

        if is_vert:
            svg_lines.append(
                f'  <rect class="seg-digit" x="{cx - 5:.1f}" y="{cy - 18:.1f}" width="10" height="36" rx="4" />')
            svg_lines.append(f'  <text class="lbl-led" x="{cx:.1f}" y="{cy - 22:.1f}">{lbl}</text>')
        elif forced == "icon":
            svg_lines.append(f'  <circle class="seg-icon" cx="{cx:.1f}" cy="{cy:.1f}" r="8" />')
            svg_lines.append(f'  <text class="lbl-icon" x="{cx:.1f}" y="{cy - 12:.1f}">{lbl}</text>')
        else:
            svg_lines.append(
                f'  <rect class="seg-digit" x="{cx - 18:.1f}" y="{cy - 5:.1f}" width="36" height="10" rx="4" />')
            svg_lines.append(f'  <text class="lbl-led" x="{cx:.1f}" y="{cy - 10:.1f}">{lbl}</text>')

    ly = svg_h - 22
    svg_lines.extend([
        f'  <rect class="seg-digit" x="24" y="{ly - 10:.0f}" width="18" height="8" rx="3" />',
        f'  <text class="sub" x="48" y="{ly - 2:.0f}">{html.escape(_tr(lang, "水平/垂直 LED 段", "LED segments"))}</text>',
        f'  <circle class="seg-icon" cx="175" cy="{ly - 6:.0f}" r="5" />',
        f'  <text class="sub" x="186" y="{ly - 2:.0f}">{html.escape(_tr(lang, "独立图标灯", "Icon LED"))}</text>',
        f'  <rect class="key-box" x="275" y="{ly - 12:.0f}" width="18" height="12" rx="3" />',
        f'  <text class="sub" x="299" y="{ly - 2:.0f}">{html.escape(_tr(lang, "按键", "Key"))}</text>',
        f'  <text class="sub" x="{svg_w - 24:.0f}" y="{ly - 2:.0f}" text-anchor="end">'
        f'{html.escape(_tr(lang, "支持 PANEL_OVERRIDE.json 人工校正重绘", "PANEL_OVERRIDE.json corrections supported"))}</text>',
        '</svg>',
    ])

    out_path = Path(out_svg_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(svg_lines) + "\n", encoding="utf-8")
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Render front-panel LED/key layout SVG.")
    ap.add_argument("facts_file", type=Path, help="Path to RAW_HW_FACTS.json")
    ap.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=None,
                    help="Clockwise rotation; overrides rotation_deg in PANEL_OVERRIDE.json")
    ap.add_argument("--override", type=Path, default=None,
                    help="PANEL_OVERRIDE.json path (default: next to the facts file)")
    ap.add_argument("--lang", choices=["zh", "en"], default="zh", help="SVG prose language")
    ap.add_argument("-o", "--output", type=Path, default=None,
                    help="Output SVG path (default: PANEL_LAYOUT.svg next to facts file)")
    args = ap.parse_args()

    facts_file = args.facts_file
    data = json.loads(facts_file.read_text(encoding="utf-8"))
    override_file = args.override or facts_file.with_name("PANEL_OVERRIDE.json")
    if args.override and not override_file.exists():
        raise FileNotFoundError(f"--override file not found: {override_file}")
    ov = _load_override(override_file)
    if args.rotate is not None:
        ov = ov or {}
        ov["rotation_deg"] = args.rotate
    ov = _normalize_overrides(ov)
    ov["lang"] = args.lang
    out = args.output or facts_file.with_name("PANEL_LAYOUT.svg")
    res = generate_panel_svg(data, out, overrides=ov, facts_path=facts_file)
    print(f"Generated: {res}" if res else "Skipped: no LEDs detected.")

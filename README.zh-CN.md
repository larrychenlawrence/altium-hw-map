# altium-hw-map

[![Tests](https://github.com/larrychenlawrence/altium-hw-map/actions/workflows/tests.yml/badge.svg)](https://github.com/larrychenlawrence/altium-hw-map/actions/workflows/tests.yml)

> **Python 确定性机械抽数 + 大模型语义决策** 的 Altium / Protel 硬件解析 Skill —— 让嵌入式单片机工程师不用反复翻看原理图和 PCB 图，就能让 AI 对整块板子的硬件契约了如指掌。

**原理图只讲一次。** 生成的 `HW_MAP.md` 就是这块板子的硬件说明书——把它放进固件仓库，之后任何 AI 拿到这个文件立刻就能开工写驱动：哪个 IO 接了什么、极性如何、使能顺序怎样，全在里面，不用你每开一个新会话就再口头交代一遍。

## 核心设计理念

直接把原始原理图或 PCB 图元全量塞进大模型上下文，极易在引脚复用、有效电平极性、`BOTTOM` 层视角镜像、多级使能时序等细节上产生幻觉。`altium-hw-map` 将工作流拆为两层：

1. **确定性机械抽数（`scripts/extract_hw_facts.py`）**：零猜测提取元件参数、封装、引脚级网表与 PCB 坐标（`TOP`/`BOTTOM`、`X/Y`、旋转角），输出 `RAW_HW_FACTS.json`。
2. **门控面板 SVG 渲染与旋转自检（`scripts/render_panel_svg.py`）**：仅在检测到独立 LED 或数码管时生成 `PANEL_LAYOUT.svg`；自动对 `BOTTOM` 层元件做水平镜像还原为正面视角，支持 `PANEL_OVERRIDE.json` 人工纠错覆盖，并支持大模型看图自检后按 `0° / 90° / 180° / 270°` 旋转重绘。
3. **段码 LCD 智能识别与深度解析引导**：检测到 `COM`/`SEG`/`LCD` 网络或斑马条（导电胶条）特征且无点阵数码管时，主动提示用户补传 LCD 图纸（`.dwg` 导出的图片/PDF、DXF 或段码真值表），先产出结构化 `LCD_SEG_MAP.md`，再交由大模型编写显示驱动与字库。
4. **面向固件开发的硬件契约（`HW_MAP.md`）**：输出涵盖 **电气极性与驱动方式、上电/使能/采样时序、引脚复用与 NC/DNP 贴片防呆、基于真实网表的现象排障索引** 的完整映射文档。

---

## 真实案例

四份来自量产板的脱敏输出，展示了这个 skill 能挖出、而纯网表倾倒会漏掉的坑：
继电器序号 ≠ 继电器位号（`relay1 -> K3`）、MIPI 差分对复用为触摸 I2C、
`DIG3` 其实是指示灯而不是第三位数码、编程引脚与继电器共用。
入口见[案例索引](examples/CASE_STUDIES_README.md)。

---

## 快速上手

### 1. 安装依赖

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> Linux / macOS 下激活命令改为 `source .venv/bin/activate`。

### 2. 作为 Skill 使用

本仓库是一个**技能包**。把它复制到 Agent 的 skills 目录（WorkBuddy 为 `~/.workbuddy/skills/altium-hw-map/`），或让 Agent 直接读取 `SKILL.md`。Agent 会按 `SKILL.md` 的流程执行，通常不需要手动跑脚本。

### 3. 直接运行脚本

```bash
# 1. 提取原始事实（若存在 LED 会同时自动生成 PANEL_LAYOUT.svg）
python scripts/extract_hw_facts.py path/to/project.PrjPcb -o RAW_HW_FACTS.json

# 2. 带人工校正并重绘面板视图，顺时针旋转 180°
python scripts/render_panel_svg.py RAW_HW_FACTS.json \
    --override PANEL_OVERRIDE.json --rotate 180 --lang zh -o PANEL_LAYOUT.svg
```

从仓库根目录运行时用 `scripts/...`；若从 CAD 工程目录调用，请换成绝对路径 `<SKILL_DIR>/scripts/...`。
提取器也接受单个 `.SchDoc` / `.PcbDoc` / 老式 `.Sch` / `.PCB`，并支持显式传入 `--pcb PATH`、`--override PATH`、`--rotate 0|90|180|270`。优先使用 `.PrjPcb`：单个 `.SchDoc` 在多图纸/层次设计中可能得到不完整的网表（脚本会告警）。所有路径均由命令行参数提供，**不硬编码任何本机绝对路径**，`source_file` 仅存文件名。显式给出的 `--pcb` / `--override` 路径若不存在会直接报错，不会静默跳过。设 `HWMAP_DEBUG=1` 可显示渲染器异常堆栈。

生成的契约长什么样，参见 [`examples/SAMPLE_HW_MAP.md`](examples/SAMPLE_HW_MAP.md)。

### 4. 面板人工校正

在 `RAW_HW_FACTS.json` 同级放置 `PANEL_OVERRIDE.json`，或用 `--override` 显式指定（参见 [`examples/PANEL_OVERRIDE.example.json`](examples/PANEL_OVERRIDE.example.json)）：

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

`mirror_bottom` 逐个对 BOTTOM 层元件做水平镜像（混合 TOP/BOTTOM 的板子也正确）。`rotation_deg` 支持 `0 | 90 | 180 | 270`（顺时针），命令行 `--rotate` 优先于文件配置。两种格式的 role 都会归一化：`indicator`/`led`/`icon` → 圆形图标灯，`digit`/`digit_h`/`digit_v` → 段码条，`key`/`button`/`switch` → 按键，`hidden` → 不绘制。显式 role 优先于旋转推断，还能补画漏检元件或屏蔽误检。旧格式（`mirror_x` / `labels` / `roles`）仍然完全兼容。`--lang zh|en` 选择 SVG 说明文字语言（硬件标识符永不翻译）。

---

## 目录结构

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

[English](README.md)

---

## 环境要求

- CPython 3.12–3.14（标准非 free-threaded 版本，推荐隔离 venv）
- `altium-monkey==2026.11.26`（在 `requirements.txt` 中固定到已验证版本）

大多数解析流程可无头运行，无需启动 Altium Designer GUI。纯函数测试无需该依赖即可运行：
`python -m unittest discover -s tests -v`。

## 许可

本仓库原创代码采用 MIT 许可，详见 [LICENSE](LICENSE)。
运行时依赖 `altium-monkey` 为 AGPL-3.0，详见 [NOTICE](NOTICE)，其条款适用于该依赖本身，不被本 MIT 许可取代。

# Real-World HW_MAP Case Studies

These are **sanitized, real outputs** produced by `altium-hw-map` on production
boards. Client project codes, part-number filenames and product model names have
been removed; every designator, net, pin number and component value is preserved
exactly as extracted. What makes them valuable is not the schematic itself, but
the **non-obvious hardware traps the skill surfaced** that a plain netlist dump
would silently miss.

> Read `SAMPLE_HW_MAP.md` first for the document layout. These four cases show
> what the contract looks like when the skill finds something dangerous.

## The cases

| # | Case | Platform | The find worth reading |
|---|------|----------|------------------------|
| 1 | [`CASE1_N76E616_rotary_thermostat.md`](CASE1_N76E616_rotary_thermostat.md) | N76E616 (8051, Protel 99SE legacy) | Segment LCD + relay share the **ICP programming pins**; programming can toggle the relay. `PIN<->SEG` reverse map on the glass. Schematic vs PCB designator mismatch. |
| 2 | [`CASE2_IT9830_slim_thermostat.md`](CASE2_IT9830_slim_thermostat.md) | IT9830 (ITE ARM SoC) | MIPI lanes 2/3 **doubled as touch I2C/INT/RST** - 4-lane config collides with touch. ULN2003 sink topology. `358/485` footprint sharing. |
| 3 | [`CASE3_ESP32H2_TRV.md`](CASE3_ESP32H2_TRV.md) | ESP32-H2 | **DIG3 is 5 indicator LEDs, not a 3rd digit** - bitmask, never a font pattern. BOTTOM-layer mirror swaps `B<->F` / `C<->E`. Two motors asymmetric: only motor 1 has current ADC. `R20` vs `R20.` duplicate designator. |
| 4 | [`CASE4_IT9832_heatpump.md`](CASE4_IT9832_heatpump.md) | IT9832FN (ITE ARM SoC) | **relay1->K3, relay2->K4 ...** relay index does NOT equal K index - fire the wrong mains load. MIPI lanes 3N/3P reused for RS485. `BOOT_CFG1` strapping on QSPI SCK. |

## What these demonstrate

1. **Pinmux conflict detection** - display lanes vs touch, ICP vs relay, strap vs ADC.
2. **Cross-mapping truth** - relay channel index != relay designator; J3 motor pins are not sequential.
3. **Component identity conflicts** - `value=` vs `description=` part numbers, shared footprints across unrelated functions.
4. **Physical-layer reasoning** - BOTTOM-layer mirroring with segment swap and rotation self-check; DIG3-as-indicators.
5. **Population / BOM caveats** - `nc` resistors, jumpers, duplicate designators like `R20.` that exact-match dedup misses.
6. **Symptom-to-net debug tables** - every row grounded in the extracted facts, physical guesses explicitly marked.

All four are sanitized derivatives. The skill itself works on your own `.PrjPcb` /
`.SchDoc` / `.PcbDoc` (and legacy `.Sch` / `.PCB`) - see the repo README for usage.

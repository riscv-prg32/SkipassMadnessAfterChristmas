# Physics

Everything is integer arithmetic: centimetres, cm/s, cm/s², angles in 1/16 degree and Q12 fractions (4096 = 1). A step lasts 33 ms, whatever the frame rate; the picture is drawn where the time since the last step has taken the rider.

The rider has a velocity vector (along and across the piste) and, separately, a heading. The difference between the two is what makes a carve, a skid or a switch landing.

## On the snow (`glide`)

1. **Load.** `N = g·cosθ + v²·κ`, with κ the curvature of the slope: a dip presses, a crest unloads. When N reaches zero at speed, the vehicle takes off. On a gully wall the bank angle reduces N and gravity pulls back toward the bed.
2. **Gravity** acts in the plane of the snow and is split along and across the heading.
3. **Edges.** Holding the heading needs a sideways force. The edges supply it up to `grip · N`; past that the vehicle skids and keeps only part of the force. So the tightest turn follows from speed, snow and load (`ω ≤ grip·N / v`), and also from the shape of the vehicle (its smallest arc). Braking releases the edges: the vehicle pivots and skids.
4. **Friction** is Coulomb friction on the whole load, edge force included: turning hard costs speed.
5. **Air drag** is `v² / k` with `k = 2m / (ρ·CdA)`, against the whole velocity, sideways skids included. Air density is 1.07 kg/m³ (1700 m, −4 °C).
6. **Pushes** add energy, not speed: `v' = √(v² + 2E/m)`, up to the speed that legs or poles can follow.

| | Ski | Snowboard | Two-seat snow bob |
|---|---|---|---|
| Mass | 80 kg | 78 kg | 130 kg |
| CdA upright / tucked | 0.55 / 0.23 m² | 0.58 / 0.36 m² | 0.50 / 0.36 m² |
| μ groomed / powder / ice | 0.045 / 0.161 / 0.020 | 0.050 / 0.095 / 0.024 | 0.055 / 0.210 / 0.017 |
| Edge grip, groomed (share of N) | 1.15 | 0.95 | 0.57 |
| Tightest arc | 9 m | 7 m | 7.5 m |
| One push | 168 J | 101 J | 234 J |

Masses, areas and coefficients are plausible values chosen for play, not measurements.

## In the air (`fly`, `land`)

A ballistic arc with air drag. Skis and boards can be spun; bobs hardly. At touchdown the velocity is split: the part into the snow is the impact, the part along the slope is kept, so a steep landing turns height into speed and a flat one hurts. Landing too hard, or too far across the direction of travel, is a fall. A board may land backwards.

A snowboard that keeps skidding while its rider leans onto the leading edge catches it and falls. A fallen rider slides on with μ ≈ 0.45 until friction stops them.

## Snow and weather

| | Effect |
|---|---|
| Clear, −4 °C | reference |
| Snowfall | slow, short view, 20% more time |
| Frozen dawn | fast, little grip |
| Sunset | soft spring-like snow: a little slower, a little less grip |
| Night | relit slope, firm snow, short view |

The exact values are in the `COND_` tables in `game.c`.

## Other people

They turn no faster than their own speed allows, and whoever comes from behind gives way, as the skiers' code asks. `autopilot()` predicts where each of them will be when the rider gets there.

## Checks

`tests/host phys` lets every vehicle run down an endless slope of 14, 25 and 39%, upright and tucked, and compares the speed it settles at with `v = √(k·g·(sinθ − μ·cosθ))`. They must agree within 4%; they agree within about 0.3%.

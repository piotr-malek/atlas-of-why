# halves_check: 2026-12-12

Points: `evals/halves_check.yaml` (58 points near the divides, proposed by Claude, awaiting Piotr's confirmation).
Data: HydroBASINS level 12 (as + au + eu regions), Natural Earth 10m marine polygons, `config/seas.yaml`, `config/hydro_overrides.yaml`.

**Result: 57/58 agree (98%); target ≥ 95%.**

## Misses and fixes, in the order found

| Run | Agreement | What was wrong | Fix |
|---|---|---|---|
| 1 | 48/57 (84%) | Java, Bali and southern Sumatra points had no basin: HydroSHEDS files them under its Australasia region (`au`), not Asia | Build from `as` + `au` |
| 2 | 53/57 (93%) | Quetta had no basin: Balochistan is in the HydroSHEDS Europe/Middle East region (`eu`) | Add `eu` |
| 2 | | Pangong Tso computed `indian_ocean`: HydroSHEDS routes the endorheic lake into the Shyok and the Indus | Override → `inland` |
| 2 | | Ubud computed `pacific`: Natural Earth's "Bali Sea" polygon wraps round south of Bali over the Badung Strait (1.1 km from Sanur), which opens to the Indian Ocean | Override for south Bali → `indian_ocean` |
| 3 | 56/57 (98%) | Dieng Plateau: the pin sits on the plateau divide, and HydroBASINS routes that exact spot north to the Java Sea near Kendal (outlet basin at −6.96, 110.04). The label assumed the Serayu, which rises on the same plateau | Kept as a miss; added Wonosobo (Serayu valley) as a clear point |

## Inspected misses (current)

- **Dieng Plateau** (−7.207, 109.907): labelled `indian_ocean`, computed `pacific`. The plateau is the divide itself, so this pin's label is uncertain, not the method. Confirm or move the pin when you review the labels.

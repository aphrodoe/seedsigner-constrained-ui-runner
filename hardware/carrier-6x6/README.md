# Carrier, 6×6 mm switch version

This folder holds a second version of the carrier board. It differs from
[`hardware/carrier/`](../carrier/) only in the switches for the d-pad and KEY1–3 and the
layout around them:

| | `hardware/carrier/` | `hardware/carrier-6x6/` |
|---|---|---|
| Switch | XKB TS-1187A-B-A-B: 5.1 × 5.1 mm, 1.5 mm tall | XKB TS-1102S-B-A-B: 6 × 6 mm, 4.3 mm tall |
| LCSC part | C318884, a JLCPCB Basic part | C480269, a JLCPCB Extended part |
| Footprint | `Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A`, from KiCad's library | `carrier:SW_Push_1P1T_XKB_TS-1102S`, drawn from XKB's land pattern |

Both boards are kept until a small run of each shows which switch works better under a
printed button topper. If the TS-1187A wins, this folder can be deleted. If the TS-1102S
wins, move this folder's project files, `fab/` and `renders/` into `hardware/carrier/` in
place of the TS-1187A's. That folder keeps the shared files listed below.

The two boards share these files:

- **Library:** this folder's library tables point at `hardware/carrier/lib/`, which holds
  the TS-1102S footprint. The TS-1187A footprint comes from KiCad's own library.
- **Connection list and check:** [`connections.md`](../carrier/connections.md) covers both
  boards. To check this one:

  ```
  python3 hardware/carrier/check_netlist.py hardware/carrier-6x6/carrier.kicad_sch
  ```

This folder has its own schematic, board, `fab/` files for JLCPCB, and `renders/`. The
schematic differs from `hardware/carrier/`'s only in the switches' footprint and LCSC
part fields.

The layout differs around the switches. Each switch's pads span 12.0 mm, so LEFT and
RIGHT are turned 90° to fit the 10 mm d-pad spacing. Near KEY1, SCL crosses under the
switch on the back layer.

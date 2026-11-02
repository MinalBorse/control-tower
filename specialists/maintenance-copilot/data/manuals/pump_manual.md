# Centrifugal Pump CP-200: Service Manual

Applies to machines M-01, M-02 and M-07 (machine type: pump).

## 1. Normal operating values

| Sensor | Normal range |
|---|---|
| Bearing temperature | 52 to 58 °C |
| Vibration (velocity, RMS) | 2.0 to 3.0 mm/s |
| Discharge pressure | 5.8 to 6.2 bar |
| Motor current | 17 to 19 A |

Values outside these ranges for more than one hour should be investigated.
A single short spike (one reading) is usually a sensor glitch and not a fault.

## 2. Error code E-4012: Discharge pressure low

**Meaning:** the discharge pressure has dropped below the normal range while the pump is running.

**Most common cause:** a worn or damaged mechanical seal. When the seal leaks, the pump loses pressure and the motor works harder, so motor current often rises by 0.5 to 1.5 A at the same time.

**Other possible causes:**
- Clogged suction strainer (pressure drops quickly, often within hours, not days)
- Air in the suction line (pressure is unstable, jumps up and down)
- Worn impeller (very slow pressure loss over months)

**How to tell them apart:**
- Slow pressure loss over several days + small current increase = mechanical seal leak
- Sudden drop = strainer blockage
- Unstable, noisy pressure = air ingress

**Recommended checks:**
1. Look for liquid drips or a wet area below the seal housing.
2. Check the suction strainer differential pressure.
3. Compare motor current with the normal range.

**Repair:** replace the mechanical seal kit (part number MS-200-K). Typical repair time: 3 hours.

## 3. Error code E-2101: Vibration high

**Meaning:** bearing vibration velocity is above 4.5 mm/s RMS.

**Most common cause:** bearing wear. Worn bearings make vibration rise slowly over days, and bearing temperature usually rises by a few degrees as well.

**Other possible causes:**
- Misalignment between motor and pump (vibration high from the start after a repair)
- Loose mounting bolts (sudden change)
- Cavitation (noise like gravel, pressure unstable)

**Recommended checks:**
1. Measure vibration at the drive-end and non-drive-end bearing.
2. Check bearing temperature with an infrared thermometer.
3. Listen for grinding noise with a stethoscope.

**Repair:** replace both pump bearings (part numbers BRG-6205 and BRG-6206) and check alignment. Typical repair time: 4 hours.

## 4. Spare parts list

| Part | Part number |
|---|---|
| Mechanical seal kit | MS-200-K |
| Drive-end bearing | BRG-6205 |
| Non-drive-end bearing | BRG-6206 |
| Suction strainer | STR-200 |

## 5. Maintenance intervals

- Check seals visually: every week
- Lubricate bearings: every 2,000 operating hours
- Replace mechanical seal: every 16,000 operating hours or when E-4012 appears

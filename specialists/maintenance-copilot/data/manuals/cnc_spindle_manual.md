# CNC Milling Spindle HS-12: Service Manual

Applies to machines M-05 and M-06 (machine type: cnc_spindle).

## 1. Normal operating values

| Sensor | Normal range |
|---|---|
| Spindle temperature | 43 to 47 °C |
| Vibration (velocity, RMS) | 1.5 to 2.1 mm/s |
| Coolant pressure | 4.8 to 5.2 bar |
| Spindle motor current | 11 to 13 A |

## 2. Error code E-2101: Spindle vibration high

**Meaning:** spindle vibration is above 3.0 mm/s RMS.

**Most common cause:** spindle bearing wear. The vibration grows slowly over 1 to 2 weeks, and spindle temperature rises by 2 to 5 °C. If the machine keeps running, the bearings can seize and destroy the spindle shaft, which is a very expensive repair.

**Other possible causes:**
- Unbalanced tool holder (vibration changes when the tool is changed)
- Chips stuck in the tool taper (vibration starts suddenly after a tool change)

**How to tell them apart:** run the spindle without a tool. If vibration stays high, the bearings are the problem.

**Recommended checks:**
1. Run the spindle without a tool at 3 speeds and record vibration.
2. Check the tool taper for chips and damage.
3. Compare spindle temperature with the normal range.

**Repair:** replace the spindle bearing set (part number SB-12-SET). Requires a trained spindle technician. Typical repair time: 6 hours.

**Urgency:** if vibration is above 4.0 mm/s, stop production on this machine until the spindle is checked.

## 3. Error code E-4012: Coolant pressure low

**Meaning:** coolant pressure at the spindle is below 4.6 bar.

**Possible causes:** clogged coolant filter, low coolant level, worn coolant pump.

**Recommended checks:**
1. Check coolant level in the tank.
2. Replace the coolant filter (part number CF-12).

## 4. Spare parts list

| Part | Part number |
|---|---|
| Spindle bearing set | SB-12-SET |
| Coolant filter | CF-12 |
| Tool holder cleaning kit | TH-CLEAN |

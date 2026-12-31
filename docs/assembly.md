# Assembly guide

How to put the gantry together, in order. **Nobody has built it yet**, so expect small surprises and write them down. Parts and drawings are described in [mechanical design](mechanical.md).

- Letters and numbers such as H01 are parts to make: [parts.csv](../hardware/mechanical/out/parts.csv) and [drawings.pdf](../hardware/mechanical/out/drawings.pdf).
- Everything to buy, including screws, is in [bought.csv](../hardware/mechanical/bought.csv).
- X runs along the weld, Y away from the operator, Z up. Left and right are as seen from the door.

> [!WARNING]
> Work without power. The Z column weighs about 10 kg and **sinks by itself** when its brake is open or its motor is off the screw. Put a wooden block under it whenever you touch the Z drive. The mains supply and the cabinet are work for a qualified electrician.

## Tools

Hex keys and a torque driver (1 to 10 Nm), torque wrench (to 40 Nm), a dial indicator with magnetic base, a 300 mm precision square, a straight edge, a spirit level, calipers, a drill with step drill, thread locker (medium strength), an insulation tester (250 V).

| Screw | Tightening torque |
|---|---|
| M3 | 1.1 Nm |
| M4 | 2.7 Nm |
| M5 into a T-nut | 4 Nm |
| M5 steel on steel | 5.5 Nm |
| M6 into aluminium | 8 Nm |
| M6 with its head on glass-epoxy (H02, H03) | 5 Nm |
| M8 steel | 23 Nm |
| M8 collar nuts on the clamp bars | 10 Nm |
| M10 welding return lug | 40 Nm |
| Couplings, clamp collars, chain ends | As the maker says |

Use thread locker on every screw of the moving parts, except those you still have to adjust.

## 1. Frame and table

![Inner frame, table and back plate](images/step1.png)

1. Cut the extrusions to the true lengths in [original.csv](../hardware/mechanical/out/original.csv). Do not trust the lengths in the part names.
2. Drill two 45 mm holes in the aluminium back plate, 628 mm above its lower edge, 70 mm and 652 mm from its left edge. Fit the grommets. The cables leave the moving area here.
3. Bolt the inner frame together, loosely at first. Set the frame on the floor or bench with the feet D02 and level it.
4. Compare the diagonals of every side. Tighten when they agree.
5. Set the table in the middle. Do not bolt it down yet.

| Check | Target |
|---|---|
| Diagonals of each side | Equal within 1 mm |
| Level | 0.5 mm per metre |

## 2. Y axis and bridge

![Bridge, screws, motors and chain bars](images/step2.png)

1. Screw the bars D08 to the top of both side rails. Their front ends are 60 mm behind the front ends of the rails.
2. Bolt down the **left** Y rail. Leave the right one finger-tight.
3. Before you fit each screw, slide on two clamp collars, one on each side of the nut. They are the travel stops and you cannot add them later.
4. Mount the bridge with its rails and the X screw.
5. Push the bridge to the front and to the back several times and tighten the right rail at the end where the bridge stands. The bridge sets the distance between the rails.
6. Fit the motors with the 8 mm couplings. Leave 2 to 3 mm between shaft and screw. Tighten the screw bearings with the nut close to them, first at one end, then at the other.
7. Fit the spacers D04 under the Y home flags.
8. Fit the chain brackets: D01 on the right end of the bridge, D06 on the left. D06 reaches over the X home switch and must not touch it.

| Check | Target |
|---|---|
| Distance between the Y rails, front, middle, back | Equal within 0.1 mm |
| Height of the Y rails | Equal within 0.2 mm |
| Bridge pushed by hand, screws disconnected | No tight spot, under 10 N |
| Screw turned by hand over the whole travel | No tight spot |
| Bridge square to the Y rails | 0.2 mm over its length. The control uses the two home switches to keep it |

## 3. Carriage and Z column

![Carriage, Z column and chain brackets](images/step3.png)

1. Mount the carriage on the bridge.
2. Bolt D05 to the back of the carriage with two M5 x 40. It replaces the original chain mount. The left screw also holds the X home flag D03.
3. Put a block under the column. Fit the Z screw with its two collars, then the motor with brake.
4. Slide the Z flag bracket 110 mm down the column.
5. Bolt D07 to the right side of the column, lower edge 530 mm above the end of the column.
6. Set the collars last. Bring each axis to its software limit ([machine file](../machine/arc_one.yaml)), then clamp the collar 5 mm away from the nut.

| Check | Target |
|---|---|
| Column against a square on the table, over 150 mm of Z, in X and in Y | 0.1 mm |
| Table surface under the indicator, moving X and Y over 250 mm | 0.3 mm. Shim the table, then bolt it down |
| Brake without power | The column does not move when you lean on it with 20 kg |

## 4. Cable chains

![The four cable chains](images/step4.png)

All four chains are the same series with bend radius 75 mm. Y left and Y right have 13 links, X and Z have 11.

1. Fit the end brackets first and drill the holes of D01, D05, D06, D07 and D08 to suit them.
2. Move every axis by hand from end to end with empty chains. Nothing may touch.
3. Fit the shelves, and the dividers in the X and Z chains.

## 5. Torch head

![Torch head](images/head.png)

1. Bond the six pins into H02 and the three balls into H03. Clamp the halves together with the springs while the glue sets, so that all balls sit in their grooves. Glue must not run onto pins or balls.
2. Wire the six pins in series, as the [electrical design](electrical.md) shows. The circuit is closed only when all three balls sit.
3. Bolt H01 to the column, then H02 to H01.
4. Set the lock nuts so that each spring is **20 mm** long. Do not set them by torque.
5. Bolt H04 to H03. Clamp the torch between H04 and H05 so that the wire tip is 15 mm below the nozzle and in line with the centre of the column. 5 Nm is enough if the torch cannot be turned by hand.
6. Mount the scanner on H06 with its two centring rings. Fit H08, the glass, H09 and the splash plate H10.
7. Fit the saddle H11 and clamp the torch cable to it.

| Check | Target |
|---|---|
| Wire tip to column centre in X | 0.5 mm |
| Torch vertical in X and Y | 0.5 degrees |
| Push the torch away ten times, indicator on the nozzle | Returns within 0.1 mm, circuit opens every time |
| Laser line square to X | 0.1 mm over its 24 mm |
| Insulation from torch to column, electronics unplugged | Over 1 megaohm at 250 V |

## 6. Fixture

![Head over the fixture](images/weld.png)

1. Lay F01 on the table, then F02. Its middle is at X 265, Y 280.
2. Bolt it down with the insulating bushes and washers. No bolt may touch F02 without them.
3. Fit the risers F03, the deck F04 and the copper bar F05.
4. Connect the welding return cable to the M10 thread. The touch circuit gets its own M5 screw beside it. Never put both under one screw.

| Check | Target |
|---|---|
| Seam direction against X, indicator along F05 | 0.2 mm over 100 mm |
| Insulation from fixture to table, return cable off | Over 1 megaohm at 250 V |

## 7. Enclosure, cabinet and fume extraction

![Enclosure with cabinet, emergency stop and stack light](images/enclosure.png)

1. Build the outer frame around the machine and bolt both to the floor.
2. Fit the panels from the inside of the frame outwards: back, left (G02 with G03 outside and G10 inside), right (G07 below, G01 above), front, door, roof.
3. The strips G08 and bars G09 go over panel screws that are already there. Take those screws out and use the longer ones.
4. Hang the cabinet on the bars G09 with **two people**: it weighs about 60 kg. Drill its back using the bars as a template.
5. Fit the door lock and check that the key slides in without force.
6. Put the wire feeder on the roof rails. Leave 1.05 m of torch cable free between the roof and the saddle H11.
7. Connect the extractor to the roof collar. Set the airflow switch to 70 Pa.

| Check | Target |
|---|---|
| Emergency stops above the floor | 0.6 to 1.7 m |
| Bright lamp inside, room dark, from all sides | No light visible |
| Airflow in the duct | 650 m3/h, about 10 m/s |
| Air speed at the torch with the extractor on | Under 0.5 m/s, or the shielding gas blows away |

## 8. Cables and hoses

![Bundles in green carry signals, those in red power](images/wiring.png)

1. Order the lengths in [cables.csv](../hardware/mechanical/out/cables.csv). They include 1.2 m inside the cabinet.
2. Lay the cables along the routes in [routes.csv](../hardware/mechanical/out/routes.csv). Signals go through the left chain and the left hole, power through the right.
3. Place the cables in the chains in the order given in [chains.csv](../hardware/mechanical/out/chains.csv). Do not twist them. Fix them at both ends of every chain.
4. Pull a cable into a chain only after it has hung straight for a while.
5. Connect the screens of motor and encoder cables at the cabinet, as the electrical design shows.
6. Tie the thin touch wire to the welding return cable, but keep it apart at the fixture.

| Check | Target |
|---|---|
| All axes moved by hand through the whole travel | No cable pulls, rubs or lifts out of a chain |
| Bend radius in a fixed run | At least 4 times the cable diameter |

## 9. Before the first power-up

- Turn every screw by hand through the whole travel once more.
- Measure the insulation of torch and fixture again.
- Measure the real travel, screw lead, scanner position and torch position, and enter them in the machine file. The control refuses to run without them.
- Follow [LinuxCNC](linuxcnc.md) and [safety](safety.md) from here.

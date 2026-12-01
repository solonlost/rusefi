# CX 2.5: checks before the last good ECU goes in

State of 19 Nov 2026. Three ECUs have lost outputs in this car; unit 330038 is the only one with all outputs intact. Work down the list in order: sections 1 to 6 need no ECU in the car at all, section 7 uses a unit that is already damaged, and only section 8 uses the good one.

Pins are for the wiring of 19 Nov: injectors 1 to 4 on B1, B2, B3, B4; coils 1 to 4 on B10, B11, B13, B15; fuel pump relay B17; idle valve B18; fan relay B8. The main relay is switched by the ignition switch. "Open" means no continuity. Where no value is given, write down what you measure: the comparison between like parts is the test.

## 0. Before any cranking

| ☐ | Check | Good result | Found |
|---|---|---|---|
| ☐ | Spark plugs out, fuel pump relay out, crank a few turns | Nothing comes out of the plug holes | |
| ☐ | Oil: level and smell | Level not risen, no fuel smell | |

## 1. Injectors and their wiring (ECU unplugged, ignition off)

| ☐ | Check | Good result | Found |
|---|---|---|---|
| ☐ | Resistance of each injector, measured at the injector | About 12 Ω or more, all four within 1 Ω of each other. A few ohms means a low-impedance or damaged injector: do not connect it to the ECU | 1: &nbsp;&nbsp;&nbsp; 2: &nbsp;&nbsp;&nbsp; 3: &nbsp;&nbsp;&nbsp; 4: |
| ☐ | Injectors plugged in: plug pins B1, B2, B3, B4 each to the injector +12 V wire | The same value as that injector | |
| ☐ | Injectors unplugged: B1, B2, B3, B4 each to ground | Open | |
| ☐ | Injectors unplugged: B1, B2, B3, B4 each to +12 V | Open | |
| ☐ | Injectors unplugged: B1 to B4 against each other | Open | |
| ☐ | Injectors unplugged: B1 to B4 against the coil pins B10, B11, B13, B15 | Open | |
| ☐ | Repeat the four lines above while moving the loom by hand, most of all at the repaired section | Stays open, no flicker | |
| ☐ | Each injector plug goes to the right pin: injector 1 to B1, 2 to B2, 3 to B3, 4 to B4 | Continuity on the right pin only | |
| ☐ | Old pins B5 and B6 in the plug | No wire left in them | |

## 2. Coils, plugs and their wiring (ECU unplugged)

| ☐ | Check | Good result | Found |
|---|---|---|---|
| ☐ | Plugs fitted | NGK BPR6HS (resistor type) | |
| ☐ | Each plug: terminal on top to centre electrode at the tip | A few kΩ. Near zero is a non-resistor plug | |
| ☐ | Coils unplugged: signal pin (3) of each coil plug to its ECU pin: coil 1 to B10, 2 to B11, 3 to B13, 4 to B15 | Continuity on the right pin only | |
| ☐ | Coils unplugged: B10, B11, B13, B15 each to ground and to +12 V | Open | |
| ☐ | Coils unplugged: B10, B11, B13, B15 against each other | Open | |
| ☐ | Coil plug pins 2 and 4 (the two grounds) to the engine block | Under 0.5 Ω, on both pins of every coil | |
| ☐ | Coil plug pin 1 to the main relay's output terminal | Under 1 Ω | |
| ☐ | The coils' second ground is on the engine, no longer on the ECU sensor ground | Yes | |
| ☐ | Old pins B12 and B14 in the plug | No wire left in them | |

## 3. Relays, idle valve and sensors (ECU unplugged)

| ☐ | Check | Good result | Found |
|---|---|---|---|
| ☐ | Fuel pump relay socket, coil terminal to plug pin B17 | Continuity | |
| ☐ | Jumper plug pin B17 to ground, ignition on, main relay pulled in | Pump relay pulls, pump runs | |
| ☐ | Ignition on (the main relay is switched by the ignition switch, not by the ECU) | Main relay clicks; plug pin A8 then shows battery voltage | |
| ☐ | Resistance of the fan relay coil, if a fan relay is wired to B8 | Above about 50 Ω | |
| ☐ | Idle valve resistance, and its wire to B18 | Note the value; not near zero. Continuity to B18 | |
| ☐ | Ring gear sensor between C16 and C17 | Note the value | |
| ☐ | Stud sensor between C18 and C19 | Same order as the ring gear sensor | |
| ☐ | Move the hand-fitted pins C16 to C19 while measuring | Reading does not jump | |
| ☐ | C16, C17, C18, C19 each to ground | Open | |
| ☐ | Sensor 5 V wires C1, C2, D3, D4 to ground and to +12 V | Not a short to ground; open to +12 V | |
| ☐ | Sensor ground wires C11, C12, C13, D11, D12 to battery negative, ECU unplugged | Open. If they read connected, something on the engine is tied into the sensor ground | |
| ☐ | Coolant sensor on D16 and air sensor on D15, each against sensor ground | A few kΩ when cold, falling as it warms; not open, not zero | |

## 4. Grounds

| ☐ | Check | Good result | Found |
|---|---|---|---|
| ☐ | ECU ground wires A3 and A4 (in the plug) to battery negative | Under 0.5 Ω | |
| ☐ | Engine block to battery negative post | Under 0.5 Ω | |
| ☐ | Body to battery negative post | Under 0.5 Ω | |
| ☐ | Voltage between engine block and battery negative post while cranking (plugs out) | Under 0.5 V | |
| ☐ | Coil power-ground junction to engine block | Under 0.5 Ω | |

## 5. Supply

| ☐ | Check | Good result | Found |
|---|---|---|---|
| ☐ | Battery terminals | Clean, cannot be turned by hand | |
| ☐ | Battery voltage at rest | 12.4 V or more | |
| ☐ | Battery voltage at the posts while cranking (plugs out) | 9.5 V or more | |
| ☐ | Plug pin A7, ignition on and off | Battery voltage when on, 0 V when off | |
| ☐ | Main relay: voltage across its contacts while it carries the load | Under 0.2 V | |
| ☐ | Later, with the engine running: charging voltage at the battery | 13.8 to 14.4 V, steady | |

## 6. The ECUs on the bench (unpowered, USB unplugged)

Meter on diode test or resistance, against ground pin A3. Fill in per unit. Pins of one kind should read alike; near zero is a shorted output. This finds shorts; it cannot prove that an output still switches.

| ☐ | Pins | 330038 | 420039 | 1B0038 |
|---|---|---|---|---|
| ☐ | Injector outputs B1, B2, B3, B4 | | | |
| ☐ | Injector outputs B5, B6 | | broken: B5 | broken: B5, B6 |
| ☐ | Low-side outputs B7, B16, B17, B18 | | about 52 to 100 kΩ | about 52 to 100 kΩ |
| ☐ | Relay outputs B8, B9 | | | |
| ☐ | Coil outputs B10, B11, B13, B15 | | | |
| ☐ | Coil outputs B12, B14 | | | |

## 7. First power-up in the car, with a unit that is already damaged

Use 420039 or 1B0038, not 330038. Laptop on USB with TunerStudio closed, so the ECU can be read and its outputs switched from the laptop.

| ☐ | Check | Good result | Found |
|---|---|---|---|
| ☐ | Startup messages | No "unexpected pin state" error | |
| ☐ | Battery voltage the ECU reads, ignition on | Within 0.3 V of the battery | |
| ☐ | Pump output switched from the laptop for 3 s (B17) | Relay pulls, pump runs | |
| ☐ | Each injector pulsed from the laptop (B1 to B4) | The right injector ticks, and only that one | |
| ☐ | Idle valve test from the laptop (B18) | Valve hums | |
| ☐ | Each coil fired from the laptop with normal short pulses | Spark on the right cylinder | |
| ☐ | Crank 10 s with plugs out while logging | `CX: sync source` 1, 145 teeth per sync, stud position 0.33 to 0.44, cam edge 705 to 706, no warning 335 | |
| ☐ | Switch off, wait, switch on again | Still no startup error | |
| ☐ | After the tests: plugs and smell | No injector held open, no fuel in a cylinder | |

## 8. With the good unit (330038)

| ☐ | Check | Good result | Found |
|---|---|---|---|
| ☐ | Sections 1 to 5 all passed, section 7 passed | Yes | |
| ☐ | Startup messages and battery reading as in section 7 | No error | |
| ☐ | First start on the tune `…_10degree_fixed_timing` (cam input off, so it cannot start without the stud sensor) | Starts; `CX: sync source` 1 | |
| ☐ | Strobe at the fixed 10 deg | Flywheel mark 8 teeth above the bracket (the bracket is at 10 deg after TDC). Note the reading in teeth | |
| ☐ | Load the tune `…_normal_running` | Timing follows the table, about 20 deg at idle | |
| ☐ | Flooded: foot flat to the floor while cranking | No fuel is injected, engine clears | |
| ☐ | Logged warm-up to 80 °C | Idle about 1100 rpm cold, 900 at 60 °C, 850 at 75 °C; no reboot; no warning 335 | |

# CX on rusEFI UAEFI PRO: universal loom guide

Draft 3, 27 Nov 2026. One wiring standard for every CX and every UAEFI PRO unit: four or eight injectors, with or without boost, cable or electronic throttle, with a fan relay, a rev counter signal and a CAN bus. Pins follow the board's own defaults wherever possible.

**Status: a plan. No loom has been built to it yet.** The Untitled Prestige is wired differently today; car 2 is to be the first car built to it (section 9). Decisions and open questions are in section 12.

## 1. The standard at a glance

| Function | Pin | Board default? | Note |
|---|---|---|---|
| Injectors 1 to 6 | B6, B5, B4, B3, B2, B1 | yes | injector N on the board's "injector output N" |
| Injectors 7 and 8 | B8, B9 | no | the board's fan and main relay pins; same driver, no flyback diode |
| Coils 1 to 4 | B15, B14, B12, B11 | yes | 5 V logic signal for coils with built-in output stage |
| Fuel pump relay | B16 | yes | flyback diode on the board |
| Fan relay | B17 | no (default B8) | B8 is needed for injector 7; flyback diode on the board |
| Idle valve | B18 | yes | flyback diode on the board |
| Boost control solenoid | B7 | free output | flyback diode on the board |
| Rev counter signal | B13 | spare coil output | 5 V logic; takes over from the Thomson AEI unit; interface to the instrument still open |
| Throttle motor | A5 (+), A1 (−) | yes | motor output 1; wires in every loom, used once an electronic throttle is fitted |
| Ring gear sensor | C16, C17 | yes | VR input 2 |
| Flywheel stud sensor | C18, C19 | yes | VR input 1 |
| Cam sensor | C5 | yes | Hall input 1 |
| MAP, TPS, IAT, CLT | D9, D13, D15, D16 | yes | |
| Throttle position, second track | C14 | yes | electronic throttle only; wire in every loom |
| Pedal position, two tracks | D6, C4 | yes | electronic pedal only; wires in every loom |
| Wideband lambda | connector E | yes | Bosch LSU 4.9 |
| CAN bus | D7 high, D8 low | yes | |
| Main relay | not on the ECU | | switched by the ignition switch |

All twelve outputs that switch to ground are used. Reserves: one spare coil output (B10) and motor output 2 on connector A (A6, A2).

**Four injectors:** B6, B5, B4, B3. B2, B1, B8 and B9 stay empty.

**Eight injectors on four cylinders (two per cylinder):** first set on B6, B5, B4, B3 for cylinders 1 to 4; second set on B2, B1, B8, B9 for cylinders 1 to 4. The first set is the small injectors, which run alone at idle and light load; the second set is the large ones.

## 2. Three rules that come before any wire

**Rule 1: a unit gets its tune before it meets the loom.** A unit with rusEFI's default settings switches B9 on whenever it has power (its default main relay output) and B8 on when it reads a hot engine (its default fan output). In this standard those two pins carry injectors 8 and 7. A default unit on an eight-injector loom would hold an injector open and fill that cylinder with fuel. So:

- Load the standard tune on the bench, on USB only, and compare the unit with the tune file before it goes near a car. Label the unit.
- On eight-injector cars, give the second injector set its own fuse and fit that fuse only after the unit has been checked in the car.
- On four-injector cars B8 and B9 are empty, so this risk does not exist there.

**Rule 2: no load current through the ECU's grounds.** Coil grounds go to the cylinder head. The ECU's power grounds (A3, A4) go to the main ground point at battery negative. Sensor grounds go only to the ECU's sensor ground pins. On the Untitled Prestige the coils ran without their own power ground until 16 Nov, and three units lost outputs in that period.

**Rule 3: every load on B7, B16, B17 or B18 takes its +12 V from the same switched supply as the ECU.** These four outputs have a diode on the board from the output to the ECU's own +12 V. A load fed from permanent +12 V would feed the ECU through that diode with the ignition off.

## 3. Supply, relays and fuses

| Circuit | Fed from | Feeds |
|---|---|---|
| ECU | main relay, own fuse | A8 (+12 V); A7 (voltage sense) |
| Injectors, first set | main relay, own fuse | +12 V side of injectors 1 to 4 |
| Injectors, second set | main relay, own fuse | +12 V side of injectors 5 to 8 (see rule 1) |
| Coils | main relay, own fuse | pin 1 of each coil |
| Valves and relay coils | main relay, own fuse | idle valve, boost solenoid, coil side of the pump relay and fan relay |
| Fuel pump | battery, own fuse, pump relay contact | fuel pump |
| Radiator fan | battery, own fuse, fan relay contact | fan |
| Lambda heater | the ECU itself | through connector E |

- **Main relay:** pulled in by the ignition switch, as on the Untitled Prestige. The ECU does not control it, which frees B9.
- **Fuse sizes** are not fixed in this draft. They follow from the parts: injector resistance, coil current, pump and fan rating. One fuse per line of the table keeps a fault in one circuit from taking the ECU's supply down.
- **Wire sizes, usual practice, to be adjusted to the parts:** 0.35 to 0.5 mm² for sensor signals, coil signals and CAN; 0.75 mm² for injectors, relay coils and solenoids; 1.5 mm² for coil +12 V and coil grounds; 1.5 to 2.5 mm² for ECU supply and ECU grounds; pump and fan by their current.

## 4. Outputs

### Injectors

- One high-impedance injector per output (about 12 Ω or more). Measure every injector before fitting: all alike, none at a few ohms.
- The eight pins B1 to B6, B8 and B9 use the same driver chip and have no flyback diode, on every board revision from e to f3 according to rusEFI's parts lists. Check the revision printed on a new board anyway.
- Staged injection (a second injector per cylinder) exists in this firmware but has not been run here.
- The wires for the second set are in every loom, also on a car that starts with four injectors. Until the second set is fitted, their plugs are tied back and their fuse is left out.
- Car 2: 4 × 400 cc as the first set and 4 × 1200 cc as the second set in the end. It starts with the 4 × 1200 cc alone on the first set's wires (B6, B5, B4, B3); they move to the second set's wires when the 400 cc injectors and the electronic throttle are fitted. Each stage has its own tune.

### Coils

- The coil outputs give a 5 V logic signal. They suit coils with a built-in output stage, such as the BERU ZSE030 used here. Plain coils would need a separate ignition module.
- ZSE030 plug, from Haltech's wiring note for this coil family: pin 1 = +12 V, pin 2 = ground to the cylinder head, pin 3 = signal from the ECU, pin 4 = ground to the cylinder head.
- Use resistor spark plugs.

### Relays and valves

| Part | Pin | Its other terminal |
|---|---|---|
| Fuel pump relay coil | B16 | switched +12 V (rule 3) |
| Fan relay coil | B17 | switched +12 V (rule 3) |
| Idle valve, two-pin | B18 | switched +12 V (rule 3) |
| Boost control solenoid | B7 | switched +12 V (rule 3) |

The idle valve on the Untitled Prestige is a Bosch 0 280 140 516.

### Rev counter

On the CX the rev counter is fed by the Thomson AEI ignition unit. That unit goes when the ECU drives the coils, so the ECU has to supply the signal instead. B13 is a spare coil output and can carry it (5 V logic). What the AEI unit's output looks like (voltage, pulses per turn), and so whether B13 needs a small adapter, is not yet known. The tune starts with two pulses per turn.

### Electronic throttle and pedal

These wires are run in every loom, also on a car that still has a cable throttle.

| Part | Pins | Also needs |
|---|---|---|
| Throttle motor | A5 (+), A1 (−) | nothing; the two wires twisted together |
| Throttle position, track 1 | D13 | +5 V, sensor ground |
| Throttle position, track 2 | C14 | the same +5 V and ground as track 1 |
| Pedal position, track 1 | D6 | +5 V, sensor ground |
| Pedal position, track 2 | C4 | its own +5 V and sensor ground pin where the pedal has separate pins for the two tracks |

- On a cable-throttle car D13 carries the single throttle potentiometer. The other wires end insulated at the throttle body and at the pedal.
- The tune keeps the electronic throttle switched off until the parts are fitted. With it switched on and no motor connected, the firmware can take the throttle for jammed and limit the engine to 1500 rpm.
- Which motor wire is + is found by test: with the wrong polarity the throttle closes when it should open.
- Usual practice: 1.0 mm² for the motor wires, 0.35 to 0.5 mm² for the sensor wires. Type of throttle body and pedal: not chosen.

## 5. Trigger sensors

| Sensor | Pins | Cable |
|---|---|---|
| Ring gear sensor (145 teeth) | C16 and C17 | twisted pair, shielded |
| Flywheel stud sensor | C18 and C19 | twisted pair, shielded |
| Cam sensor (Hall) | C5, plus +5 V and sensor ground | three wires |
| Shields | C8 | connected at the ECU end only |

- Keep these cables away from coil wiring, injector wiring and the fuel pump relay. On the Untitled Prestige the pump relay switching off put false edges on the ring gear input.
- Which wire of each sensor pair goes to which of its two pins is found by test: a log of a cranking engine shows whether the signal is the right way round.
- The firmware needs all three signals. Check them with the "logcrank" tune before the first start: 145 ring teeth per turn, one stud pulse per turn, one cam pulse per two turns.
- **The trigger angle is set by strobe on each car.** On the Untitled Prestige it is 463.

## 6. Engine sensors

| Sensor | Pin | Also needs |
|---|---|---|
| MAP (external; a 2.5 bar type covers boost) | D9 | +5 V, sensor ground |
| Throttle position (track 1) | D13 | +5 V, sensor ground |
| Throttle position, track 2 (electronic throttle) | C14 | +5 V, sensor ground |
| Pedal position, tracks 1 and 2 (electronic pedal) | D6, C4 | +5 V, sensor ground |
| Intake air temperature | D15 | sensor ground |
| Coolant temperature | D16 | sensor ground |
| Knock sensor | D14 | sensor ground |
| Vehicle speed (Hall) | C7 | supply, sensor ground |
| Exhaust temperature (K type) | C10 (+), C20 (−) | |
| Wideband lambda (LSU 4.9) | connector E | see section 8 |
| Spare analogue inputs | D1, C3, C15 | for oil or fuel pressure |

Sensor +5 V is on C1, C2, D3 and D4. Sensor ground is on C11, C12, C13, D11 and D12.

The turbo engines M25/662 and M25/666 have a knock sensor from the factory. It goes on D14, with a shielded wire. Knock detection is switched off in the tunes until it has been set up on a running engine.

## 7. CAN bus

- D7 is CAN high, D8 is CAN low. Run them as a twisted pair.
- The board has a 120 Ω resistor at its CAN chip (R100 on the revision e parts list). So the ECU is one end of the bus: the far end needs its own 120 Ω, and anything in between has none.
- Bring the bus out on a four-way connector with switched +12 V and ground, so a dash or logger can be plugged in.
- Bus speed and what the ECU sends are settings in the tune.

## 8. Every pin

### Connector A

| Pin | In this standard |
|---|---|
| A1, A5 | motor output 1: throttle motor, A5 (+) and A1 (−); wires in every loom |
| A2, A6 | motor output 2: reserve |
| A3, A4 | power ground, to the main ground point at battery negative |
| A7 | switched +12 V (voltage sense) |
| A8 | +12 V from the main relay |

### Connector B

| Pin | In this standard |
|---|---|
| B1 | injector 6 (second set, cylinder 2) |
| B2 | injector 5 (second set, cylinder 1) |
| B3 | injector 4 |
| B4 | injector 3 |
| B5 | injector 2 |
| B6 | injector 1 |
| B7 | boost control solenoid |
| B8 | injector 7 (second set, cylinder 3) |
| B9 | injector 8 (second set, cylinder 4) |
| B10 | reserve (spare coil output) |
| B11 | coil 4 signal |
| B12 | coil 3 signal |
| B13 | rev counter signal |
| B14 | coil 2 signal |
| B15 | coil 1 signal |
| B16 | fuel pump relay coil |
| B17 | fan relay coil |
| B18 | idle valve |

### Connector C

| Pin | In this standard |
|---|---|
| C1, C2 | sensor +5 V |
| C3 | spare analogue input |
| C4 | pedal position, track 2 (electronic pedal) |
| C5 | cam sensor signal |
| C6 | not used (Hall input 2) |
| C7 | vehicle speed sensor |
| C8 | shields of the two flywheel sensor cables |
| C9 | not used |
| C10 | exhaust temperature + |
| C11, C12, C13 | sensor ground |
| C14 | throttle position, track 2 (electronic throttle) |
| C15 | spare analogue input (fuel pressure) |
| C16, C17 | ring gear sensor |
| C18, C19 | flywheel stud sensor |
| C20 | exhaust temperature − |

### Connector D

| Pin | In this standard |
|---|---|
| D1 | spare analogue input |
| D2 | not used |
| D3, D4 | sensor +5 V |
| D5 | not used |
| D6 | pedal position, track 1 (electronic pedal) |
| D7 | CAN high |
| D8 | CAN low |
| D9 | MAP sensor signal |
| D10 | not used |
| D11, D12 | sensor ground |
| D13 | throttle position signal |
| D14 | knock sensor |
| D15 | intake air temperature |
| D16 | coolant temperature |

### Connector E: Bosch LSU 4.9

| Pin | Sensor pin |
|---|---|
| E1 | 4 (heater +) |
| E2 | 5 (calibration resistor) |
| E3 | 3 (heater −) |
| E4 | 6 |
| E5 | 1 |
| E6 | 2 |

## 9. How the Untitled Prestige differs today

| Function | Standard | The car now |
|---|---|---|
| Injectors 1 to 4 | B6, B5, B4, B3 | B1, B2, B3, B4 |
| Coils 1 to 4 | B15, B14, B12, B11 | B10, B11, B13, B15 |
| Fuel pump relay | B16 | B17 |
| Fan relay | B17 | B8 |

Its tunes match its present wiring. A unit carrying a standard-wiring tune must not go into this car until the loom has been changed, and the other way round.

**Car 2** is to be built to the standard from the start. Its tunes are in the TunerStudio project `CX_CAR2`, in two sets: `4inj-1200` for the start (4 × 1200 cc on B6, B5, B4, B3) and `8inj-400-1200` for later (4 × 400 cc on those pins, the 4 × 1200 cc on B2, B1, B8, B9). Loading the eight-injector tune while the 1200 cc injectors are still on the first set's wires would give three times the fuel: change tune and wiring together.

## 10. Settings that belong to this wiring

| Setting | Value |
|---|---|
| Injector outputs, cylinders 1 to 4 | B6, B5, B4, B3 |
| Second-stage injector outputs, cylinders 1 to 4 (eight-injector cars) | B2, B1, B8, B9 |
| Coil outputs, cylinders 1 to 4 | B15, B14, B12, B11 |
| Fuel pump output | B16 |
| Fan output | **B17** (the default is B8) |
| Main relay output | **none** (the default is B9) |
| Idle valve output | B18 |
| Boost control output | B7, and boost control enabled, on boosted cars |
| Rev counter output | B13, two pulses per turn to start with |
| Electronic throttle | off until fitted; then motor output 1, throttle tracks D13 and C14, pedal tracks D6 and C4 |
| Crank inputs | C17 (ring gear) and C18 (stud); trigger type "Citroen CX 145P1" |
| Cam input | C5 |
| CAN | enabled; speed to suit the dash or logger |

## 11. Building and checking

| ☐ | Step | Good result |
|---|---|---|
| ☐ | Read the revision printed on the board | revision e or later |
| ☐ | Unit on USB only: firmware and standard-wiring tune loaded, compared with the tune file | every setting equal; unit labelled |
| ☐ | Loom, ECU unplugged: each pin to its part | continuity on the right pin only |
| ☐ | Injectors unplugged: each injector wire to ground, to +12 V and to the others | open |
| ☐ | Each injector's resistance | about 12 Ω or more, all alike |
| ☐ | ECU grounds A3 and A4 to battery negative | under 0.5 Ω |
| ☐ | Coil grounds (pins 2 and 4) to the cylinder head; engine to battery negative | under 0.5 Ω |
| ☐ | Ignition on, ECU unplugged: A8 and A7 | battery voltage; 0 V with the ignition off |
| ☐ | First power-up with the injector and coil fuses out | no error at start-up; coolant, air, MAP and throttle read sensibly |
| ☐ | Output tests from the laptop: pump relay, fan relay, idle valve, boost solenoid | each part works, and only that one |
| ☐ | Injector and coil tests from the laptop, fuses in, one at a time | the right injector ticks, the right coil sparks |
| ☐ | Cranking with fuel and spark off | 145 teeth per turn, stud once per turn, cam once per two turns |
| ☐ | Eight-injector cars: second-set fuse in, ignition on, engine stopped | no injector open, no fuel in a cylinder |
| ☐ | Strobe on the fixed 10° tune | timing mark where it belongs; trigger angle set |

## 12. Decisions and open points

**Decided, 27 Nov 2026:** injectors 7 and 8 go on B8 and B9, with rule 1 as the safeguard. The other way, B17 and B18 with their two diodes removed as the rusEFI wiki describes, is not used: those pins are off on a default unit, but it would mean soldering on every unit and moving the idle valve and fan relay.

**Decided, 27 Nov 2026:** the wires for the throttle motor, the second throttle track and the pedal are run in every loom, as are the wires for the second injector set.

Still open:

- **Rev counter:** it is fed by the Thomson AEI unit. Still to find: what that output looks like (voltage, pulses per turn). It can be measured on a car that still runs on the AEI unit.
- **Electronic throttle:** type of throttle body and pedal, and their plugs.
- **Car 2 injectors:** make and type of the 1200 cc and 400 cc injectors, for their opening-time data. At idle the 1200 cc injectors alone give pulses of about half a millisecond, where that data decides the mixture.
- **CAN:** which devices go on the bus, and at what speed.
- **Fuse and wire sizes:** to be fixed from the parts chosen.
- **Units without connectors:** wires soldered into the board need strain relief, and a plug between that pigtail and the car's loom would keep units swappable. Type not chosen.
- **Not yet proven on a car:** B8 and B9 driving injectors, staged injection in this firmware, the rev counter output, CAN, the electronic throttle.

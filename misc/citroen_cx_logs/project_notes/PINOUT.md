# CX 2.5 on rusEFI UAEFI PRO: what is on every ECU pin

State of 27 Nov 2026. In the car: unit **330038** with tune `CX_2026-11-13_isr-hardening_wiring-19nov_normal_running.msq` (trigger angle 463, 660 cc injectors). The wiring is the one of 19 Nov: coils 1 to 4 on B10, B11, B13, B15; injector N on pin BN (B1 to B4); fuel pump relay on B17. The engine idled cleanly on it on 20 Nov with all three trigger sensors working. The other three units are parked until repaired (table at the end).

Board: **UAEFi PRO F7 rev. e**, read off the one unit that was opened (290037).

**Where each line comes from**

- **confirmed**: you told me the wire is there, or the logs prove it (the signal arrives, or the part works).
- **tune**: the ECU is set to use this pin for it. Nobody has confirmed that the loom wire sits there.
- **board**: fixed function of the board (supply, ground, 5 V).
- **free**: nothing assigned in the tune.
- **reserved**: free now, kept for a planned part.

Pin functions and names are from the rusEFI uaEFI connector definition (public source, `firmware/config/boards/hellen/uaefi/connectors`), which the PRO shares; the names match this firmware's own pin list.

## Connector A (8 pins): supply

| Pin | Board function | On this car | Source |
|---|---|---|---|
| A1 | DC motor 1 − (throttle body / stepper) | nothing | free |
| A2 | DC motor 2 − | nothing | free |
| A3 | Power ground | ECU ground, to the main ground point near battery negative | board; you: the ECU is on the main ground point |
| A4 | Power ground | as A3 | board |
| A5 | DC motor 1 + | nothing | free |
| A6 | DC motor 2 + | nothing | free |
| A7 | Battery voltage sense ("Voltage From Key") | switched +12 V; the ECU measures battery voltage here | confirmed (logs: 14.1 V with the engine running) |
| A8 | +12 V supply | +12 V from the main relay | board; confirmed (the ECU runs) |

## Connector B (18 pins): injectors, coils, relays

All injector and "low side" outputs switch to ground. The part's other terminal needs +12 V.

**Outputs for a seventh and eighth injector (not needed on the CX).** On board revision e the six low-side driver chips are all the same part, each with two outputs. **B8 and B9** sit on one such chip and have no flyback diode, exactly like the injector outputs B1 to B6. B17 and B18 use the same chip but have a flyback diode each (D4, D3); the rusEFI wiki says to remove those two diodes to use them as injector outputs. Neither route has been tried on a car here.

| Pin | Board function | On this car | Source |
|---|---|---|---|
| B1 | Injector output 6 | **Injector cylinder 1 (flywheel side)** | you chose the pin (19 Nov); the engine runs on it (20 Nov) |
| B2 | Injector output 5 | **Injector cylinder 2** | as B1 |
| B3 | Injector output 4 | **Injector cylinder 3** | as B1 |
| B4 | Injector output 3 | **Injector cylinder 4** | as B1 |
| B5 | Injector output 2 | nothing | free |
| B6 | Injector output 1 | nothing | free |
| B7 | Low side output 1 / VVT1, flyback diode D2 | nothing now. **Reserved for the boost control solenoid** (engine not boosted yet) | reserved |
| B8 | Fan relay low side, no flyback diode | Radiator fan relay | tune; not confirmed that the relay wire is here |
| B9 | Main relay low side, no flyback diode | nothing: the main relay is switched by the ignition switch, not by the ECU (you, 19 Nov). Still set as main relay output in the tune, which does no harm | free; you |
| B10 | Coil output 6 | **Coil 1 signal (flywheel side)** | you chose the pin (19 Nov); the engine runs on it (20 Nov) |
| B11 | Coil output 4 | **Coil 2 signal** | as B10 |
| B12 | Coil output 3 | nothing | free |
| B13 | Coil output 5 | **Coil 3 signal** | as B10 |
| B14 | Coil output 2 | nothing | free |
| B15 | Coil output 1 | **Coil 4 signal** | as B10 |
| B16 | Low side output 4, flyback diode D5 | nothing (the fuel pump relay was here until 17 Nov) | free |
| B17 | Low side output 3, flyback diode D4 | **Fuel pump relay coil.** Other side of the coil on main-relay +12 V | confirmed (the pump runs: 19 and 20 Nov) |
| B18 | Low side output 2 / idle / VVT2, flyback diode D3 | Idle valve Bosch 0 280 140 516 (2-pin); its other pin on main-relay +12 V | confirmed (28 Oct) |

## Connector C (20 pins): trigger sensors

| Pin | Board function | On this car | Source |
|---|---|---|---|
| C1 | Sensor +5 V | not known which 5 V pin feeds which sensor | board |
| C2 | Sensor +5 V | as C1 | board |
| C3 | Analog input AUX2 | nothing | free |
| C4 | Analog input (pedal 2) | nothing | free |
| C5 | Hall input 1, 4.7 k pull-up | Cam Hall sensor signal | confirmed (you, and the logs: one pulse per two turns, 20 Nov) |
| C6 | Hall input 2 | nothing | free |
| C7 | Hall input 3 / speed sensor | set as vehicle speed input in the tune (board default); not known to be wired | tune |
| C8 | Power ground / VR shield | not known | board |
| C9 | Button input 3 | nothing | free |
| C10 | EGT + | nothing | free |
| C11 | Sensor ground | sensor grounds; not known which sensor is on which pin | board |
| C12 | Sensor ground | as C11 | board |
| C13 | Sensor ground | as C11 | board |
| C14 | Analog input (throttle 2) | nothing | free |
| C15 | Analog input fuel pressure / AUX3 | nothing | free |
| C16 | VR2 + | Ring gear sensor (145 teeth), one wire | confirmed (logs: 145 teeth every turn) |
| C17 | VR2 − | Ring gear sensor, other wire | confirmed (logs) |
| C18 | VR1 + | Flywheel stud sensor, one wire (pins hand-fitted in the pigtail) | confirmed (logs: one pulse every turn on 20 Nov). It was missing on 16 Nov and, unplugged, on 19 Nov |
| C19 | VR1 − | Flywheel stud sensor, other wire | as C18 |
| C20 | EGT − | nothing | free |

## Connector D (16 pins): engine sensors

| Pin | Board function | On this car | Source |
|---|---|---|---|
| D1 | Analog input AUX1 | nothing | free |
| D2 | Button input 1 | nothing | free |
| D3 | Sensor +5 V | not known which 5 V pin feeds which sensor | board |
| D4 | Sensor +5 V | as D3 | board |
| D5 | Digital input / flex fuel | nothing | free |
| D6 | Analog input (pedal 1) | nothing | free |
| D7 | CAN high | nothing | free |
| D8 | CAN low | nothing | free |
| D9 | Analog input MAP | MAP sensor signal (tune: MPX4250 type) | confirmed (about 98 kPa at rest, 37 kPa at idle) |
| D10 | A/C request / button 2 | nothing | free |
| D11 | Sensor ground | sensor grounds; not known which sensor is on which pin | board |
| D12 | Sensor ground | as D11 | board |
| D13 | Analog input TPS1 | Throttle potentiometer wiper (3-wire, calibrated 23 Oct) | confirmed |
| D14 | Knock sensor input | nothing | free |
| D15 | IAT input | Intake air temperature sensor; its other wire on sensor ground | confirmed (23 Oct) |
| D16 | CLT input | Coolant temperature sensor; its other wire on sensor ground | confirmed (23 Oct) |

## Connector E (6 pins): wideband lambda sensor (LSU 4.9)

A Bosch LSU 4.9 is plugged in here (you, 1 Dec). No lambda reading in any log up to 20 Nov: the tune's lambda input was switched off. The tunes of 1 Dec switch it on; they are not on the unit yet.

| Pin | Board function |
|---|---|
| E1 | Heater + (sensor pin 4) |
| E2 | CalR (sensor pin 5) |
| E3 | Heater − (sensor pin 3) |
| E4 | Vs / Un (sensor pin 6) |
| E5 | Ip (sensor pin 1) |
| E6 | Vs/Ip / Vm (sensor pin 2) |

The on-board MAP sensor is not used; the tune reads the sensor on D9.

## Wiring on the car that does not end at an ECU pin

| What | Where it goes | Source |
|---|---|---|
| Main relay | switched by the ignition switch, not by the ECU | you, 19 Nov |
| Coil +12 V (4x BERU ZSE030) | main relay | you, 16 Nov |
| Coil power grounds | joined, then one wire to the chassis ground near battery negative | you, 16 Nov (not connected at all before that day) |
| Coils' second ground | ECU sensor ground | you, 16 Nov. I advised moving it to the engine; not known whether that was done |
| Injector +12 V | not confirmed | |
| Idle valve +12 V | main relay | confirmed 28 Oct |
| Fuel pump relay coil +12 V | main relay | confirmed 28 Oct; measured present 17 Nov |
| Timing light clamp (when strobing) | on the coils' +12 V wire; the light fires at the spark | you, 20 Nov |

## Boost control solenoid (pin reserved 17 Nov; engine not boosted yet, not wired, not in the tune)

| Solenoid terminal | Goes to |
|---|---|
| Control | **B7** (low side output 1, flyback diode D2) |
| Supply | +12 V from the main relay, fused |

- B7 is free, switches to ground like the idle valve output, and has a flyback diode on the board, which suits a pulsed solenoid. B17, the equivalent output, carries the fuel pump relay.
- Not B8 or B9: they have no flyback diode.
- In the tune the boost output is off (`boostControlPin` = NONE, boost control disabled). It needs setting to B7 and enabling when the solenoid is fitted.

## The four units (27 Nov)

Outputs reported faulty, per unit. On the car's loom these pins are either in use on the good unit or empty.

| Unit | State | Outputs reported faulty |
|---|---|---|
| 330038 | in the car since 20 Nov | none |
| 420039 | parked until repaired | B5; a second injector output held its pin high at start-up on 19 Nov (pin not stated) |
| 1B0038 | parked until repaired | B5, B6; B4 holds its pin high at start-up (the unit's own fault report); B16 did not switch on 17 Nov |
| 290037 | dead: no USB, no bootloader | not testable |

B12 and B14 (coil outputs) were reported broken on 19 Nov without the unit being named.

**Which driver chip serves which pins** (revision e drawing): U9 = B6 + B5; U10 = B4 + B3; U11 = B2 + B1; U6 = B9 + B8; U7 = B7 + B18; U8 = B17 + B16. So B5 and B6 on unit 1B0038 are one chip. The parts lists name the chip VNLD5090 and the drawing VNLD5160: read it off a chip before ordering.

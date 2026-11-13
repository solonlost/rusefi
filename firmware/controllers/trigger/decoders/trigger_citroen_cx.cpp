#include "pch.h"
#include "trigger_citroen_cx.h"
#include "trigger_universal.h"

static CitroenCxTriggerState s_cxState;
// Configuration, not state: survives resets
static float s_p1CamAngle = CX_P1_DEFAULT_CAM_ANGLE;

void resetCitroenCxTriggerState() {
	s_cxState = CitroenCxTriggerState{};
}

void setCitroenCxP1CamAngle(float degrees) {
	// the cam belongs in revolution 1 of the P1 cycle
	s_p1CamAngle = degrees > 360 && degrees < 720 ? degrees : CX_P1_DEFAULT_CAM_ANGLE;
}

float getCitroenCxP1CamAngle() {
	return s_p1CamAngle;
}

const CitroenCxTriggerState& getCitroenCxTriggerState() {
	return s_cxState;
}

static int wrapCycle(int position) {
	position %= CX_CYCLE_TEETH;
	if (position < 0) {
		position += CX_CYCLE_TEETH;
	}
	return position;
}

static void setPosition(CitroenCxTriggerState& s, int position) {
	s.position = wrapCycle(position);
	s.toothIndex = s.position % CX_TOOTH_COUNT;
	s.revolution = s.position / CX_TOOTH_COUNT;
}

// Position including the correction that has not taken effect yet
static int effectivePosition(const CitroenCxTriggerState& s) {
	return wrapCycle(s.position + s.pendingCorrection);
}

// Signed circular distance from expected to actual, in teeth, range [-145, 144]
static int signedToothDistance(int actual, int expected) {
	int d = (actual - expected) % CX_CYCLE_TEETH;
	if (d < 0) {
		d += CX_CYCLE_TEETH;
	}
	if (d >= CX_TOOTH_COUNT) {
		d -= CX_CYCLE_TEETH;
	}
	return d;
}

// Same within one crank revolution, range [-72, 72]
static int signedRevolutionDistance(int actual, int expected) {
	int d = (actual - expected) % CX_TOOTH_COUNT;
	if (d < 0) {
		d += CX_TOOTH_COUNT;
	}
	if (d > CX_TOOTH_COUNT / 2) {
		d -= CX_TOOTH_COUNT;
	}
	return d;
}

static int roundToInt(float value) {
	return (int)floorf(value + 0.5f);
}

// Signed circular distance in teeth over the cycle, range [-145, 145)
static float signedCycleDistance(float actual, float expected) {
	float d = fmodf(actual - expected, CX_CYCLE_TEETH);
	if (d < -CX_TOOTH_COUNT) {
		d += CX_CYCLE_TEETH;
	} else if (d >= CX_TOOTH_COUNT) {
		d -= CX_CYCLE_TEETH;
	}
	return d;
}

// 145P1: where the cam edge should be, in teeth after tooth 0
static float expectedCamTeeth(const CitroenCxTriggerState& s) {
	return s.camTeethLearned ? s.camTeeth : s_p1CamAngle / CX_TOOTH_SPACING;
}

// Ring teeth since the last primary rise, as a fraction of the tooth period;
// above 1 when ring teeth went missing just before. -1 when unknown.
static float teethSinceLastRise(const CitroenCxTriggerState& s, efitick_t timestamp) {
	if (s.lastPrimaryRise == 0 || s.lastToothPeriod == 0) {
		return -1;
	}
	return (float)(timestamp - s.lastPrimaryRise) / s.lastToothPeriod;
}

// Stall detection: the standard decoder does this inside decodeTriggerEvent
// (1 second gap => sync lost), which the CX path bypasses. Without this a
// stall leaves us "synced" with a stale tooth index on the next start.
static bool resetIfStalled(CitroenCxTriggerState& s, efitick_t timestamp) {
	if (s.lastPrimaryRise != 0 && timestamp - s.lastPrimaryRise > US2NT(1'000'000)) {
		s = CitroenCxTriggerState{};
		return true;
	}
	return false;
}

// Move the count by `teeth` once crank sync exists (positive: the count was
// behind). Small corrections take effect over the next primary rise(s), see
// pendingCorrection, so listener indices stay continuous.
static void correctCount(CitroenCxTriggerState& s, int teeth) {
	if (teeth == 0) {
		return;
	}
	s.countCorrectionCounter++;
	int total = s.pendingCorrection + teeth;
	if (total >= -CX_MAX_SMOOTH_CORRECTION && total <= CX_MAX_SMOOTH_CORRECTION) {
		s.pendingCorrection = total;
	} else {
		// Gross disagreement: jump, accepting skipped or repeated listener indices
		setPosition(s, s.position + total);
		s.pendingCorrection = 0;
	}
}

// Initial anchor: nothing has been emitted yet, so the count may jump
static void anchor(CitroenCxTriggerState& s, int lastPosition) {
	setPosition(s, lastPosition);
	s.pendingCorrection = 0;
	s.crankSynced = true;
}

static void pushToothPeriod(CitroenCxTriggerState& s, uint32_t period) {
	if (s.toothPeriodCount == CX_TOOTH_COUNT) {
		s.toothPeriodSum -= s.toothPeriods[s.nextToothPeriod];
	} else {
		s.toothPeriodCount++;
	}
	s.toothPeriods[s.nextToothPeriod] = period;
	s.toothPeriodSum += period;
	s.nextToothPeriod = s.nextToothPeriod + 1 == CX_TOOTH_COUNT ? 0 : s.nextToothPeriod + 1;
}

float getCitroenCxToothPeriodNt(int teeth) {
	const auto& s = s_cxState;
	if (teeth <= 0 || teeth > s.toothPeriodCount) {
		return 0;
	}
	if (teeth == CX_TOOTH_COUNT) {
		return (float)s.toothPeriodSum / CX_TOOTH_COUNT;
	}
	uint32_t sum = 0;
	int index = s.nextToothPeriod;
	for (int i = 0; i < teeth; i++) {
		index = index == 0 ? CX_TOOTH_COUNT - 1 : index - 1;
		sum += s.toothPeriods[index];
	}
	return (float)sum / teeth;
}

static void handlePrimaryRise145(CitroenCxTriggerState& s, efitick_t timestamp) {
	s.emitCount = 0;
	if (resetIfStalled(s, timestamp)) {
		s.lastPrimaryRise = timestamp;
		return;
	}

	int missed = 0;
	if (s.lastPrimaryRise != 0) {
		uint32_t period = (uint32_t)(timestamp - s.lastPrimaryRise);
		float ratio = s.lastToothPeriod != 0 ? (float)period / s.lastToothPeriod : 0;
		// Only against a reference that came out of normal teeth: after a noise
		// edge splits a gap in two, the half-gap reference would make the next
		// full tooth look like a gap.
		if (s.normalPeriods >= 2 && s.lastToothPeriod < US2NT(CX_MISSED_TOOTH_MAX_PERIOD_US)
				&& ratio >= CX_MISSED_TOOTH_RATIO_MIN && ratio <= CX_MISSED_TOOTH_RATIO_MAX) {
			missed = ratio < CX_MISSED_TWO_TEETH_RATIO ? 1 : 2;
		}
		bool normal = ratio > 1 / CX_MISSED_TOOTH_RATIO_MIN && ratio < CX_MISSED_TOOTH_RATIO_MIN;
		s.normalPeriods = normal ? minI(s.normalPeriods + 1, 2) : 0;
		s.lastToothPeriod = period / (1 + missed);
		for (int i = 0; i <= missed; i++) {
			pushToothPeriod(s, s.lastToothPeriod);
		}
	}
	s.lastPrimaryRise = timestamp;

	if (s.ringTeethSinceStart < UINT16_MAX) {
		s.ringTeethSinceStart++;
	}
	if (s.ringTeethSinceFlywheel < UINT16_MAX) {
		s.ringTeethSinceFlywheel++;
	}
	if (s.ringTeethSinceCam < UINT16_MAX) {
		s.ringTeethSinceCam++;
	}

	if (!s.crankSynced) {
		return;
	}

	s.missedToothCounter += missed;
	int steps = 1 + missed + s.pendingCorrection;
	if (steps <= 0) {
		// The count was ahead: this tooth's position has been emitted already
		s.pendingCorrection = steps;
		return;
	}
	s.pendingCorrection = 0;

	// Emit every position up to this tooth: missed teeth (and a count that was
	// behind) still get their listener events, one tooth late, instead of none.
	s.firstEmitPosition = wrapCycle(s.position + 1);
	s.emitCount = steps;
	for (int i = 1; i <= steps; i++) {
		if ((s.toothIndex + i) % CX_TOOTH_COUNT == 0) {
			// Before a second revolution start, estimate the first from the tooth
			// period: a 145P1 parity flip restarts the RPM period there
			// (onCitroenCxCamPulse), also when it comes in the first revolution
			// (phase from a pre-sync cam edge, flipped by the first cam pulse)
			if (s.lastRevolutionStart != 0) {
				s.prevRevolutionStart = s.lastRevolutionStart;
			} else if (s.lastToothPeriod != 0) {
				s.prevRevolutionStart = timestamp - (efitick_t)CX_TOOTH_COUNT * s.lastToothPeriod;
			}
			s.lastRevolutionStart = timestamp;
		}
	}
	setPosition(s, s.position + steps);
}

// 145P1 first stud: which revolution a cam edge seen before it puts the stud
// at the end of (0: the stud starts the cycle, 1: the mid-cycle stud), -1 for
// none. The edge counts only with ring teeth already arriving before it (a
// key-on Hall glitch has none, cf. camMaySync) and only at the stored cam
// angle from this stud, within CX_P1_CAM_EXPECTED_WINDOW_TEETH: about 6 teeth
// before the cycle-start stud, or about 151 before the mid-cycle one.
static int revolutionFromPreSyncCam(const CitroenCxTriggerState& s) {
	if (s.ringTeethSinceCam > CX_CYCLE_TEETH + CX_P1_CAM_EXPECTED_WINDOW_TEETH
			|| s.ringTeethBeforeLastCam < CX_CAM_SYNC_MIN_RING_TEETH) {
		return -1;
	}
	// ring rises from the cam edge up to the stud after position 289 / 144
	int camTooth = (int)floorf(expectedCamTeeth(s));
	int toCycleStart = wrapCycle(CX_CYCLE_TEETH - 1 - camTooth);
	int toMidCycle = wrapCycle(CX_TOOTH_COUNT - 1 - camTooth);
	if (std::abs(s.ringTeethSinceCam - toCycleStart) <= CX_P1_CAM_EXPECTED_WINDOW_TEETH) {
		return 0;
	}
	if (std::abs(s.ringTeethSinceCam - toMidCycle) <= CX_P1_CAM_EXPECTED_WINDOW_TEETH) {
		return 1;
	}
	return -1;
}

// 145P1: single added flywheel tooth on the second trigger channel, once per
// 360 degrees. Crank-anchored tooth zero: chain wind-up is excluded from the
// timing reference entirely. Ring tooth 0 is the first ring tooth after it.
static void handleSecondarySync145P1(CitroenCxTriggerState& s, efitick_t timestamp) {
	resetIfStalled(s, timestamp);

	float sinceRise = teethSinceLastRise(s, timestamp);

	if (!s.crankSynced) {
		// First sync after power-up or a stall comes from the stud: it anchors
		// the count. Parity comes from a cam edge seen just before it when that
		// edge passes revolutionFromPreSyncCam (not a key-on Hall glitch, seen on
		// 2026-10-23), otherwise from the first cam pulse after this tooth.
		int revolution = revolutionFromPreSyncCam(s);
		s.ringTeethSinceFlywheel = 0;
		s.syncSource = CxSyncSource::FlywheelPlusOne;
		anchor(s, revolution == 0 ? CX_CYCLE_TEETH - 1 : CX_TOOTH_COUNT - 1);
		s.phaseSynced = revolution >= 0;
		s.phaseFromPreSyncCam = s.phaseSynced;
		s.flywheelPhaseValid = sinceRise >= 0;
		s.flywheelPhase = s.flywheelPhaseValid ? sinceRise : 0;
		// The cam gets CX_P1_CAM_MISSING_TEETH from crank sync before it counts
		// as missing, not from power-up
		s.ringTeethSinceCam = 0;
		return;
	}

	if (sinceRise < 0) {
		s.ringTeethSinceFlywheel = 0;
		return;
	}
	// Where the flywheel tooth fell, in teeth after the count's ring tooth 144
	float observed = signedRevolutionDistance(effectivePosition(s), CX_TOOTH_COUNT - 1) + sinceRise;
	if (!s.flywheelPhaseValid) {
		// Anchored before a ring tooth period was known: trust the count
		s.flywheelPhase = observed - floorf(observed);
		s.flywheelPhaseValid = true;
	}

	// Jitter between the flywheel tooth and a nearby ring tooth edge moves the
	// observation by a fraction of a tooth (the old unconditional re-park turned
	// that into a one-tooth error and a second index 0). A count error moves it
	// by whole teeth.
	float error = observed - s.flywheelPhase;
	int countAhead = roundToInt(error);
	s.lastSyncErrorTeeth = countAhead;
	bool ambiguous = std::abs(error - countAhead) > CX_P1_AMBIGUOUS_STUD_TEETH;
	bool confirmsSuspect = s.suspectFlywheelCorrection != 0
			&& std::abs(countAhead - s.suspectFlywheelCorrection) <= 1;
	if (countAhead == 0) {
		s.suspectFlywheelCorrection = 0;
		if (s.flywheelSettleCount < CX_P1_FLYWHEEL_SETTLE_TEETH) {
			s.flywheelSettleCount++;
			// average including the anchor sample
			s.flywheelPhase += (observed - s.flywheelPhase) / (s.flywheelSettleCount + 1);
			if (s.flywheelSettleCount == CX_P1_FLYWHEEL_SETTLE_TEETH) {
				// The anchor decided from one sample, which jitter can put on the
				// wrong side of a ring tooth edge next to the flywheel tooth. Settle
				// (while cranking, once) on the same ring tooth 0 every start.
				if (s.flywheelPhase >= 1) {
					correctCount(s, -1);
					s.flywheelPhase -= 1;
				} else if (s.flywheelPhase < 0) {
					correctCount(s, 1);
					s.flywheelPhase += 1;
				}
			}
		} else {
			// Follow slow drift of the relative sensor delays with rpm
			s.flywheelPhase += 0.25f * (observed - s.flywheelPhase);
		}
	} else if ((!ambiguous && std::abs(countAhead) <= CX_P1_MAX_IMMEDIATE_CORRECTION) || confirmsSuspect) {
		correctCount(s, -countAhead);
		s.suspectFlywheelCorrection = 0;
	} else {
		// One pulse of noise on the flywheel input, or one landing about half a
		// tooth off, must not move timing
		s.suspectFlywheelCorrection = countAhead;
		return;
	}
	s.ringTeethPerSync = s.ringTeethSinceFlywheel;
	s.ringTeethSinceFlywheel = 0;
	// Back on the stud (it is crank-mounted, no chain: it wins on crank position)
	s.studMissing = false;
	s.syncSource = CxSyncSource::FlywheelPlusOne;
}

// 145P1: after each primary rise. A sensor that stays silent while ring teeth
// arrive is missing; the other one carries on (see handleCamSync145P1).
static void updateSensorHealth145P1(CitroenCxTriggerState& s) {
	if (!s.crankSynced) {
		return;
	}
	s.studMissing = s.ringTeethSinceFlywheel > CX_P1_STUD_MISSING_TEETH;
	s.camMissing = s.ringTeethSinceCam > CX_P1_CAM_MISSING_TEETH;
	if (!s.studMissing) {
		s.syncSource = CxSyncSource::FlywheelPlusOne;
	} else {
		s.syncSource = s.camMissing ? CxSyncSource::None : CxSyncSource::CamPulse;
	}
}

// Base and cam-check variants sync from the cam alone: only while ring teeth
// arrive, so a cam edge with the engine standing still (key-on glitch) is
// ignored instead of anchoring a count that the first real cam pulse would
// then have to jump.
static bool camMaySync(const CitroenCxTriggerState& s) {
	return s.crankSynced || s.ringTeethSinceStart >= CX_CAM_SYNC_MIN_RING_TEETH;
}

// Base variant (145M1): the cam is the sole absolute reference. The first
// pulse parks the count so the NEXT primary rise becomes tooth 0 of
// revolution 0 - start of the engine cycle. 720-space index 0 then fires on a
// real crank tooth (which rpmShaftPositionCallback requires). Every later pulse
// re-anchors the same way, through correctCount so that a cam edge landing just
// after the tooth that started the cycle does not emit index 0 a second time
// (on-car 2026-07-10, t = 13.28 s, warning 6675). Cost: cam drive wind-up feeds
// timing one-for-one.
static void handleCamSyncBase(CitroenCxTriggerState& s, efitick_t timestamp) {
	resetIfStalled(s, timestamp);
	if (!camMaySync(s)) {
		return;
	}
	if (s.crankSynced) {
		s.ringTeethPerSync = s.ringTeethSinceCam;
	}
	s.ringTeethSinceCam = 0;

	if (!s.crankSynced) {
		anchor(s, CX_CYCLE_TEETH - 1);
		s.phaseSynced = true;
		s.syncSource = CxSyncSource::CamPulse;
		return;
	}

	int countAhead = signedToothDistance(effectivePosition(s), CX_CYCLE_TEETH - 1);
	s.lastCamDisagreementTeeth = countAhead;
	s.lastSyncErrorTeeth = countAhead;
	s.lastCamAngle = s.position * CX_TOOTH_SPACING;
	correctCount(s, -countAhead);
}

// Cam-check variant: cam anchors once, then the free-running 145-tooth count is
// authoritative and the cam only verifies it. Re-anchor only when disagreement
// exceeds the threshold (genuine corruption); flutter from cam drive wind-up
// (measured +/-0.65 tooth at cranking) is recorded but does not move timing.
static void handleCamSyncWithCheck(CitroenCxTriggerState& s, efitick_t timestamp) {
	resetIfStalled(s, timestamp);
	if (!camMaySync(s)) {
		return;
	}
	if (s.crankSynced) {
		s.ringTeethPerSync = s.ringTeethSinceCam;
	}
	s.ringTeethSinceCam = 0;

	// (137, rev 1) in 720 space
	int expected = CX_CAM_CHECK_PARK_INDEX + CX_TOOTH_COUNT;
	if (!s.phaseSynced) {
		// Initial anchor - identical role to the base variant, different park
		// index (see CX_CAM_CHECK_PARK_INDEX comment in the header).
		anchor(s, expected);
		s.phaseSynced = true;
		s.syncSource = CxSyncSource::CamPulse;
		return;
	}

	int countAhead = signedToothDistance(effectivePosition(s), expected);
	s.lastCamDisagreementTeeth = countAhead;
	s.lastCamAngle = s.position * CX_TOOTH_SPACING;

	if (countAhead > CX_CAM_REANCHOR_THRESHOLD || countAhead < -CX_CAM_REANCHOR_THRESHOLD) {
		s.lastSyncErrorTeeth = countAhead;
		correctCount(s, -countAhead);
		s.camReanchorCounter++;
	}
}

// 145P1: cam provides 720-degree parity, and the crank reference while the
// stud is missing. Mechanical requirement: the cam edge arrives in revolution 1
// (positions 145..289, the crank revolution preceding the cycle-start flywheel
// tooth). The first pulse after stud sync sets parity against the stored cam
// angle; later pulses only have to stay within half a revolution of the
// learned position, so cam flutter never flips the cycle.
// Returns true when the cycle moved by one revolution.
static bool handleCamSync145P1(CitroenCxTriggerState& s, efitick_t timestamp) {
	resetIfStalled(s, timestamp);
	uint16_t teethSinceCam = s.ringTeethSinceCam;
	s.ringTeethSinceCam = 0;
	s.ringTeethBeforeLastCam = s.ringTeethSinceStart;
	s.camMissing = false;
	float sinceRise = maxF(teethSinceLastRise(s, timestamp), 0);

	if (!s.crankSynced) {
		// No stud yet. Only a run of pulses one cycle apart, with the engine
		// turning, counts: then the stud is dead from power-up and the cam
		// syncs like 145M1, at the stored cam angle.
		bool oneCycleApart = std::abs(teethSinceCam - CX_CYCLE_TEETH) <= CX_P1_CAM_BACKUP_TOLERANCE_TEETH;
		s.consistentCamPulses = oneCycleApart ? minI(s.consistentCamPulses + 1, CX_P1_CAM_BACKUP_PULSES) : 1;
		if (s.consistentCamPulses >= CX_P1_CAM_BACKUP_PULSES) {
			float camTeeth = expectedCamTeeth(s);
			anchor(s, roundToInt(camTeeth - sinceRise));
			s.phaseSynced = true;
			s.studMissing = true;
			s.syncSource = CxSyncSource::CamPulse;
			s.lastCamAngle = camTeeth * CX_TOOTH_SPACING;
		}
		return false;
	}

	int camPosition = effectivePosition(s);
	float expected = expectedCamTeeth(s);
	bool flip = false;
	// Phase resting on one cam edge seen before the first stud is provisional:
	// the first cam pulse after sync decides, as when there is no phase yet,
	// instead of taking two pulses in a row to flip it
	if (!s.phaseSynced || s.phaseFromPreSyncCam) {
		int d = signedToothDistance(camPosition, roundToInt(expected));
		if (std::abs(d) <= CX_P1_CAM_EXPECTED_WINDOW_TEETH) {
			flip = false;
		} else if (std::abs(d) >= CX_TOOTH_COUNT - CX_P1_CAM_EXPECTED_WINDOW_TEETH) {
			flip = true;
		} else if (s.camCandidate >= 0 && std::abs(signedToothDistance(camPosition, s.camCandidate)) <= 2) {
			// Not where the stored angle says (cam timing moved?) but repeating:
			// fall back to the revolution-1 rule
			flip = camPosition < CX_TOOTH_COUNT;
		} else {
			// A stray edge, or the cam somewhere new: wait for it to repeat
			s.camCandidate = camPosition;
			s.lastCamAngle = (camPosition + sinceRise) * CX_TOOTH_SPACING;
			return false;
		}
		s.phaseSynced = true;
		s.phaseFromPreSyncCam = false;
		s.wrongParityStreak = 0;
		s.camCandidate = -1;
		if (flip) {
			setPosition(s, s.position + CX_TOOTH_COUNT);
			camPosition = wrapCycle(camPosition + CX_TOOTH_COUNT);
		}
		if (!s.studMissing) {
			s.camTeeth = camPosition + sinceRise;
			s.camTeethLearned = true;
		}
		s.lastCamAngle = (camPosition + sinceRise) * CX_TOOTH_SPACING;
		return flip;
	}

	float observed = camPosition + sinceRise;
	float error = signedCycleDistance(observed, expected);
	if (std::abs(error) <= CX_P1_CAM_WINDOW_TEETH) {
		s.lastCamDisagreementTeeth = roundToInt(error);
		s.wrongParityStreak = 0;
		if (s.studMissing) {
			// Running on ring + cam: re-anchor the count at the learned position
			if (std::abs(error) >= CX_P1_CAM_REANCHOR_TEETH) {
				s.lastSyncErrorTeeth = roundToInt(error);
				correctCount(s, -roundToInt(error));
			}
		} else {
			// The stud is the reference: follow slow cam drive drift
			s.camTeeth = expected + 0.25f * error;
			s.camTeethLearned = true;
		}
	} else {
		// Parity error - should be rare. A single stray pulse (noise on the
		// Hall input) must not move the cycle by 360 degrees; two in a row do.
		s.wrongParityStreak++;
		flip = s.wrongParityStreak >= 2;
		if (flip) {
			s.wrongParityStreak = 0;
			s.camReanchorCounter++;
			setPosition(s, s.position + CX_TOOTH_COUNT);
			camPosition = wrapCycle(camPosition + CX_TOOTH_COUNT);
		}
	}
	s.lastCamAngle = (camPosition + sinceRise) * CX_TOOTH_SPACING;
	return flip;
}

bool handleCitroenCxCamPulse(trigger_type_e triggerType, efitick_t timestamp) {
	switch (triggerType) {
	case trigger_type_e::TT_CITROEN_CX_145M1_CRANK:
		handleCamSyncBase(s_cxState, timestamp);
		return false;
	case trigger_type_e::TT_CITROEN_CX_145_CAM_CHECK:
		handleCamSyncWithCheck(s_cxState, timestamp);
		return false;
	case trigger_type_e::TT_CITROEN_CX_145P1_CRANK:
		return handleCamSync145P1(s_cxState, timestamp);
	default:
		return false;
	}
}

void handleCitroenCxTrigger(trigger_type_e triggerType, trigger_event_e signal, efitick_t timestamp) {
	s_cxState.emitCount = 0;
	if (!isCitroenCxTrigger(triggerType)) {
		return;
	}
	if (signal == SHAFT_PRIMARY_RISING) {
		handlePrimaryRise145(s_cxState, timestamp);
		if (triggerType == trigger_type_e::TT_CITROEN_CX_145P1_CRANK) {
			updateSensorHealth145P1(s_cxState);
		}
	} else if (signal == SHAFT_SECONDARY_RISING && triggerType == trigger_type_e::TT_CITROEN_CX_145P1_CRANK) {
		handleSecondarySync145P1(s_cxState, timestamp);
	}
}

void initializeCitroenCxStub(TriggerWaveform *s) {
	// Stub shape - real decoding bypasses TriggerWaveform due to PWM_PHASE_MAX_COUNT limit.
	initializeSkippedToothTrigger(s, 1, 0, FOUR_STROKE_CRANK_SENSOR, SyncEdge::RiseOnly);
	s->isSynchronizationNeeded = false;
}

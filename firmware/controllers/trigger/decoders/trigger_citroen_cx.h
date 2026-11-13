#pragma once

#include "global.h"
#include "engine_types.h"
#include "trigger_central.h"

enum class CxSyncSource {
	None,
	FlywheelPlusOne,
	CamPulse,
};

// Tooth geometry shared by all CX 145-tooth variants
static constexpr int CX_TOOTH_COUNT = 145;
static constexpr int CX_CYCLE_TEETH = 2 * CX_TOOTH_COUNT;
static constexpr float CX_TOOTH_SPACING = 360.0f / CX_TOOTH_COUNT;
// Base (145M1): cam parks the counter so the very next tooth starts the cycle.
static constexpr int CX_BASE_PARK_INDEX = 144;
// Cam-check variant: park 8 teeth earlier so the cam sits ~20 degrees before the
// cycle boundary, clear of rusEFI's <7 degree "VVT sync position too close to
// trigger sync" warning window, and clear of the wrap in disagreement space.
// NOTE: this shifts tooth zero by 7 teeth (17.4 deg) vs the base variant -
// trigger angle calibration differs accordingly.
static constexpr int CX_CAM_CHECK_PARK_INDEX = 137;
// Cam-check: measured cam flutter at cranking is +/-0.65 tooth (chain wind-up
// plus quantization); re-anchor only above this, i.e. on genuine count corruption.
static constexpr int CX_CAM_REANCHOR_THRESHOLD = 3;
// Base and cam-check variants: the first cam edge anchors the count only once
// at least this many ring teeth have arrived since power-up or a stall (about
// 20 degrees), i.e. the engine turns. A Hall edge at key-on (seen on the car
// 2026-10-23) has none.
static constexpr int CX_CAM_SYNC_MIN_RING_TEETH = 8;
// A ring tooth period this many times the previous one means teeth went
// missing (VR input loses ~2 teeth per 720 degrees at 550-1000 rpm, 2026-06-28
// logs). Cranking changes the period by a few percent per tooth at most.
static constexpr float CX_MISSED_TOOTH_RATIO_MIN = 1.6f;
// 2.5 splits one missed tooth (ratio 2) from two (ratio 3)
static constexpr float CX_MISSED_TWO_TEETH_RATIO = 2.5f;
static constexpr float CX_MISSED_TOOTH_RATIO_MAX = 3.5f;
// No gap detection on slower teeth (below ~275 rpm): while cranking and near a
// stall the period can change that fast for real, and the logs show no lost
// teeth there. The flywheel tooth / cam still correct the count.
static constexpr int CX_MISSED_TOOTH_MAX_PERIOD_US = 1500;
// Count corrections up to this size are spread over the next primary rises:
// catch-up events when the count is behind, swallowed teeth when it is ahead.
// Larger ones jump.
static constexpr int CX_MAX_SMOOTH_CORRECTION = 8;
// 145P1: a flywheel tooth disagreeing with the count by more than this is
// ignored once (noise on the flywheel input), and applied if it repeats.
static constexpr int CX_P1_MAX_IMMEDIATE_CORRECTION = 2;
// 145P1: a flywheel tooth further than this from a whole number of teeth off
// (that is, near half a tooth) is ambiguous: which ring tooth it goes with is a
// guess, so it too is applied only if it repeats.
static constexpr float CX_P1_AMBIGUOUS_STUD_TEETH = 0.35f;
// 145P1: flywheel teeth averaged after the anchor before the frame settles
// on ring tooth 0 = the first ring tooth after the flywheel tooth on average.
static constexpr int CX_P1_FLYWHEEL_SETTLE_TEETH = 6;
// 145P1: after the first cam pulse a cam pulse further than this from the
// previous one is in the other revolution.
static constexpr int CX_P1_CAM_WINDOW_TEETH = CX_TOOTH_COUNT / 2;

// 145P1 sync redundancy (stud or cam may fail)
// Cam edge position, degrees after tooth 0, when vvtOffsets[0] holds no value
// in (360, 720): measured on the car 2026-10-23 (705.32-705.50).
static constexpr float CX_P1_DEFAULT_CAM_ANGLE = 705.4f;
// The first cam pulse after stud sync sets parity when it is within this of
// the stored position (either revolution). Elsewhere it has to repeat one
// cycle later first, so a single stray edge cannot set parity.
static constexpr int CX_P1_CAM_EXPECTED_WINDOW_TEETH = 12;
// A sensor counts as missing after two revolutions (stud) or two cycles (cam)
// of ring teeth without a pulse.
static constexpr int CX_P1_STUD_MISSING_TEETH = 2 * CX_TOOTH_COUNT + 10;
static constexpr int CX_P1_CAM_MISSING_TEETH = 2 * CX_CYCLE_TEETH + 10;
// Stud dead from power-up: sync from the cam after this many pulses, each one
// cycle (+/- tolerance) of ring teeth after the previous - the engine turns,
// and a lone edge (key-on glitch) never qualifies.
static constexpr int CX_P1_CAM_BACKUP_PULSES = 3;
static constexpr int CX_P1_CAM_BACKUP_TOLERANCE_TEETH = 8;
// Running on the cam (stud missing): re-anchor the count when the cam edge is
// this far from its learned position.
static constexpr float CX_P1_CAM_REANCHOR_TEETH = 0.75f;

struct CitroenCxTriggerState {
	bool crankSynced = false;
	bool phaseSynced = false;
	// 145P1: phase so far only from a cam edge before the first stud, see
	// handleCamSync145P1
	bool phaseFromPreSyncCam = false;

	// Most recently emitted ring tooth in the 720-degree cycle, 0..289.
	// toothIndex and revolution are views of it.
	int position = 0;
	int toothIndex = 0; // 0..144

	// Which crank revolution of the 720-degree engine cycle we are in (0 or 1).
	uint8_t revolution = 0;

	efitick_t lastPrimaryRise = 0;
	// Single-tooth period: a period spanning missed teeth is divided by their number.
	uint32_t lastToothPeriod = 0;
	// Consecutive periods within the normal tooth-to-tooth change (saturates
	// at 2). Gap detection needs 2: right after a gap or a noise edge the
	// reference period is not a single clean tooth.
	uint8_t normalPeriods = 0;

	// Count correction not applied yet, in teeth. Positive: the count is behind
	// and the next rise emits the missed positions too. Negative: the count is
	// ahead and the next rises are swallowed. Either way no listener index is
	// emitted twice or skipped (index 0 twice gave rpmShaftPositionCallback a
	// ~2 ms "cycle", RPM above MAX_ALLOWED_RPM and zero RPM for a whole cycle).
	int pendingCorrection = 0;

	// Listener events for the most recent primary rise: emitCount positions
	// starting at firstEmitPosition. 0 = swallowed or not synced.
	int firstEmitPosition = 0;
	uint8_t emitCount = 0;

	// Times at which the count last passed tooth 0 of a revolution.
	efitick_t lastRevolutionStart = 0;
	efitick_t prevRevolutionStart = 0;

	// Raw primary rises since power-up or a stall (saturating)
	uint16_t ringTeethSinceStart = 0;

	// Ring tooth periods of the last revolution, one per tooth (a missed tooth's
	// share filled in), for the crank speed: counted per physical tooth, so count
	// corrections, swallowed teeth and stud/cam events do not disturb them.
	uint32_t toothPeriods[CX_TOOTH_COUNT] = {};
	uint8_t nextToothPeriod = 0;
	uint8_t toothPeriodCount = 0;
	uint32_t toothPeriodSum = 0;
	// Raw primary rises since the last flywheel tooth (145P1) or cam pulse.
	uint16_t ringTeethSinceFlywheel = 0;
	uint16_t ringTeethSinceCam = UINT16_MAX;
	// ringTeethSinceStart at the last cam pulse: zero for a key-on Hall glitch
	uint16_t ringTeethBeforeLastCam = 0;

	// 145P1: where the flywheel tooth falls, in teeth after ring tooth 144,
	// learned at the anchor and tracked since. Lets jitter between the flywheel
	// tooth and the nearest ring tooth edge be told apart from count errors.
	float flywheelPhase = 0;
	bool flywheelPhaseValid = false;
	uint8_t flywheelSettleCount = 0;
	// 145P1: large flywheel disagreement seen once, applied if it repeats.
	int suspectFlywheelCorrection = 0;

	// 145P1: cam edge position in teeth after tooth 0, learned while the stud
	// is the reference. Until learned the stored angle stands in.
	float camTeeth = 0;
	bool camTeethLearned = false;
	uint8_t wrongParityStreak = 0;
	// 145P1: first cam pulse after stud sync away from the stored position,
	// accepted when the next one repeats it. -1 = none.
	int camCandidate = -1;
	// 145P1 before sync: cam pulses in a row one cycle of ring teeth apart
	uint8_t consistentCamPulses = 0;
	// 145P1 sensor health: no pulse for CX_P1_STUD_MISSING_TEETH /
	// CX_P1_CAM_MISSING_TEETH ring teeth. Stud missing: the cam re-anchors
	// the count. Cam missing: parity is kept by counting.
	bool studMissing = false;
	bool camMissing = false;

	// Cam-vs-count disagreement at the most recent cam pulse, in teeth, signed.
	// Live measurement of cam drive wind-up (chain wear gauge). Base and
	// checker: cam vs the ring count (on the base variant it is also the
	// correction applied); 145P1: cam vs the previous cam pulse, against a
	// chain-free crank reference.
	int lastCamDisagreementTeeth = 0;
	// Number of times the cam forced a re-anchor after initial sync (checker
	// variant) or a parity correction (P1 variant). Nonzero after initial sync
	// indicates genuine count corruption, not flutter.
	uint32_t camReanchorCounter = 0;

	// Diagnostics, mirrored into output channels
	// 145P1: ring rises between the last two flywheel teeth (145 healthy);
	// base/checker: between the last two cam pulses (290 healthy).
	uint16_t ringTeethPerSync = 0;
	// Count minus reference at the last sync event that checks the count, in
	// teeth: negative when ring teeth were lost, positive when extra teeth
	// (noise) were counted.
	int lastSyncErrorTeeth = 0;
	uint32_t missedToothCounter = 0;
	uint32_t countCorrectionCounter = 0;
	// Trigger-cycle angle of the last cam edge, degrees after tooth 0
	float lastCamAngle = 0;

	// Sensor the crank count is anchored to right now. 145P1: the stud, the cam
	// while the stud is missing, None while both are missing.
	CxSyncSource syncSource = CxSyncSource::None;
};

inline bool isCitroenCxTrigger(trigger_type_e type) {
	return type == trigger_type_e::TT_CITROEN_CX_145M1_CRANK
		|| type == trigger_type_e::TT_CITROEN_CX_145P1_CRANK
		|| type == trigger_type_e::TT_CITROEN_CX_145_CAM_CHECK;
}

void resetCitroenCxTriggerState();
void handleCitroenCxTrigger(trigger_type_e triggerType, trigger_event_e signal, efitick_t timestamp);
// Cam pulses arrive via the VVT input path (handleVvtCamSignal hook), never as
// shaft signals; SHAFT_SECONDARY_* in handleCitroenCxTrigger means the physical
// second trigger channel (145P1 flywheel single tooth) only.
// Returns true when the cam moved the cycle by one revolution (145P1 parity).
bool handleCitroenCxCamPulse(trigger_type_e triggerType, efitick_t timestamp);
// 145P1 stored cam edge position, degrees after tooth 0 (vvtOffsets[0]).
// Values outside (360, 720) select CX_P1_DEFAULT_CAM_ANGLE.
void setCitroenCxP1CamAngle(float degrees);
float getCitroenCxP1CamAngle();
const CitroenCxTriggerState& getCitroenCxTriggerState();

// Average ring tooth period, NT, over the last `teeth` ring teeth (up to one
// revolution), 0 until that many have been seen
float getCitroenCxToothPeriodNt(int teeth);
// Ring teeth for the crank speed that turns angles into times (dwell, spark,
// injection): the speed near the event. On the 2026-11-13 start (re_24.teeth)
// the last single tooth gave every spark within 10 % of its dwell; a 4-tooth
// average lagged 33 % when the engine picked up from a near-stall, and
// extrapolating the trend overshot at cranking (15-20 %).
static constexpr int CX_SPEED_TEETH = 1;

void initializeCitroenCxStub(TriggerWaveform *s);

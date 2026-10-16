/*
 * @file test_citroen_cx_synthetic.cpp
 *
 * Citroen CX 145-tooth triggers against synthetic three-channel recordings:
 * ring gear (primary), the 145P1 flywheel "+1" tooth (second trigger channel)
 * and the cam Hall (VVT input 0), generated from a crank angle trajectory with
 * cranking speed ripple, sensor jitter and lost ring teeth.
 *
 * Angles are true crank degrees after a 145P1 cycle start: ring tooth k sits at
 * k * 360/145, so its P1 listener index is k mod 290.
 */

#include "pch.h"
#include "trigger_citroen_cx.h"

#include <algorithm>
#include <cmath>
#include <random>
#include <vector>

namespace {

constexpr double CX_PI = 3.14159265358979323846;
constexpr double CX_S = 360.0 / CX_TOOTH_COUNT;

enum class CxEdgeKind {
	RingRise,
	RingFall,
	FlywheelRise,
	FlywheelFall,
	CamRise,
	CamFall,
};

struct CxEdge {
	double angle;
	CxEdgeKind kind;
	// ring rises: P1 listener index of this tooth, 0..289
	int truePosition;
	double timeUs;
};

struct CxSimConfig {
	float rpm = 180;
	// speed ripple from compression, twice per crank revolution
	float ripple = 0.2f;
	// flywheel tooth, in ring teeth after ring tooth 144
	float flywheelPhase = 0.5f;
	float flywheelJitterTeeth = 0;
	// cam rising edge, crank degrees after the P1 cycle start
	float camAngle = 540;
	float camJitterTeeth = 0;
	// no cam pulses before this angle (sensor not working yet)
	float camFromAngle = 0;
	// where the recording starts, crank degrees after a P1 cycle start
	float startAngle = 100;
	int cycles = 8;
	float lostToothProbability = 0;
	// ring teeth (absolute tooth number k) that go missing
	std::vector<int> lostTeeth;
	// extra flywheel / cam pulses (noise), crank degrees
	std::vector<double> extraFlywheel;
	std::vector<double> extraCam;
	std::vector<double> extraRing;
	uint32_t seed = 1;
};

std::vector<CxEdge> makeCxEdges(const CxSimConfig& c) {
	std::mt19937 gen(c.seed);
	std::uniform_real_distribution<double> jitter(-1, 1);
	std::uniform_real_distribution<double> chance(0, 1);

	const double from = c.startAngle;
	const double to = c.startAngle + 720.0 * c.cycles;
	std::vector<CxEdge> edges;

	for (int k = (int)std::ceil(from / CX_S); k * CX_S < to; k++) {
		bool lost = chance(gen) < c.lostToothProbability
			|| std::find(c.lostTeeth.begin(), c.lostTeeth.end(), k) != c.lostTeeth.end();
		if (lost) {
			continue;
		}
		edges.push_back({k * CX_S, CxEdgeKind::RingRise, k % CX_CYCLE_TEETH, 0});
		edges.push_back({(k + 0.5) * CX_S, CxEdgeKind::RingFall, -1, 0});
	}
	for (int r = 0; r * 360.0 < to + 360; r++) {
		double a = (r * CX_TOOTH_COUNT - 1 + c.flywheelPhase + c.flywheelJitterTeeth * jitter(gen)) * CX_S;
		if (a >= from && a < to) {
			edges.push_back({a, CxEdgeKind::FlywheelRise, -1, 0});
			edges.push_back({a + 3, CxEdgeKind::FlywheelFall, -1, 0});
		}
	}
	for (int j = 0; j * 720.0 < to + 720; j++) {
		double a = j * 720.0 + c.camAngle + c.camJitterTeeth * CX_S * jitter(gen);
		if (a >= from && a < to && a >= c.camFromAngle) {
			edges.push_back({a, CxEdgeKind::CamRise, -1, 0});
			edges.push_back({a + 60, CxEdgeKind::CamFall, -1, 0});
		}
	}
	for (double a : c.extraFlywheel) {
		edges.push_back({a, CxEdgeKind::FlywheelRise, -1, 0});
		edges.push_back({a + 0.5, CxEdgeKind::FlywheelFall, -1, 0});
	}
	for (double a : c.extraCam) {
		edges.push_back({a, CxEdgeKind::CamRise, -1, 0});
		edges.push_back({a + 0.5, CxEdgeKind::CamFall, -1, 0});
	}
	for (double a : c.extraRing) {
		edges.push_back({a, CxEdgeKind::RingRise, -1, 0});
		edges.push_back({a + 0.2, CxEdgeKind::RingFall, -1, 0});
	}

	std::stable_sort(edges.begin(), edges.end(), [](const CxEdge& x, const CxEdge& y) {
		return x.angle < y.angle;
	});

	// angle -> time, compression ripple twice per revolution
	const double degPerUs = c.rpm * 360.0 / 60e6;
	auto speed = [&](double angle) {
		return degPerUs * (1 + c.ripple * std::sin(2 * angle * CX_PI / 180));
	};
	const double step = 0.05;
	double t = 0;
	double a = from;
	for (auto& e : edges) {
		while (a + step < e.angle) {
			t += step / speed(a + step / 2);
			a += step;
		}
		t += (e.angle - a) / speed((a + e.angle) / 2);
		a = e.angle;
		e.timeUs = t;
	}
	return edges;
}

// Start the recordings one second after boot
efitick_t cxTimestamp(const CxEdge& e) {
	return US2NT(1'000'000 + (int64_t)e.timeUs);
}

struct CxDecoderRun {
	// listener indices in emission order
	std::vector<int> emitted;
	// emitted.size() whenever the cam moved the cycle by one revolution
	std::vector<size_t> flipsAt;
	// real ring rises compared against the true P1 index after phase sync
	int checked = 0;
	int mismatches = 0;
	int swallowed = 0;
};

// Drives the CX decoder directly, without the engine. truthShift: ring teeth
// between the P1 cycle start and the variant's tooth 0 (145M1: first tooth after
// the cam edge).
CxDecoderRun runCxDecoder(trigger_type_e type, const std::vector<CxEdge>& edges, int truthShift = 0, double checkFromAngle = 0) {
	resetCitroenCxTriggerState();
	const auto& cx = getCitroenCxTriggerState();
	CxDecoderRun run;
	for (const auto& e : edges) {
		efitick_t t = cxTimestamp(e);
		switch (e.kind) {
		case CxEdgeKind::RingRise:
			handleCitroenCxTrigger(type, SHAFT_PRIMARY_RISING, t);
			for (int i = 0; i < cx.emitCount; i++) {
				run.emitted.push_back((cx.firstEmitPosition + i) % CX_CYCLE_TEETH);
			}
			if (cx.crankSynced && cx.emitCount == 0 && !run.emitted.empty()) {
				run.swallowed++;
			}
			if (cx.phaseSynced && cx.emitCount > 0 && e.truePosition >= 0 && e.angle >= checkFromAngle) {
				run.checked++;
				if (cx.position != (e.truePosition - truthShift + CX_CYCLE_TEETH) % CX_CYCLE_TEETH) {
					run.mismatches++;
				}
			}
			break;
		case CxEdgeKind::FlywheelRise:
			handleCitroenCxTrigger(type, SHAFT_SECONDARY_RISING, t);
			break;
		case CxEdgeKind::CamRise:
			if (handleCitroenCxCamPulse(type, t)) {
				run.flipsAt.push_back(run.emitted.size());
			}
			break;
		default:
			break;
		}
	}
	return run;
}

// Every listener index exactly once per cycle and in order - apart from 145P1
// parity corrections, which move the cycle by one revolution
void expectContinuous(const CxDecoderRun& run) {
	ASSERT_FALSE(run.emitted.empty());
	size_t flip = 0;
	for (size_t i = 1; i < run.emitted.size(); i++) {
		int expected = (run.emitted[i - 1] + 1) % CX_CYCLE_TEETH;
		if (flip < run.flipsAt.size() && run.flipsAt[flip] == i) {
			expected = (expected + CX_TOOTH_COUNT) % CX_CYCLE_TEETH;
			flip++;
		}
		ASSERT_EQ(expected, run.emitted[i]) << "listener event #" << i;
	}
}

int countZeroes(const CxDecoderRun& run) {
	return std::count(run.emitted.begin(), run.emitted.end(), 0);
}

// cam pulses followed by at least one ring tooth: 145M1 starts a cycle after each
int countCamPulsesFollowedByRing(const std::vector<CxEdge>& edges) {
	int result = 0;
	bool pending = false;
	for (const auto& e : edges) {
		if (e.kind == CxEdgeKind::CamRise) {
			pending = true;
		} else if (e.kind == CxEdgeKind::RingRise && pending) {
			result++;
			pending = false;
		}
	}
	return result;
}

// ring teeth k with k % period == offset, over the recording: about 2.2 lost per
// cycle for period 131, none closer together than gap detection can resolve
std::vector<int> spreadLostTeeth(const CxSimConfig& c, int period, int offset) {
	std::vector<int> result;
	int last = (int)((c.startAngle + 720.0 * c.cycles) / CX_S);
	for (int k = offset; k <= last; k += period) {
		result.push_back(k);
	}
	return result;
}

void setUpCxEngine(EngineTestHelper& eth, trigger_type_e type) {
	engineConfiguration->cylindersCount = 4;
	engineConfiguration->firingOrder = FO_1_3_4_2;
	engineConfiguration->ignitionMode = IM_ONE_COIL;
	engineConfiguration->injectionMode = IM_SEQUENTIAL;
	engineConfiguration->crankingInjectionMode = IM_SEQUENTIAL;
	engineConfiguration->isPhaseSyncRequiredForIgnition = false;
	engineConfiguration->cranking.rpm = 450;
	engineConfiguration->isFasterEngineSpinUpEnabled = true;
	engineConfiguration->alwaysInstantRpm = false;
	engineConfiguration->vvtMode[0] = VVT_SINGLE_TOOTH;
	eth.setTriggerType(type);
}

// Replays the edges through the hardware entry points, with the 5 ms fast
// callback (limp manager, fuel and timing) in between. onEdge runs after each edge.
template<typename F>
void feedCxEngine(EngineTestHelper& eth, const std::vector<CxEdge>& edges, F onEdge) {
	int nextFastCallbackUs = 0;
	for (const auto& e : edges) {
		int nowUs = 1'000'000 + (int)e.timeUs;
		while (nextFastCallbackUs <= nowUs) {
			eth.setTimeAndInvokeEventsUs(std::max(nextFastCallbackUs, 1'000'000));
			engine->periodicFastCallback();
			nextFastCallbackUs = std::max(nextFastCallbackUs, 1'000'000) + 5'000;
		}
		eth.setTimeAndInvokeEventsUs(nowUs);
		efitick_t now = getTimeNowNt();
		switch (e.kind) {
		case CxEdgeKind::RingRise:
		case CxEdgeKind::RingFall:
			hwHandleShaftSignal(0, e.kind == CxEdgeKind::RingRise, now);
			break;
		case CxEdgeKind::FlywheelRise:
		case CxEdgeKind::FlywheelFall:
			hwHandleShaftSignal(1, e.kind == CxEdgeKind::FlywheelRise, now);
			break;
		case CxEdgeKind::CamRise:
		case CxEdgeKind::CamFall:
			hwHandleVvtCamSignal(e.kind == CxEdgeKind::CamRise, now, 0);
			break;
		}
		engine->rpmCalculator.onSlowCallback();
		onEdge(e);
	}
}

// Once established, RPM must stay a per-cycle average of the true speed: a
// listener index 0 emitted twice reads as a ~2 ms cycle (RPM above
// MAX_ALLOWED_RPM, zeroed for a cycle), a 360 degree cycle as double RPM.
struct CxRpmWatch {
	float trueRpm;
	bool established = false;
	float minRpm = 1e9;
	float maxRpm = 0;

	void sample() {
		float rpm = Sensor::getOrZero(SensorType::Rpm);
		if (rpm > 0) {
			established = true;
		}
		if (established) {
			minRpm = std::min(minRpm, rpm);
			maxRpm = std::max(maxRpm, rpm);
		}
	}

	void expectSane() const {
		EXPECT_TRUE(established) << "never got RPM";
		EXPECT_GT(minRpm, 0.7f * trueRpm) << "RPM dropped once established";
		EXPECT_LT(maxRpm, 1.3f * trueRpm) << "RPM jumped once established";
	}
};

} // namespace

// Flywheel tooth right at a ring tooth edge, with jitter swapping the order of
// the two sensors on about every other revolution. The old per-revolution
// re-park turned each swap into a one-tooth timing step and, when the swapped
// ring tooth had already wrapped the count, a second listener index 0. Now
// jitter never moves the count, and whichever side of the edge the anchor
// sample fell on, the frame settles on the same ring tooth 0 within
// CX_P1_FLYWHEEL_SETTLE_TEETH revolutions.
TEST(citroenCxSynthetic, p1FlywheelAtRingToothEdge) {
	for (float phase : { 0.97f, 0.03f }) {
		for (uint32_t seed = 1; seed <= 6; seed++) {
			CxSimConfig c;
			c.flywheelPhase = phase;
			c.flywheelJitterTeeth = 0.08f;
			c.cycles = 12;
			c.seed = seed;
			double settled = c.startAngle + 360.0 * (CX_P1_FLYWHEEL_SETTLE_TEETH + 2);
			auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c), 0, settled);

			expectContinuous(run);
			EXPECT_GT(run.checked, 6 * CX_CYCLE_TEETH);
			EXPECT_EQ(0, run.mismatches) << "flywheel phase " << phase << " seed " << seed;
			EXPECT_LE(getCitroenCxTriggerState().countCorrectionCounter, 1u) << "jitter must not move the count";
			EXPECT_NEAR(phase, getCitroenCxTriggerState().flywheelPhase, 0.1f);
		}
	}
}

// Ring teeth lost at running speed (2026-06-28: 286..290 rises per 720 degrees
// at 550-1000 rpm). Every lost tooth is filled in at the next rise, so angles
// never lag and every listener index still fires once per cycle.
TEST(citroenCxSynthetic, p1LostRingTeeth) {
	CxSimConfig c;
	c.rpm = 800;
	c.ripple = 0.05f;
	c.cycles = 20;
	c.lostTeeth = spreadLostTeeth(c, 131, 17);
	// two missing next to each other, and a revolution losing its last tooth
	// right before the flywheel tooth
	c.lostTeeth.push_back(1500);
	c.lostTeeth.push_back(1501);
	c.lostTeeth.push_back(20 * CX_TOOTH_COUNT + 144);
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, edges);

	expectContinuous(run);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_EQ(0, run.swallowed);
	EXPECT_GE(countZeroes(run), c.cycles - 2);

	int ringRises = std::count_if(edges.begin(), edges.end(), [](const CxEdge& e) {
		return e.kind == CxEdgeKind::RingRise;
	});
	int lost = CX_CYCLE_TEETH * c.cycles - ringRises;
	const auto& cx = getCitroenCxTriggerState();
	EXPECT_GT(lost, 2 * c.cycles);
	// all but the teeth lost before crank sync were filled in
	EXPECT_NEAR(lost, (int)cx.missedToothCounter, 2);
	EXPECT_EQ(0u, cx.countCorrectionCounter);
	EXPECT_EQ(0u, cx.camReanchorCounter);
}

// The count still recovers from what gap detection cannot see: an extra
// (noise) ring tooth and a burst of four lost teeth. The flywheel tooth corrects
// both within a revolution, without repeating or skipping listener indices.
TEST(citroenCxSynthetic, p1CountErrorsCorrectedByFlywheel) {
	CxSimConfig c;
	c.cycles = 8;
	// a noise edge in the middle of a ring tooth gap
	c.extraRing = { 403.5 * CX_S };
	c.lostTeeth = { 900, 901, 902, 903 };
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c));

	expectContinuous(run);
	const auto& cx = getCitroenCxTriggerState();
	EXPECT_GE(cx.countCorrectionCounter, 2u);
	// wrong only until the flywheel tooth corrects it (the 4-tooth burst exceeds
	// CX_P1_MAX_IMMEDIATE_CORRECTION and waits for a second flywheel tooth)
	EXPECT_GT(run.mismatches, 0);
	EXPECT_LT(run.mismatches, 2 * CX_TOOTH_COUNT);
	EXPECT_EQ(0, run.swallowed - 1) << "the extra tooth is swallowed once";
	// and right again afterwards
	EXPECT_EQ(0, cx.lastSyncErrorTeeth);
}

// A single noise pulse on the flywheel input mid-revolution, and one on the cam
// input in the wrong revolution, are ignored.
TEST(citroenCxSynthetic, p1SingleNoisePulsesIgnored) {
	CxSimConfig c;
	c.cycles = 8;
	c.extraFlywheel = { 2000.3 };
	c.extraCam = { 2900.1 };
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c));

	expectContinuous(run);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_EQ(0u, getCitroenCxTriggerState().countCorrectionCounter);
	EXPECT_EQ(0u, getCitroenCxTriggerState().camReanchorCounter);
	EXPECT_EQ(CX_TOOTH_COUNT, getCitroenCxTriggerState().ringTeethPerSync);
	EXPECT_TRUE(run.flipsAt.size() <= 1);
}

// Cam edge 20 degrees from either flywheel tooth (the margin the on-car check
// asks for), with +/-3 teeth (7.5 degrees) of cam drive flutter, from start
// positions all around the cycle: parity is right after the first cam pulse
// and never changes again.
TEST(citroenCxSynthetic, p1CamWorstCasePosition) {
	for (float camAngle : { 360 + 20.0f, 720 - 20.0f }) {
		for (int start = 0; start < 720; start += 30) {
			CxSimConfig c;
			c.camAngle = camAngle;
			c.camJitterTeeth = 3;
			c.startAngle = start;
			c.cycles = 6;
			c.seed = start + 7;
			auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c));

			expectContinuous(run);
			EXPECT_EQ(0, run.mismatches) << "cam " << camAngle << " start " << start;
			EXPECT_LE(run.flipsAt.size(), 1u) << "cam " << camAngle << " start " << start;
			EXPECT_EQ(0u, getCitroenCxTriggerState().camReanchorCounter);
			EXPECT_NEAR(camAngle, getCitroenCxTriggerState().lastCamAngle, 3 * CX_S + 1);
		}
	}
}

// Cam edge on top of the cycle-start flywheel tooth (fails the on-car check):
// which revolution the first pulse picks is luck, but the cycle must not flip
// back and forth with the jitter afterwards.
TEST(citroenCxSynthetic, p1CamOnFlywheelToothDoesNotFlipFlop) {
	CxSimConfig c;
	c.camAngle = 719;
	c.camJitterTeeth = 2;
	c.cycles = 16;
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c));

	expectContinuous(run);
	EXPECT_LE(run.flipsAt.size(), 1u);
	EXPECT_EQ(0u, getCitroenCxTriggerState().camReanchorCounter);
}

// 145M1 with the cam edge 0.1 tooth before ring tooth 210 and +/-0.3 tooth of
// flutter: about a third of the pulses land just after that tooth, which the
// count has already emitted as listener index 0. On-car 2026-07-10 (t = 13.28 s,
// warning 6675) the re-anchor then emitted index 0 a second time.
TEST(citroenCxSynthetic, m1CamJustAfterCycleStartTooth) {
	CxSimConfig c;
	c.camAngle = 209.9f * CX_S;
	c.camJitterTeeth = 0.3f;
	c.cycles = 16;
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145M1_CRANK, edges);

	expectContinuous(run);
	EXPECT_EQ(countCamPulsesFollowedByRing(edges), countZeroes(run));
	EXPECT_GT(getCitroenCxTriggerState().countCorrectionCounter, 0u) << "scenario should exercise re-anchoring";
	EXPECT_GT(run.swallowed, 0);
}

TEST(citroenCxSynthetic, m1CamJustAfterCycleStartToothRpm) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, trigger_type_e::TT_CITROEN_CX_145M1_CRANK);

	CxSimConfig c;
	c.camAngle = 209.9f * CX_S;
	c.camJitterTeeth = 0.3f;
	c.cycles = 16;
	CxRpmWatch rpm{ 180 };
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge&) { rpm.sample(); });

	rpm.expectSane();
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_GT(engine->triggerCentral.cxCountCorrections, 0);
}

// 145M1 at running speed with lost ring teeth: filled in by gap detection, so
// the cam finds the count where it expects it and timing never lags.
TEST(citroenCxSynthetic, m1LostRingTeeth) {
	CxSimConfig c;
	c.rpm = 800;
	c.ripple = 0.05f;
	// tooth 0 = ring tooth 121, the first after the cam edge
	c.camAngle = 300;
	c.cycles = 20;
	c.lostTeeth = spreadLostTeeth(c, 131, 50);
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145M1_CRANK, edges, 121);

	expectContinuous(run);
	EXPECT_EQ(countCamPulsesFollowedByRing(edges), countZeroes(run));
	EXPECT_GT(run.checked, 10 * CX_CYCLE_TEETH);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_EQ(0u, getCitroenCxTriggerState().countCorrectionCounter);
	EXPECT_EQ(CX_CYCLE_TEETH - 2, getCitroenCxTriggerState().ringTeethPerSync) << "two of 290 lost in the last cycle";
}

// First start on 145P1 without a cam signal for the first four cycles: crank
// sync from the flywheel tooth, RPM and single-coil spark before any cam
// pulse, batch fuel until the cam gives phase, sequential after.
TEST(citroenCxSynthetic, p1StartBeforeCam) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, trigger_type_e::TT_CITROEN_CX_145P1_CRANK);

	CxSimConfig c;
	c.startAngle = 600;
	c.camFromAngle = 600 + 4 * 720;
	c.cycles = 8;

	bool sawCam = false;
	bool syncBeforeCam = false;
	bool rpmBeforeCam = false;
	uint32_t sparksBeforeCam = 0;
	bool sparkAllowedBeforeCam = false;
	bool batchBeforeCam = true;
	bool phaseBeforeCam = false;
	CxRpmWatch rpm{ 180 };
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge& e) {
		rpm.sample();
		if (e.kind == CxEdgeKind::CamRise) {
			sawCam = true;
		}
		if (sawCam) {
			return;
		}
		syncBeforeCam |= engine->triggerCentral.triggerState.getShaftSynchronized();
		rpmBeforeCam |= Sensor::getOrZero(SensorType::Rpm) > 0;
		sparksBeforeCam = engine->engineState.globalSparkCounter;
		sparkAllowedBeforeCam = getLimpManager()->allowIgnition().value;
		phaseBeforeCam |= engine->triggerCentral.triggerState.hasSynchronizedPhase();
		if (Sensor::getOrZero(SensorType::Rpm) > 0) {
			batchBeforeCam &= getCurrentInjectionMode() == IM_BATCH;
		}
	});

	EXPECT_TRUE(sawCam);
	EXPECT_TRUE(syncBeforeCam) << "flywheel tooth alone should give crank sync";
	EXPECT_TRUE(rpmBeforeCam);
	EXPECT_GT(sparksBeforeCam, 4u) << "single coil fires before the cam";
	EXPECT_TRUE(sparkAllowedBeforeCam);
	EXPECT_FALSE(phaseBeforeCam);
	EXPECT_TRUE(batchBeforeCam) << "sequential falls back to batch without phase";

	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_EQ(IM_SEQUENTIAL, getCurrentInjectionMode());
	EXPECT_EQ(IM_SEQUENTIAL, (injection_mode_e)engine->outputChannels.currentInjectionMode);
	// the guessed parity was wrong for this start position: the cam moved the
	// cycle by a revolution without disturbing RPM
	const auto& cx = getCitroenCxTriggerState();
	EXPECT_TRUE(cx.phaseSynced);
	EXPECT_NEAR(540, cx.lastCamAngle, 2 * CX_S);
	rpm.expectSane();
}

// Same start with isPhaseSyncRequiredForIgnition: the limp manager holds fuel
// and spark until the cam pulse, which is why the CX tune keeps it off.
TEST(citroenCxSynthetic, p1PhaseRequiredWaitsForCam) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, trigger_type_e::TT_CITROEN_CX_145P1_CRANK);
	engineConfiguration->isPhaseSyncRequiredForIgnition = true;

	CxSimConfig c;
	c.startAngle = 600;
	c.camFromAngle = 600 + 3 * 720;
	c.cycles = 6;

	bool sawCam = false;
	bool rpmBeforeCam = false;
	bool sparkAllowedBeforeCam = false;
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge& e) {
		if (e.kind == CxEdgeKind::CamRise) {
			sawCam = true;
		}
		if (!sawCam && Sensor::getOrZero(SensorType::Rpm) > 0) {
			rpmBeforeCam = true;
			sparkAllowedBeforeCam |= getLimpManager()->allowIgnition().value;
		}
	});

	EXPECT_TRUE(sawCam);
	EXPECT_TRUE(rpmBeforeCam);
	EXPECT_FALSE(sparkAllowedBeforeCam);
	EXPECT_TRUE(getLimpManager()->allowIgnition().value);
}

// Cam already seen during the revolution before the first flywheel tooth:
// phase is known at crank sync, no correction needed later.
TEST(citroenCxSynthetic, p1CamBeforeFirstFlywheelTooth) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, trigger_type_e::TT_CITROEN_CX_145P1_CRANK);

	CxSimConfig c;
	c.startAngle = 400;
	c.cycles = 4;
	bool phaseAtSync = false;
	bool wasSynced = false;
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge&) {
		bool synced = engine->triggerCentral.triggerState.getShaftSynchronized();
		if (synced && !wasSynced) {
			phaseAtSync = engine->triggerCentral.triggerState.hasSynchronizedPhase();
		}
		wasSynced = synced;
	});

	EXPECT_TRUE(phaseAtSync);
	EXPECT_EQ(CxSyncSource::FlywheelPlusOne, getCitroenCxTriggerState().syncSource);
	EXPECT_EQ(0u, getCitroenCxTriggerState().camReanchorCounter);
}

// Running at 1500 rpm on 145P1 with lost ring teeth: steady RPM, all teeth
// filled in, per-revolution count visible in the output channels.
TEST(citroenCxSynthetic, p1LostRingTeethEngine) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, trigger_type_e::TT_CITROEN_CX_145P1_CRANK);

	CxSimConfig c;
	c.rpm = 1500;
	c.ripple = 0.03f;
	c.cycles = 30;
	c.lostTeeth = spreadLostTeeth(c, 131, 17);
	auto edges = makeCxEdges(c);

	// ring rises between the last two flywheel teeth
	int lastRevolutionCount = 0;
	int counting = -1;
	for (const auto& e : edges) {
		if (e.kind == CxEdgeKind::FlywheelRise) {
			lastRevolutionCount = counting;
			counting = 0;
		} else if (e.kind == CxEdgeKind::RingRise && counting >= 0) {
			counting++;
		}
	}

	// decoded phase at every ring tooth, once the cam has given phase
	int checked = 0;
	int lagging = 0;
	CxRpmWatch rpm{ 1500 };
	feedCxEngine(eth, edges, [&](const CxEdge& e) {
		rpm.sample();
		if (e.kind != CxEdgeKind::RingRise || !engine->triggerCentral.triggerState.hasSynchronizedPhase()) {
			return;
		}
		float phase = engine->triggerCentral.currentEngineDecodedPhase + tdcPosition();
		wrapAngle(phase, "test", ObdCode::CUSTOM_ERR_6555);
		checked++;
		if (std::abs(phase - e.truePosition * CX_S) > 0.01) {
			lagging++;
		}
	});

	rpm.expectSane();
	EXPECT_GT(checked, 20 * CX_CYCLE_TEETH);
	EXPECT_EQ(0, lagging) << "ring teeth decoded at the wrong angle";
	EXPECT_GT(engine->triggerCentral.cxMissedTeeth, 2 * c.cycles);
	EXPECT_EQ(0, engine->triggerCentral.cxCountCorrections);
	EXPECT_EQ(lastRevolutionCount, engine->triggerCentral.cxRingTeethPerSync);
	EXPECT_LT(lastRevolutionCount, CX_TOOTH_COUNT);
	EXPECT_EQ(0, engine->triggerCentral.cxSyncErrorTeeth);
}

// The batch fallback is CX only
TEST(citroenCxSynthetic, sequentialFallbackOnlyForCx) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	engineConfiguration->injectionMode = IM_SEQUENTIAL;
	engineConfiguration->crankingInjectionMode = IM_SEQUENTIAL;
	engineConfiguration->skippedWheelOnCam = false;
	eth.setTriggerType(trigger_type_e::TT_TOOTHED_WHEEL_60_2);
	ASSERT_FALSE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_EQ(IM_SEQUENTIAL, getCurrentInjectionMode());

	eth.setTriggerType(trigger_type_e::TT_CITROEN_CX_145P1_CRANK);
	ASSERT_FALSE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_EQ(IM_BATCH, getCurrentInjectionMode());
}

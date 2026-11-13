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
	// above zero: rpm rises linearly from rpm to rpmEnd over the recording
	float rpmEnd = 0;
	// not empty: rpm against crank degrees after startAngle, linear in between
	std::vector<std::pair<double, float>> rpmProfile;
	// speed ripple from compression, twice per crank revolution
	float ripple = 0.2f;
	// above zero: the ripple shrinks with speed, ripple * rippleRefRpm / rpm
	// (compression ripple is large at cranking, small once running)
	float rippleRefRpm = 0;
	// flywheel tooth, in ring teeth after ring tooth 144
	float flywheelPhase = 0.5f;
	float flywheelJitterTeeth = 0;
	// cam rising edge, crank degrees after the P1 cycle start
	float camAngle = 540;
	float camJitterTeeth = 0;
	// no cam pulses before this angle (sensor not working yet)
	float camFromAngle = 0;
	// sensor dead between these crank angles
	double studOffFrom = 1e9;
	double studOffUntil = 1e9;
	double camOffFrom = 1e9;
	double camOffUntil = 1e9;
	// cam edges while the engine stands still, microseconds before the first
	// edge of the recording (key-on glitch)
	std::vector<double> camGlitchBeforeStartUs;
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
		bool dead = a >= c.studOffFrom && a < c.studOffUntil;
		if (a >= from && a < to && !dead) {
			edges.push_back({a, CxEdgeKind::FlywheelRise, -1, 0});
			edges.push_back({a + 3, CxEdgeKind::FlywheelFall, -1, 0});
		}
	}
	for (int j = 0; j * 720.0 < to + 720; j++) {
		double a = j * 720.0 + c.camAngle + c.camJitterTeeth * CX_S * jitter(gen);
		bool dead = a >= c.camOffFrom && a < c.camOffUntil;
		if (a >= from && a < to && a >= c.camFromAngle && !dead) {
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
	auto speed = [&](double angle) {
		double rpm = c.rpm;
		if (!c.rpmProfile.empty()) {
			double x = angle - from;
			const auto& p = c.rpmProfile;
			rpm = x <= p.front().first ? p.front().second : p.back().second;
			for (size_t i = 1; i < p.size(); i++) {
				if (x >= p[i - 1].first && x < p[i].first) {
					rpm = p[i - 1].second + (p[i].second - p[i - 1].second) * (x - p[i - 1].first) / (p[i].first - p[i - 1].first);
				}
			}
		} else if (c.rpmEnd > 0) {
			rpm += (c.rpmEnd - c.rpm) * std::clamp((angle - from) / (to - from), 0.0, 1.0);
		}
		double ripple = c.rippleRefRpm > 0 ? c.ripple * std::min(1.0, c.rippleRefRpm / rpm) : c.ripple;
		return rpm * 360.0 / 60e6 * (1 + ripple * std::sin(2 * angle * CX_PI / 180));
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

	if (!c.camGlitchBeforeStartUs.empty()) {
		double lead = *std::max_element(c.camGlitchBeforeStartUs.begin(), c.camGlitchBeforeStartUs.end());
		for (auto& e : edges) {
			e.timeUs += lead;
		}
		std::vector<CxEdge> glitches;
		for (double before : c.camGlitchBeforeStartUs) {
			glitches.push_back({-1, CxEdgeKind::CamRise, -1, lead - before});
			glitches.push_back({-1, CxEdgeKind::CamFall, -1, lead - before + 200});
		}
		std::stable_sort(glitches.begin(), glitches.end(), [](const CxEdge& x, const CxEdge& y) {
			return x.timeUs < y.timeUs;
		});
		edges.insert(edges.begin(), glitches.begin(), glitches.end());
	}
	return edges;
}

// First cam edge of the recording at or after an angle
double firstCamAngleFrom(const std::vector<CxEdge>& edges, double angle) {
	for (const auto& e : edges) {
		if (e.kind == CxEdgeKind::CamRise && e.angle >= angle) {
			return e.angle;
		}
	}
	return 1e9;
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
	// crank angles of the mismatching ring rises
	std::vector<double> mismatchAngles;
	int swallowed = 0;
	// crank angle of the edge that gave crank sync / phase sync, 1e9 if never
	double syncAtAngle = 1e9;
	double phaseAtAngle = 1e9;
};

// Drives the CX decoder directly, without the engine. truthShift: ring teeth
// between the P1 cycle start and the variant's tooth 0 (145M1: first tooth after
// the cam edge). storedCamAngle: 145P1 vvtOffsets[0] (0: firmware default).
CxDecoderRun runCxDecoder(trigger_type_e type, const std::vector<CxEdge>& edges, int truthShift = 0,
		double checkFromAngle = 0, float storedCamAngle = 0) {
	resetCitroenCxTriggerState();
	setCitroenCxP1CamAngle(storedCamAngle);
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
					run.mismatchAngles.push_back(e.angle);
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
		if (cx.crankSynced && run.syncAtAngle == 1e9) {
			run.syncAtAngle = e.angle;
		}
		if (cx.phaseSynced && run.phaseAtAngle == 1e9) {
			run.phaseAtAngle = e.angle;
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

void setUpCxEngine(EngineTestHelper& eth, trigger_type_e type, float camAngle = 540) {
	engineConfiguration->vvtOffsets[0] = camAngle;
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
			auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c), 0, settled, c.camAngle);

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
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, edges, 0, 0, c.camAngle);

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
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c), 0, 0, c.camAngle);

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
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c), 0, 0, c.camAngle);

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
			auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c), 0, 0, c.camAngle);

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
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145P1_CRANK, makeCxEdges(c), 0, 0, c.camAngle);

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

constexpr auto CX_P1_CRANK_TYPE = trigger_type_e::TT_CITROEN_CX_145P1_CRANK;

// Cam edge during the revolution before the first flywheel tooth, with the
// engine turning and at the stored cam angle from that tooth: the stud anchors
// the count and the cam edge gives phase right away (as 7d28c09b23 did, now
// guarded against the key-on glitch, see p1PreSyncCam* below).
TEST(citroenCxSynthetic, p1CamBeforeFirstStudGivesPhase) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, trigger_type_e::TT_CITROEN_CX_145P1_CRANK);

	CxSimConfig c;
	c.startAngle = 400;
	c.cycles = 4;
	bool phaseAtSync = true;
	bool wasSynced = false;
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge&) {
		bool synced = engine->triggerCentral.triggerState.getShaftSynchronized();
		if (synced && !wasSynced) {
			phaseAtSync = engine->triggerCentral.triggerState.hasSynchronizedPhase();
		}
		wasSynced = synced;
	});

	EXPECT_TRUE(phaseAtSync);
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_EQ(CxSyncSource::FlywheelPlusOne, getCitroenCxTriggerState().syncSource);
	EXPECT_EQ(0u, getCitroenCxTriggerState().camReanchorCounter);

	auto run = runCxDecoder(CX_P1_CRANK_TYPE, makeCxEdges(c), 0, 0, c.camAngle);
	expectContinuous(run);
	EXPECT_EQ(run.syncAtAngle, run.phaseAtAngle);
	EXPECT_GT(run.checked, 2 * CX_CYCLE_TEETH);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_TRUE(run.flipsAt.empty());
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

// ---- 145P1 sync redundancy: either the stud or the cam may fail ----

namespace {

constexpr auto CX_P1 = trigger_type_e::TT_CITROEN_CX_145P1_CRANK;

// Every mismatch lies within [from, until)
void expectMismatchesWithin(const CxDecoderRun& run, double from, double until) {
	for (double angle : run.mismatchAngles) {
		EXPECT_GE(angle, from);
		EXPECT_LT(angle, until);
	}
}

// Sparks scheduled and allowed after the given crank angle
struct CxSparkWatch {
	double fromAngle;
	uint32_t atFrom = 0;
	bool seenFrom = false;
	bool allowed = true;

	void sample(const CxEdge& e) {
		if (e.angle >= fromAngle && !seenFrom) {
			seenFrom = true;
			atFrom = engine->engineState.globalSparkCounter;
		}
		if (seenFrom) {
			allowed &= getLimpManager()->allowIgnition().value;
		}
	}

	uint32_t sparksSince() const {
		return engine->engineState.globalSparkCounter - atFrom;
	}
};

} // namespace

// Key-on Hall glitch before cranking (seen on the car 2026-10-23, 1.15 s before
// cranking). With start 100 the first stud is the mid-cycle one, where the old
// "cam in the revolution before the first stud" shortcut took the glitch for
// the cam and set the wrong parity. Cam edges before the first stud are
// ignored now; parity comes from the first real cam pulse after it.
TEST(citroenCxSynthetic, p1KeyOnCamGlitchIgnored) {
	for (double before : { 5'000.0, 50'000.0, 1'150'000.0 }) {
		for (float start : { 100.0f, 400.0f, 600.0f }) {
			CxSimConfig c;
			c.startAngle = start;
			c.camGlitchBeforeStartUs = { before };
			c.cycles = 5;
			auto edges = makeCxEdges(c);
			auto run = runCxDecoder(CX_P1, edges, 0, 0, c.camAngle);

			expectContinuous(run);
			EXPECT_GT(run.checked, 2 * CX_CYCLE_TEETH);
			EXPECT_EQ(0, run.mismatches) << "glitch " << before << " us, start " << start;
			// never from the glitch (angle -1): a real cam edge before the first
			// stud, with the engine turning, may give phase at that stud
			EXPECT_GE(run.phaseAtAngle, firstCamAngleFrom(edges, 0)) << "phase before a real cam pulse";
			EXPECT_LE(run.flipsAt.size(), 1u);
			EXPECT_EQ(0u, getCitroenCxTriggerState().camReanchorCounter);
			EXPECT_EQ(CxSyncSource::FlywheelPlusOne, getCitroenCxTriggerState().syncSource);
		}
	}
}

TEST(citroenCxSynthetic, p1KeyOnCamGlitchIgnoredEngine) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, CX_P1);

	CxSimConfig c;
	c.camGlitchBeforeStartUs = { 50'000 };
	c.cycles = 5;
	auto edges = makeCxEdges(c);
	double firstCam = firstCamAngleFrom(edges, 0);
	bool phaseBeforeCam = false;
	bool sequentialBeforeCam = false;
	CxRpmWatch rpm{ 180 };
	feedCxEngine(eth, edges, [&](const CxEdge& e) {
		rpm.sample();
		if (e.angle < firstCam) {
			phaseBeforeCam |= engine->triggerCentral.triggerState.hasSynchronizedPhase();
			sequentialBeforeCam |= Sensor::getOrZero(SensorType::Rpm) > 0 && getCurrentInjectionMode() == IM_SEQUENTIAL;
		}
	});

	EXPECT_FALSE(phaseBeforeCam);
	EXPECT_FALSE(sequentialBeforeCam);
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	rpm.expectSane();
}

// Stud dies while running: the engine keeps running on ring teeth + cam, and
// the cam re-anchors the count at its learned position. A burst of four lost
// ring teeth (beyond gap detection) is corrected at the next cam pulse.
TEST(citroenCxSynthetic, p1StudDiesWhileRunning) {
	CxSimConfig c;
	c.rpm = 800;
	c.ripple = 0.05f;
	c.cycles = 14;
	c.studOffFrom = 100 + 5 * 720;
	int burst = (int)((100 + 8 * 720 + 100) / CX_S);
	c.lostTeeth = { burst, burst + 1, burst + 2, burst + 3 };
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(CX_P1, edges, 0, 0, c.camAngle);

	expectContinuous(run);
	EXPECT_GT(run.mismatches, 0) << "scenario should exercise the cam re-anchor";
	expectMismatchesWithin(run, burst * CX_S, firstCamAngleFrom(edges, burst * CX_S) + 3 * CX_S);
	EXPECT_LE(run.flipsAt.size(), 1u);

	const auto& cx = getCitroenCxTriggerState();
	EXPECT_TRUE(cx.studMissing);
	EXPECT_FALSE(cx.camMissing);
	EXPECT_TRUE(cx.phaseSynced);
	EXPECT_EQ(CxSyncSource::CamPulse, cx.syncSource);
	EXPECT_EQ(-4, cx.lastSyncErrorTeeth) << "four teeth lost";
	EXPECT_EQ(0u, cx.camReanchorCounter);
}

TEST(citroenCxSynthetic, p1StudDiesWhileRunningEngine) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, CX_P1);

	CxSimConfig c;
	c.rpm = 800;
	c.ripple = 0.05f;
	c.cycles = 14;
	c.studOffFrom = 100 + 5 * 720;
	CxRpmWatch rpm{ 800 };
	CxSparkWatch sparks{ c.studOffFrom + 4 * 720 };
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge& e) {
		rpm.sample();
		sparks.sample(e);
	});

	rpm.expectSane();
	EXPECT_GT(sparks.sparksSince(), 8u) << "keeps firing without the stud";
	EXPECT_TRUE(sparks.allowed);
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_EQ(IM_SEQUENTIAL, getCurrentInjectionMode());
	EXPECT_TRUE(engine->triggerCentral.cxStudMissing);
	EXPECT_EQ((int)CxSyncSource::CamPulse, engine->triggerCentral.cxSyncSource);
	EXPECT_TRUE(engine->engineState.warnings.isWarningNow(ObdCode::OBD_Crankshaft_Position_Sensor_A_Circuit_Malfunction));
}

// Cam dies while running: ring + stud carry on, parity kept by counting.
TEST(citroenCxSynthetic, p1CamDiesWhileRunning) {
	CxSimConfig c;
	c.rpm = 800;
	c.ripple = 0.05f;
	c.cycles = 10;
	c.camOffFrom = 100 + 3 * 720;
	auto run = runCxDecoder(CX_P1, makeCxEdges(c), 0, 0, c.camAngle);

	expectContinuous(run);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_GT(run.checked, 8 * CX_CYCLE_TEETH);
	const auto& cx = getCitroenCxTriggerState();
	EXPECT_TRUE(cx.camMissing);
	EXPECT_FALSE(cx.studMissing);
	EXPECT_TRUE(cx.phaseSynced);
	EXPECT_EQ(CxSyncSource::FlywheelPlusOne, cx.syncSource);
}

TEST(citroenCxSynthetic, p1CamDiesWhileRunningEngine) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, CX_P1);

	CxSimConfig c;
	c.rpm = 800;
	c.ripple = 0.05f;
	c.cycles = 10;
	c.camOffFrom = 100 + 3 * 720;
	CxRpmWatch rpm{ 800 };
	CxSparkWatch sparks{ c.camOffFrom + 3 * 720 };
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge& e) {
		rpm.sample();
		sparks.sample(e);
	});

	rpm.expectSane();
	EXPECT_GT(sparks.sparksSince(), 8u);
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_EQ(IM_SEQUENTIAL, getCurrentInjectionMode()) << "phase kept by counting";
	EXPECT_TRUE(engine->triggerCentral.cxCamMissing);
	EXPECT_EQ((int)CxSyncSource::FlywheelPlusOne, engine->triggerCentral.cxSyncSource);
	EXPECT_TRUE(engine->engineState.warnings.isWarningNow(ObdCode::OBD_Camshaft_Position_Sensor_Circuit_Range_Performance));
}

// Stud dead from power-up, cam at the car's 705.4 degrees (stored): the cam
// syncs at its third pulse, each one cycle after the previous. A key-on glitch
// before cranking does not count towards it.
TEST(citroenCxSynthetic, p1StudDeadFromStart) {
	CxSimConfig c;
	c.camAngle = 705.4f;
	c.studOffFrom = -1e9;
	c.cycles = 8;
	c.camGlitchBeforeStartUs = { 50'000 };
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(CX_P1, edges, 0, 0, 705.4f);

	expectContinuous(run);
	double thirdCam = firstCamAngleFrom(edges, firstCamAngleFrom(edges, firstCamAngleFrom(edges, 0) + 1) + 1);
	EXPECT_EQ(thirdCam, run.syncAtAngle);
	EXPECT_EQ(thirdCam, run.phaseAtAngle);
	EXPECT_GT(run.checked, 4 * CX_CYCLE_TEETH);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_TRUE(run.flipsAt.empty());
	const auto& cx = getCitroenCxTriggerState();
	EXPECT_TRUE(cx.studMissing);
	EXPECT_EQ(CxSyncSource::CamPulse, cx.syncSource);
}

// Firmware default when vvtOffsets[0] holds no cam angle: also the car's 705.4
TEST(citroenCxSynthetic, p1StudDeadFromStartDefaultCamAngle) {
	CxSimConfig c;
	c.camAngle = 705.4f;
	c.studOffFrom = -1e9;
	c.cycles = 6;
	auto run = runCxDecoder(CX_P1, makeCxEdges(c), 0, 0, /* vvtOffsets[0] */ 0);

	expectContinuous(run);
	EXPECT_LT(run.syncAtAngle, 1e9);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_FLOAT_EQ(CX_P1_DEFAULT_CAM_ANGLE, getCitroenCxP1CamAngle());
}

// Lone or irregular cam edges never sync without the stud
TEST(citroenCxSynthetic, p1IrregularCamPulsesDoNotSync) {
	CxSimConfig c;
	c.studOffFrom = -1e9;
	c.camOffFrom = -1e9;
	c.cycles = 4;
	c.camGlitchBeforeStartUs = { 1'150'000, 50'000 };
	c.extraCam = { 300, 900, 1700, 2000 };
	auto run = runCxDecoder(CX_P1, makeCxEdges(c), 0, 0, c.camAngle);

	EXPECT_TRUE(run.emitted.empty());
	EXPECT_FALSE(getCitroenCxTriggerState().crankSynced);
}

TEST(citroenCxSynthetic, p1StudDeadFromStartEngine) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, CX_P1, 705.4f);

	CxSimConfig c;
	c.camAngle = 705.4f;
	c.studOffFrom = -1e9;
	c.cycles = 8;
	auto edges = makeCxEdges(c);
	double thirdCam = firstCamAngleFrom(edges, firstCamAngleFrom(edges, firstCamAngleFrom(edges, 0) + 1) + 1);
	bool syncBeforeThirdCam = false;
	CxRpmWatch rpm{ 180 };
	CxSparkWatch sparks{ thirdCam + 720 };
	feedCxEngine(eth, edges, [&](const CxEdge& e) {
		rpm.sample();
		sparks.sample(e);
		if (e.angle < thirdCam) {
			syncBeforeThirdCam |= engine->triggerCentral.triggerState.getShaftSynchronized();
		}
	});

	EXPECT_FALSE(syncBeforeThirdCam);
	rpm.expectSane();
	EXPECT_GT(sparks.sparksSince(), 8u);
	EXPECT_TRUE(sparks.allowed);
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_EQ(IM_SEQUENTIAL, getCurrentInjectionMode());
	EXPECT_EQ((int)CxSyncSource::CamPulse, engine->triggerCentral.cxSyncSource);
	EXPECT_TRUE(engine->engineState.warnings.isWarningNow(ObdCode::OBD_Crankshaft_Position_Sensor_A_Circuit_Malfunction));
}

// Stud returns after a gap during which the count went wrong after the last
// cam re-anchor: two extra (noise) ring teeth - corrected by the stud at once -
// or four lost ones - more than the stud corrects unconfirmed, so the next cam
// pulse does it. Either way no 360 degree jump, and the stud takes over again.
TEST(citroenCxSynthetic, p1StudReturns) {
	for (bool lostBurst : { false, true }) {
		CxSimConfig c;
		c.rpm = 800;
		c.ripple = 0.05f;
		c.cycles = 12;
		c.studOffFrom = 100 + 3 * 720;
		c.studOffUntil = 100 + 7 * 720;
		// after the last cam pulse inside the gap (4860)
		if (lostBurst) {
			int burst = (int)(4950 / CX_S);
			c.lostTeeth = { burst, burst + 1, burst + 2, burst + 3 };
		} else {
			c.extraRing = { 1993.5 * CX_S, 2013.5 * CX_S };
		}
		auto edges = makeCxEdges(c);
		auto run = runCxDecoder(CX_P1, edges, 0, 0, c.camAngle);

		expectContinuous(run);
		EXPECT_LE(run.flipsAt.size(), 1u) << "no 360 degree jump";
		EXPECT_GT(run.mismatches, 0);
		double settled = lostBurst ? firstCamAngleFrom(edges, c.studOffUntil) : c.studOffUntil + 360;
		expectMismatchesWithin(run, 4940, settled + 3 * CX_S);
		const auto& cx = getCitroenCxTriggerState();
		EXPECT_FALSE(cx.studMissing);
		EXPECT_EQ(CxSyncSource::FlywheelPlusOne, cx.syncSource);
		EXPECT_EQ(0, cx.lastSyncErrorTeeth);
		EXPECT_EQ(0u, cx.camReanchorCounter);
	}
}

// Cam returns after a gap: cross-checked against the learned position, no flip.
TEST(citroenCxSynthetic, p1CamReturns) {
	CxSimConfig c;
	c.rpm = 800;
	c.ripple = 0.05f;
	c.cycles = 10;
	c.camOffFrom = 100 + 3 * 720;
	c.camOffUntil = 100 + 6 * 720;
	auto run = runCxDecoder(CX_P1, makeCxEdges(c), 0, 0, c.camAngle);

	expectContinuous(run);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_LE(run.flipsAt.size(), 1u);
	const auto& cx = getCitroenCxTriggerState();
	EXPECT_FALSE(cx.camMissing);
	EXPECT_EQ(0u, cx.camReanchorCounter);
	EXPECT_NEAR(0, cx.lastCamDisagreementTeeth, 1);
}

// Stud dead at start, then back. The stored cam angle is one tooth off, so the
// cam backup ran one tooth out; the stud corrects that when it returns, and the
// learned cam position follows.
TEST(citroenCxSynthetic, p1StudReturnsAfterCamStart) {
	CxSimConfig c;
	c.camAngle = 705.4f;
	c.studOffFrom = -1e9;
	c.studOffUntil = 100 + 5 * 720;
	c.cycles = 12;
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(CX_P1, edges, 0, 0, 705.4f + CX_S);

	expectContinuous(run);
	EXPECT_TRUE(run.flipsAt.empty());
	EXPECT_GT(run.mismatches, 0) << "one tooth out until the stud returns";
	expectMismatchesWithin(run, 0, c.studOffUntil + 360);
	const auto& cx = getCitroenCxTriggerState();
	EXPECT_FALSE(cx.studMissing);
	EXPECT_EQ(CxSyncSource::FlywheelPlusOne, cx.syncSource);
	EXPECT_NEAR(705.4f, cx.camTeeth * CX_S, 0.5f * CX_S) << "learned from the stud";
}

// Stored cam angle wrong (cam timing moved since): the first pulse is not where
// expected, so parity waits for it to repeat one cycle later.
TEST(citroenCxSynthetic, p1FirstCamAwayFromStoredAngle) {
	CxSimConfig c;
	c.cycles = 6;
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(CX_P1, edges, 0, 0, /* default 705.4 */ 0);

	expectContinuous(run);
	EXPECT_EQ(0, run.mismatches);
	double firstCamAfterSync = firstCamAngleFrom(edges, run.syncAtAngle);
	EXPECT_EQ(firstCamAngleFrom(edges, firstCamAfterSync + 1), run.phaseAtAngle);
}

// A stray cam edge between the first stud and the first real cam pulse is not
// near the stored position, so it does not set parity. (One within 12 teeth of
// the stored position +/- 360 degrees still can, until two real pulses flip it.)
TEST(citroenCxSynthetic, p1StrayCamAfterSyncIgnored) {
	for (auto [start, stray] : { std::pair<float, double>{ 100, 400 }, { 600, 850 } }) {
		CxSimConfig c;
		c.startAngle = start;
		c.cycles = 6;
		c.extraCam = { stray };
		auto edges = makeCxEdges(c);
		auto run = runCxDecoder(CX_P1, edges, 0, 0, c.camAngle);

		expectContinuous(run);
		EXPECT_EQ(0, run.mismatches) << "start " << start;
		EXPECT_EQ(0u, getCitroenCxTriggerState().camReanchorCounter);
	}
}

// ---- 145M1 / cam-check: cam sync only with the engine turning ----

// Both sync from the cam alone. A key-on Hall edge before cranking is ignored,
// so the first real cam pulse anchors the count and nothing has to jump.
// Tooth 0 is the first ring tooth after the cam edge at 300 degrees: ring
// tooth 121 (145M1 position 0; cam-check position 283, its park index + 1).
TEST(citroenCxSynthetic, camAnchoredKeyOnGlitchIgnored) {
	for (auto [type, truthShift] : { std::pair<trigger_type_e, int>{ trigger_type_e::TT_CITROEN_CX_145M1_CRANK, 121 },
			{ trigger_type_e::TT_CITROEN_CX_145_CAM_CHECK, 121 - (CX_CAM_CHECK_PARK_INDEX + CX_TOOTH_COUNT + 1) + CX_CYCLE_TEETH } }) {
		for (double before : { 5'000.0, 50'000.0, 1'150'000.0 }) {
			CxSimConfig c;
			c.camAngle = 300;
			c.camGlitchBeforeStartUs = { before };
			c.cycles = 4;
			auto edges = makeCxEdges(c);
			auto run = runCxDecoder(type, edges, truthShift);

			expectContinuous(run);
			EXPECT_EQ(firstCamAngleFrom(edges, 0), run.syncAtAngle) << "type " << (int)type << " glitch " << before;
			EXPECT_GT(run.checked, 2 * CX_CYCLE_TEETH);
			EXPECT_EQ(0, run.mismatches);
			EXPECT_EQ(0u, getCitroenCxTriggerState().countCorrectionCounter);
			EXPECT_EQ(0u, getCitroenCxTriggerState().camReanchorCounter);
		}
	}
}

// A cam edge within the first few ring teeth of cranking is ignored too: the
// next pulse, one cycle later, syncs.
TEST(citroenCxSynthetic, m1CamRightAtCrankingStartWaitsOneCycle) {
	CxSimConfig c;
	c.camAngle = 105; // start at 100: about 2 ring teeth in
	c.cycles = 4;
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(trigger_type_e::TT_CITROEN_CX_145M1_CRANK, edges, 43);

	expectContinuous(run);
	EXPECT_EQ(firstCamAngleFrom(edges, 106), run.syncAtAngle);
	EXPECT_EQ(0, run.mismatches);
}

TEST(citroenCxSynthetic, m1KeyOnCamGlitchIgnoredEngine) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, trigger_type_e::TT_CITROEN_CX_145M1_CRANK);

	CxSimConfig c;
	c.camAngle = 300;
	c.camGlitchBeforeStartUs = { 50'000 };
	c.cycles = 6;
	auto edges = makeCxEdges(c);
	double firstCam = firstCamAngleFrom(edges, 0);
	bool syncBeforeCam = false;
	CxRpmWatch rpm{ 180 };
	feedCxEngine(eth, edges, [&](const CxEdge& e) {
		rpm.sample();
		if (e.angle < firstCam) {
			syncBeforeCam |= engine->triggerCentral.triggerState.getShaftSynchronized();
		}
	});

	EXPECT_FALSE(syncBeforeCam);
	rpm.expectSane();
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_EQ(0, engine->triggerCentral.cxCountCorrections);
}


// ---- 2026-10-30: ECU reboots at every catch, stud next to a ring tooth edge ----

// One stud pulse about half a tooth off (noise, or an edge drifting into the
// middle of a ring gap): which ring tooth it goes with is a guess, so on its
// own it must not move the count. It used to be applied at once as a one or
// two tooth correction, and taken back a revolution later.
TEST(citroenCxSynthetic, p1AmbiguousStudDoesNotMoveCount) {
	for (double shift : { 0.55, -0.55, 0.62, 1.6 }) {
		CxSimConfig c;
		c.cycles = 6;
		// the stud of revolution 6, after the frame has settled
		double stud = (6 * CX_TOOTH_COUNT - 1 + c.flywheelPhase) * CX_S;
		c.studOffFrom = stud - 0.5;
		c.studOffUntil = stud + 0.5;
		c.extraFlywheel = { stud + shift * CX_S };
		auto run = runCxDecoder(CX_P1, makeCxEdges(c), 0, 0, c.camAngle);

		expectContinuous(run);
		EXPECT_GT(run.checked, 4 * CX_CYCLE_TEETH);
		EXPECT_EQ(0, run.mismatches) << "shift " << shift;
		EXPECT_EQ(0u, getCitroenCxTriggerState().countCorrectionCounter) << "shift " << shift;
	}
}

namespace {

// The car tune of 2026-10-30 (CurrentTune.msq): wasted spark two-wire,
// sequential, fixed 10 degrees, 2.5 ms dwell, MAP averaging, trigger angle 441,
// no stored cam angle (705.4 default)
void setUpCxCarTune(EngineTestHelper& eth) {
	setUpCxEngine(eth, CX_P1, 0);
	engineConfiguration->ignitionMode = IM_WASTED_SPARK;
	engineConfiguration->twoWireBatchIgnition = true;
	engineConfiguration->timingMode = TM_FIXED;
	engineConfiguration->fixedModeTiming = 10;
	engineConfiguration->crankingTimingAngle = 10;
	engineConfiguration->isMapAveragingEnabled = true;
	engineConfiguration->globalTriggerAngleOffset = 441;
	setArrayValues(config->sparkDwellValues, 2.5f);
}

// Hardware order: when a scheduler action and a trigger edge fall due together
// the trigger handler (EXTI handoff, priority 3) runs first: TIM5 (priority 4)
// cannot preempt it, and SingleTimerExecutor runs the due action from inside
// the first schedule() call the handler makes. Actions due less than
// isrWindowUs before an edge are left pending into that edge.
template<typename F>
void feedCxEngineIsrOrder(EngineTestHelper& eth, const std::vector<CxEdge>& edges, int isrWindowUs, F onEdge) {
	engine->scheduler.executeDueOnSchedule = true;
	int nextFastCallbackUs = 0;
	int lastUs = 0;
	for (const auto& e : edges) {
		int nowUs = 1'000'000 + (int)e.timeUs;
		while (nextFastCallbackUs <= nowUs - isrWindowUs) {
			eth.setTimeAndInvokeEventsUs(std::max(nextFastCallbackUs, 1'000'000));
			engine->periodicFastCallback();
			nextFastCallbackUs = std::max(nextFastCallbackUs, 1'000'000) + 5'000;
		}
		lastUs = std::max(lastUs, nowUs - isrWindowUs);
		eth.setTimeAndInvokeEventsUs(lastUs);
		lastUs = std::max(lastUs, nowUs);
		setTimeNowUs(lastUs);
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
	engine->scheduler.executeDueOnSchedule = false;
}

} // namespace

// The car on 2026-10-30: stud just before, on and just after a ring tooth
// edge, jitter swapping the order every few revolutions, accelerating from
// cranking to 1100 rpm with RPM updated once per 720 degrees, the car tune,
// and the production scheduler order. The decoder must not correct the count
// and the engine must keep phase, RPM and sparks.
TEST(citroenCxSynthetic, p1StudOnRingEdgeAcceleratingCarTune) {
	for (float phase : { -0.03f, 0.0f, 0.03f, 0.15f, 0.97f, 1.0f, 1.03f }) {
		EngineTestHelper eth(engine_type_e::TEST_ENGINE);
		setUpCxCarTune(eth);

		CxSimConfig c;
		c.rpm = 150;
		c.rpmEnd = 1100;
		c.ripple = 0.15f;
		c.cycles = 30;
		c.camAngle = 695;
		c.flywheelPhase = phase;
		c.flywheelJitterTeeth = 0.05f;
		CxSparkWatch sparks{ 720.0 * 20 };
		feedCxEngineIsrOrder(eth, makeCxEdges(c), 50, [&](const CxEdge& e) {
			sparks.sample(e);
		});

		const auto& cx = getCitroenCxTriggerState();
		EXPECT_FALSE(hasFirmwareError()) << "phase " << phase;
		EXPECT_EQ(0u, cx.countCorrectionCounter) << "phase " << phase;
		EXPECT_EQ(0u, cx.camReanchorCounter) << "phase " << phase;
		EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase()) << "phase " << phase;
		EXPECT_NEAR(1068, Sensor::getOrZero(SensorType::Rpm), 60) << "phase " << phase;
		EXPECT_GT(sparks.sparksSince(), 30u) << "phase " << phase;
		EXPECT_FALSE(engine->engineState.warnings.isWarningNow(ObdCode::CUSTOM_OUT_OF_ORDER_COIL)) << "phase " << phase;
	}
}

// The catch itself: 170 rpm cranking, then 450 rpm within about a revolution
// and 900 within another, strong firing ripple. RPM lags a whole cycle here
// (once per 720 degrees), so dwell starts late and comes out short
// (dwellUnderChargeCounter, as on the car).
TEST(citroenCxSynthetic, p1CatchCarTune) {
	for (float ripple : { 0.2f, 0.35f }) {
		EngineTestHelper eth(engine_type_e::TEST_ENGINE);
		setUpCxCarTune(eth);

		CxSimConfig c;
		c.rpm = 170;
		c.rpmProfile = { { 0, 170 }, { 2160, 170 }, { 2160 + 400, 450 }, { 2160 + 900, 900 }, { 2160 + 1600, 980 } };
		c.ripple = ripple;
		c.cycles = 8;
		c.camAngle = 695;
		c.flywheelPhase = 0.15f;
		c.flywheelJitterTeeth = 0.05f;
		feedCxEngineIsrOrder(eth, makeCxEdges(c), 50, [](const CxEdge&) {});

		EXPECT_FALSE(hasFirmwareError()) << "ripple " << ripple;
		EXPECT_EQ(0u, getCitroenCxTriggerState().countCorrectionCounter) << "ripple " << ripple;
		EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
		EXPECT_GT(Sensor::getOrZero(SensorType::Rpm), 850);
		// RPM used to lag a whole cycle here and dwell came out short on most
		// sparks (dwellUnderChargeCounter 15-19, the car 6-16); the ring-tooth
		// speed holds it now
		// what is left comes from the +/-20-35 % ripple this test keeps at full
		// size up to 900 rpm
		EXPECT_LE(engine->engineState.dwellUnderChargeCounter, 5) << "ripple " << ripple;
		EXPECT_EQ(0, engine->engineState.sparkOutOfOrderCounter);
	}
}

// ---- 2026-11-09: cam-missing grace, phase from a cam edge before the first stud ----

namespace {

// 145P1 decoder alone: ring teeth after crank sync at which camMissing was
// first set, -1 if never
int ringTeethToCamMissing(const std::vector<CxEdge>& edges) {
	resetCitroenCxTriggerState();
	setCitroenCxP1CamAngle(540);
	const auto& cx = getCitroenCxTriggerState();
	int teethSinceSync = -1;
	for (const auto& e : edges) {
		efitick_t t = cxTimestamp(e);
		if (e.kind == CxEdgeKind::RingRise) {
			handleCitroenCxTrigger(CX_P1, SHAFT_PRIMARY_RISING, t);
			if (teethSinceSync >= 0) {
				teethSinceSync++;
			}
		} else if (e.kind == CxEdgeKind::FlywheelRise) {
			handleCitroenCxTrigger(CX_P1, SHAFT_SECONDARY_RISING, t);
		} else if (e.kind == CxEdgeKind::CamRise) {
			handleCitroenCxCamPulse(CX_P1, t);
		}
		if (cx.crankSynced && teethSinceSync < 0) {
			teethSinceSync = 0;
		}
		if (cx.camMissing) {
			return teethSinceSync;
		}
	}
	return -1;
}

} // namespace

// First cam pulse about 500 ring teeth after stud sync: not missing. It used to
// be flagged at the first ring tooth after sync (counter from power-up), and
// P0341 raised at the next tooth 0.
TEST(citroenCxSynthetic, p1CamMissingWaitsAfterSync) {
	CxSimConfig c;
	c.startAngle = 600;
	c.camFromAngle = 1720;
	c.cycles = 4;
	EXPECT_EQ(-1, ringTeethToCamMissing(makeCxEdges(c)));

	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, CX_P1);
	bool p0341 = false;
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge&) {
		p0341 |= engine->engineState.warnings.isWarningNow(ObdCode::OBD_Camshaft_Position_Sensor_Circuit_Range_Performance);
	});
	EXPECT_FALSE(p0341);
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
}

// Cam dead from power-up: missing after CX_P1_CAM_MISSING_TEETH ring teeth
// from crank sync
TEST(citroenCxSynthetic, p1CamMissingCountsFromSync) {
	CxSimConfig c;
	c.startAngle = 600;
	c.camFromAngle = 1e9;
	c.cycles = 4;
	int teeth = ringTeethToCamMissing(makeCxEdges(c));
	EXPECT_GT(teeth, CX_P1_CAM_MISSING_TEETH - 2);
	EXPECT_LT(teeth, CX_P1_CAM_MISSING_TEETH + 3);
}

// The cycle-start stud missed: the cam edge before the mid-cycle stud (about
// 217 teeth for a cam at 540) still gives phase at that stud
TEST(citroenCxSynthetic, p1PreSyncCamGivesPhaseAtMidStud) {
	CxSimConfig c;
	c.startAngle = 400;
	c.studOffFrom = 700;
	c.studOffUntil = 730;
	c.cycles = 4;
	auto run = runCxDecoder(CX_P1, makeCxEdges(c), 0, 0, c.camAngle);
	expectContinuous(run);
	EXPECT_NEAR(1078.8, run.syncAtAngle, 2);
	EXPECT_EQ(run.syncAtAngle, run.phaseAtAngle);
	EXPECT_GT(run.checked, 2 * CX_CYCLE_TEETH);
	EXPECT_EQ(0, run.mismatches);
	EXPECT_TRUE(run.flipsAt.empty());
}

// A cam edge with the engine turning but not at the stored cam angle from the
// first stud (stray edge): no phase at that stud, it waits for the real cam
TEST(citroenCxSynthetic, p1PreSyncCamAtWrongDistanceIgnored) {
	CxSimConfig c;
	c.startAngle = 600;
	c.extraCam = { 650 };
	c.cycles = 4;
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(CX_P1, edges, 0, 0, c.camAngle);
	expectContinuous(run);
	EXPECT_LT(run.syncAtAngle, 720);
	EXPECT_GE(run.phaseAtAngle, firstCamAngleFrom(edges, 700));
	EXPECT_EQ(0, run.mismatches);
}

// A key-on Hall glitch that happens to sit at the right distance (about 70
// ring teeth) before the first stud: no ring teeth before it, so no phase
TEST(citroenCxSynthetic, p1PreSyncGlitchAtRightDistanceIgnored) {
	CxSimConfig c;
	c.startAngle = 545;
	c.camFromAngle = 800;
	c.camGlitchBeforeStartUs = { 50'000 };
	c.cycles = 4;
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(CX_P1, edges, 0, 0, c.camAngle);
	expectContinuous(run);
	EXPECT_LT(run.syncAtAngle, 720);
	EXPECT_GE(run.phaseAtAngle, firstCamAngleFrom(edges, 0));
	EXPECT_EQ(0, run.mismatches);
}

// ---- 2026-11-10: phase from a pre-sync cam edge is provisional ----

// A stray edge 72 teeth before the mid-cycle stud passes the pre-sync check for
// the cycle-start stud (stored cam 540: 72 teeth before it): phase 360 degrees
// wrong. The first real cam pulse after sync decides, and flips it; it used to
// take two pulses in a row.
TEST(citroenCxSynthetic, p1PreSyncStrayCycleStartWindowFlipsAtFirstCam) {
	CxSimConfig c;
	c.startAngle = 100;
	c.extraCam = { 180 };
	c.cycles = 4;
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(CX_P1, edges, 0, 545, c.camAngle);
	expectContinuous(run);
	EXPECT_NEAR(358.8, run.syncAtAngle, 2);
	EXPECT_EQ(run.syncAtAngle, run.phaseAtAngle) << "provisional phase at the stud";
	EXPECT_EQ(1u, run.flipsAt.size());
	EXPECT_GT(run.checked, 2 * CX_CYCLE_TEETH);
	EXPECT_EQ(0, run.mismatches) << "still wrong after the first real cam pulse";
}

// Same in the other window: mid-cycle stud and the real cam of the first cycle
// missed, a stray edge 217 teeth before the cycle-start stud, which is where a
// cam at 540 sits before a mid-cycle stud
TEST(citroenCxSynthetic, p1PreSyncStrayMidCycleWindowFlipsAtFirstCam) {
	CxSimConfig c;
	c.startAngle = 100;
	c.extraCam = { 180 };
	c.studOffFrom = 350;
	c.studOffUntil = 370;
	c.camOffFrom = 500;
	c.camOffUntil = 600;
	c.cycles = 4;
	auto edges = makeCxEdges(c);
	auto run = runCxDecoder(CX_P1, edges, 0, 1265, c.camAngle);
	expectContinuous(run);
	EXPECT_NEAR(718.8, run.syncAtAngle, 2);
	EXPECT_EQ(run.syncAtAngle, run.phaseAtAngle);
	EXPECT_EQ(1u, run.flipsAt.size());
	EXPECT_GT(run.checked, CX_CYCLE_TEETH);
	EXPECT_EQ(0, run.mismatches);
}

// The flip at the first cam pulse on the engine: RPM and index 0 stay right
// (onCitroenCxCamPulse restarts the RPM period at the previous revolution start)
TEST(citroenCxSynthetic, p1PreSyncStrayFlipEngine) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxEngine(eth, CX_P1);

	CxSimConfig c;
	c.startAngle = 100;
	c.extraCam = { 180 };
	c.cycles = 6;
	CxRpmWatch rpm{ 180 };
	feedCxEngine(eth, makeCxEdges(c), [&](const CxEdge&) {
		rpm.sample();
	});

	rpm.expectSane();
	EXPECT_TRUE(engine->triggerCentral.triggerState.hasSynchronizedPhase());
	EXPECT_NEAR(540, getCitroenCxTriggerState().lastCamAngle, 2 * CX_S);
	EXPECT_FALSE(getCitroenCxTriggerState().phaseFromPreSyncCam);
}

// Crash report: the coils an ignition event drives, as written to the breadcrumb.
// Car tune, wasted spark two-wire, firing order 1-3-4-2: 1+4 and 3+2.
TEST(citroenCxSynthetic, ignitionEventCoilMask) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxCarTune(eth);

	CxSimConfig c;
	c.rpm = 300;
	c.cycles = 4;
	feedCxEngine(eth, makeCxEdges(c), [](const CxEdge&) {});

	ASSERT_TRUE(engine->ignitionEvents.isReady);
	EXPECT_EQ(0b1001, engine->ignitionEvents.elements[0].coilMask);
	EXPECT_EQ(0b0110, engine->ignitionEvents.elements[1].coilMask);
	EXPECT_EQ(0b1001, engine->ignitionEvents.elements[2].coilMask);
	EXPECT_EQ(0b0110, engine->ignitionEvents.elements[3].coilMask);
}

// ---- 2026-11-13: dwell from the ring-tooth speed ----

namespace {

// Coil charge actually delivered per spark (dwell start to spark), against the
// target dwell at the dwell start
struct CxDwellWatch {
	struct Spark {
		double onUs;
		double offUs;
		float targetMs;
		double ratio() const {
			return (offUs - onUs) / (1000.0 * targetMs);
		}
	};
	std::map<IgnitionEvent*, std::pair<double, float>> charging;
	std::vector<Spark> sparks;

	CxDwellWatch() {
		engine->onIgnitionEvent = [this](IgnitionEvent* event, bool on) {
			double nowUs = NT2US(getTimeNowNt());
			if (on) {
				charging[event] = { nowUs, engine->ignitionState.getDwell() };
				return;
			}
			auto it = charging.find(event);
			if (it != charging.end()) {
				sparks.push_back({ it->second.first, nowUs, it->second.second });
				charging.erase(it);
			}
		};
	}

	~CxDwellWatch() {
		engine->onIgnitionEvent = nullptr;
	}

	// sparks whose dwell started at or after fromUs; prints them on one line
	std::vector<Spark> from(double fromUs, const char* name) const {
		std::vector<Spark> result;
		std::string text;
		for (const auto& spark : sparks) {
			if (spark.onUs >= fromUs) {
				result.push_back(spark);
				char buffer[32];
				snprintf(buffer, sizeof(buffer), " %.2f/%.1f", (spark.offUs - spark.onUs) / 1000, spark.targetMs);
				text += buffer;
			}
		}
		printf("DWELL %s: %d sparks, delivered/target ms:%s\n", name, (int)result.size(), text.c_str());
		return result;
	}
};

void expectDwellWithin(const std::vector<CxDwellWatch::Spark>& sparks, double tolerance) {
	for (const auto& spark : sparks) {
		EXPECT_NEAR(1, spark.ratio(), tolerance) << "dwell " << (spark.offUs - spark.onUs) / 1000
			<< " ms against " << spark.targetMs << " ms at " << spark.onUs / 1e6 << " s";
	}
}

// .teeth CSV (SD trigger log): Primary = ring gear, Cam 1 = cam Hall, Cam 2 = stud
std::vector<CxEdge> readTeethFile(const char* path) {
	std::vector<CxEdge> edges;
	FILE* f = fopen(path, "r");
	if (!f) {
		ADD_FAILURE() << "cannot open " << path;
		return edges;
	}
	char line[256];
	fgets(line, sizeof(line), f);
	double t0 = -1;
	int prev[3] = { -1, -1, -1 };
	while (fgets(line, sizeof(line), f)) {
		double t;
		int primary, cam1, cam2;
		if (sscanf(line, "%lf, %d, %d, %d", &t, &primary, &cam1, &cam2) != 4) {
			continue;
		}
		if (t0 < 0) {
			t0 = t;
		}
		double us = (t - t0) * 1e6;
		if (prev[0] >= 0 && primary != prev[0]) {
			edges.push_back({ -1, primary ? CxEdgeKind::RingRise : CxEdgeKind::RingFall, -1, us });
		}
		if (prev[2] >= 0 && cam2 != prev[2]) {
			edges.push_back({ -1, cam2 ? CxEdgeKind::FlywheelRise : CxEdgeKind::FlywheelFall, -1, us });
		}
		if (prev[1] >= 0 && cam1 != prev[1]) {
			edges.push_back({ -1, cam1 ? CxEdgeKind::CamRise : CxEdgeKind::CamFall, -1, us });
		}
		prev[0] = primary;
		prev[1] = cam1;
		prev[2] = cam2;
	}
	fclose(f);
	return edges;
}

// The firststart tune: 2.5 ms x 1.16 at 12 V running, 3.5 ms cranking
void setUpCxDwell() {
	setArrayValues(config->sparkDwellValues, 2.9f);
	setArrayValues(config->dwellVoltageCorrValues, 1.0f);
	engineConfiguration->ignitionDwellForCrankingMs = 3.5f;
}

// Edge time of the n-th ring rise after crank sync
struct CxSyncWatch {
	int risesAfterSync = -1;
	double secondRevolutionUs = 1e18;

	void sample(const CxEdge& e) {
		if (risesAfterSync < 0 && getCitroenCxTriggerState().crankSynced) {
			risesAfterSync = 0;
		}
		if (risesAfterSync >= 0 && e.kind == CxEdgeKind::RingRise && ++risesAfterSync == CX_TOOTH_COUNT) {
			secondRevolutionUs = 1'000'000 + e.timeUs;
		}
	}
};

} // namespace

// The start attempt of 2026-11-13 (re_24.teeth, SD trigger log, unit 1, 10 Nov
// build): cranking at 160 rpm, firing, run-up to 650 rpm in about a second, run
// down to a stop. On the car the coils got 3.6-4.1 ms while cranking and
// 0.8-2.8 ms against 2.9 ms while it ran up: the dwell angle came from an RPM
// updated once per 720 degrees.
TEST(citroenCxSynthetic, p1DwellReplayRe24) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxCarTune(eth);
	setUpCxDwell();

	auto edges = readTeethFile("tests/trigger/resources/citroen-cx-re24.teeth");
	ASSERT_GT(edges.size(), 4000u);
	CxDwellWatch dwell;
	CxSyncWatch sync;
	feedCxEngineIsrOrder(eth, edges, 50, [&](const CxEdge& e) {
		sync.sample(e);
	});

	auto sparks = dwell.from(sync.secondRevolutionUs, "re_24");
	EXPECT_GT(sparks.size(), 15u);
	expectDwellWithin(sparks, 0.15);
	EXPECT_EQ(0, engine->engineState.sparkOutOfOrderCounter);
	EXPECT_EQ(0, engine->engineState.overDwellCanceledCounter);
	EXPECT_FALSE(hasFirmwareError());
}

// Run-up from 160 to 900 rpm in about a second and back down, with cranking
// compression ripple that fades with speed
TEST(citroenCxSynthetic, p1DwellRunUpAndDown) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	setUpCxCarTune(eth);
	setUpCxDwell();

	CxSimConfig c;
	c.rpm = 160;
	// 2 cycles cranking, 160 -> 900 rpm over ~1 s (mean 530 rpm: 3180 deg),
	// 900 -> 200 rpm over ~1 s, a cycle at 200
	c.rpmProfile = { { 0, 160 }, { 1440, 160 }, { 1440 + 3180, 900 }, { 1440 + 3180 + 3300, 200 }, { 1440 + 3180 + 3300 + 720, 200 } };
	c.ripple = 0.25f;
	c.rippleRefRpm = 160;
	c.cycles = 13;
	c.camAngle = 695;
	c.flywheelPhase = 0.35f;
	auto edges = makeCxEdges(c);
	CxDwellWatch dwell;
	CxSyncWatch sync;
	double runningAtAngle = -1;
	feedCxEngineIsrOrder(eth, edges, 50, [&](const CxEdge& e) {
		sync.sample(e);
		if (runningAtAngle < 0 && engine->rpmCalculator.isRunning()) {
			runningAtAngle = e.angle;
		}
	});

	auto sparks = dwell.from(sync.secondRevolutionUs, "run-up");
	EXPECT_GT(sparks.size(), 40u);
	expectDwellWithin(sparks, 0.15);
	EXPECT_EQ(0, engine->engineState.sparkOutOfOrderCounter);
	EXPECT_EQ(0, engine->engineState.overDwellCanceledCounter);
	EXPECT_FALSE(hasFirmwareError());

	// Cranking to running within a revolution of crossing cranking.rpm (450)
	double crossing = c.startAngle + 1440 + 3180 * (450 - 160) / (900 - 160.0);
	EXPECT_GE(runningAtAngle, crossing - 90) << "running before the crank got there";
	EXPECT_LE(runningAtAngle, crossing + 360) << "running more than a revolution late";
}

/*
 * @file test_trigger_scheduler.cpp
 *
 * The production SingleTimerExecutor runs actions that are already due from
 * inside schedule(), so from within the trigger handler. Overdwell protection
 * is such an action: it takes its spark out of the tooth-based queue
 * (TriggerScheduler::cancel) while scheduleEventsUntilNextTriggerTooth may be
 * handing events over to the time-based scheduler. That handover used to
 * detach the whole queue, so the cancel walked a null list head.
 */

#include "pch.h"

namespace {

struct Fired {
	int count = 0;
};

void onFired(Fired* fired) {
	fired->count++;
}

int overdwellCount = 0;

// What overFireSparkAndPrepareNextSchedule does with the queue
void overdwell(AngleBasedEvent* event) {
	overdwellCount++;
	engine->module<TriggerScheduler>()->cancel(event);
}

// bAngle: where the second spark waits, 0..20 means due on the same tooth
void runOverdwellDuringHandover(float bAngle) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	engine->rpmCalculator.setRpmValue(1000);
	auto& ts = engine->module<TriggerScheduler>();

	Fired a;
	Fired b;
	AngleBasedEvent eventA;
	AngleBasedEvent eventB;
	ts->schedule("a", &eventA, 5, action_s::make<onFired>(&a));
	ts->schedule("b", &eventB, bAngle, action_s::make<onFired>(&b));

	// b's overdwell protection is due now: its timer interrupt waits behind the
	// trigger handler and runs from the first schedule() call the handler makes
	overdwellCount = 0;
	scheduling_s overdwellTimer;
	engine->scheduler.schedule("overdwell", &overdwellTimer, getTimeNowNt(), action_s::make<overdwell>(&eventB));

	engine->scheduler.executeDueOnSchedule = true;
	ts->scheduleEventsUntilNextTriggerTooth(1000, getTimeNowNt(), 0, 20);
	engine->scheduler.executeDueOnSchedule = false;
	EXPECT_EQ(1, overdwellCount);

	// the rest of the cycle
	eth.moveTimeForwardAndInvokeEventsUs(200'000);
	ts->scheduleEventsUntilNextTriggerTooth(1000, getTimeNowNt(), 20, 719);
	eth.moveTimeForwardAndInvokeEventsUs(200'000);

	EXPECT_EQ(1, a.count);
	EXPECT_EQ(0, b.count) << "spark fired again after its overdwell protection";

	ts->cancel(&eventA);
	ts->cancel(&eventB);
}

} // namespace

// Nothing queued: cancel must not walk a null head
TEST(TriggerScheduler, cancelWithEmptyQueue) {
	EngineTestHelper eth(engine_type_e::TEST_ENGINE);
	AngleBasedEvent event;
	engine->module<TriggerScheduler>()->cancel(&event);
}

TEST(TriggerScheduler, overdwellDuringHandoverSparkDueLater) {
	runOverdwellDuringHandover(100);
}

TEST(TriggerScheduler, overdwellDuringHandoverSparkDueSameTooth) {
	runOverdwellDuringHandover(15);
}

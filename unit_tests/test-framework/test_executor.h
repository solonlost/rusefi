/*
 * @file test_executor.h
 * implementation of ExecutorInterface used by unit tests
 *
 *  Created on: Jan 9, 2019
 * @author Andrey Belomutskiy, (c) 2012-2020
 */

#pragma once

#include "scheduler.h"
#include "event_queue.h"

class TestExecutor : public Scheduler {
public:
	~TestExecutor();

	void schedule(const char *msg, scheduling_s *scheduling, efitick_t timeNt, action_s const& action) override;
	void cancel(scheduling_s* scheduling) override;

	void clear();
	int executeAll(efitimeus_t nowUs);
	int executeAllNt(efitick_t nowNt);
	int size();
	scheduling_s * getHead();
	scheduling_s * getForUnitTest(int index);

	void setMockExecutor(Scheduler* exec);

	// The production SingleTimerExecutor runs every action that is already due
	// from inside schedule(), that is from whichever interrupt is scheduling (the
	// trigger handler). Off by default: tests then only run actions from
	// setTimeAndInvokeEvents*().
	bool executeDueOnSchedule = false;
private:
	bool m_executingDue = false;
	EventQueue schedulingQueue;
	Scheduler* m_mockExecutor = nullptr;
};

#include "pch.h"

#include "event_queue.h"

bool TriggerScheduler::assertNotInList(AngleBasedEvent *head, AngleBasedEvent *element) {
	/* this code is just to validate state, no functional load*/
	decltype(head) current;
	int counter = 0;
	LL_FOREACH2(head, current, nextToothEvent) {
		if (++counter > QUEUE_LENGTH_LIMIT) {
			firmwareError(ObdCode::CUSTOM_ERR_LOOPED_QUEUE, "Looped queue?");
			return false;
		}

		if (current == element) {
			/**
			 * for example, this might happen in case of sudden RPM change if event
			 * was not scheduled by angle but was scheduled by time. In case of scheduling
			 * by time with slow RPM the whole next fast revolution might be within the wait
			 */
			warning(ObdCode::CUSTOM_RE_ADDING_INTO_EXECUTION_QUEUE, "re-adding element into event_queue");
			return true;
		}
	}

	return false;
}

// Unlinks element if it is in the list. Safe on an empty list (utlist's
// LL_DELETE2 dereferences a null head).
static void removeFromList(AngleBasedEvent *&head, AngleBasedEvent *element) {
	AngleBasedEvent **link = &head;
	int counter = 0;
	while (*link) {
		if (++counter > QUEUE_LENGTH_LIMIT) {
			firmwareError(ObdCode::CUSTOM_ERR_LOOPED_QUEUE, "Looped queue?");
			return;
		}
		if (*link == element) {
			*link = element->nextToothEvent;
			element->nextToothEvent = nullptr;
			return;
		}
		link = &(*link)->nextToothEvent;
	}
}

void TriggerScheduler::schedule(const char *msg, AngleBasedEvent* event, angle_t angle, action_s const& action) {
	event->setAngle(angle);

	schedule(msg, event, action);
}

/**
 * Schedules 'action' to occur at engine cycle angle 'angle'.
 *
 * @return true if event corresponds to current tooth and was time-based scheduler
 *         false if event was put into queue for scheduling at a later tooth
 */
bool TriggerScheduler::scheduleOrQueue(const char *msg, AngleBasedEvent *event,
		efitick_t edgeTimestamp,
		angle_t angle,
		action_s action,
		float currentPhase, float nextPhase) {
	event->setAngle(angle);

    // *kludge* naming mess: if (shouldSchedule) { scheduleByAngle } else { schedule } see header for more details
	if (event->shouldSchedule(currentPhase, nextPhase)) {
		// if we're due now, just schedule the event
		scheduleByAngle(
			&event->eventScheduling,
			edgeTimestamp,
			event->getAngleFromNow(currentPhase),
			action
		);

		return true;
	} else {
		// If not due now, add it to the queue to be scheduled later
		schedule(msg, event, action);

		return false;
	}
}

void TriggerScheduler::schedule(const char *msg, AngleBasedEvent* event, action_s const& action) {
	if (event->getAngle() < 0) {
	    // at the moment we expect API consumer to wrap angle. shall we do the wrapping in the enginePhase setter?
	    // i.e. what is the best level to take care of the range constraint?
		criticalError("Negative angle %s %f", msg, event->getAngle());
	}

	event->action = action;

	{
		chibios_rt::CriticalSectionLocker csl;

		// TODO: This is O(n), consider some other way of detecting if in a list,
		// and consider doubly linked or other list tricks.

		if (!assertNotInList(m_angleBasedEventsHead, event) && !assertNotInList(m_dueEventsHead, event)) {
			// Use Append to retain some semblance of event ordering in case of
			// time skew.  Thus on events are always followed by off events.
			LL_APPEND2(m_angleBasedEventsHead, event, nextToothEvent);
		}
	}
}

void TriggerScheduler::cancel(AngleBasedEvent* event) {
	chibios_rt::CriticalSectionLocker csl;

	removeFromList(m_angleBasedEventsHead, event);
	removeFromList(m_dueEventsHead, event);
}

void TriggerScheduler::scheduleEventsUntilNextTriggerTooth(float rpm,
							   efitick_t edgeTimestamp, float currentPhase, float nextPhase) {

	if (rpm == 0) {
		 // this might happen for instance in case of a single trigger event after a pause
		return;
	}

	{
		chibios_rt::CriticalSectionLocker csl;

		// Move the events due before the next tooth, in order, to the due list.
		// The queue itself stays in place: the old code detached all of it while
		// handing events over, and a cancel() from an action run inside that
		// handover (overdwell protection) walked a null list head.
		AngleBasedEvent **dueTail = &m_dueEventsHead;
		while (*dueTail) {
			dueTail = &(*dueTail)->nextToothEvent;
		}
		AngleBasedEvent **link = &m_angleBasedEventsHead;
		int counter = 0;
		while (*link) {
			if (++counter > QUEUE_LENGTH_LIMIT) {
				firmwareError(ObdCode::CUSTOM_ERR_LOOPED_QUEUE, "Looped queue?");
				return;
			}
			AngleBasedEvent *current = *link;
			if (current->shouldSchedule(currentPhase, nextPhase)) {
				*link = current->nextToothEvent;
				current->nextToothEvent = nullptr;
				*dueTail = current;
				dueTail = &current->nextToothEvent;
			} else {
				link = &current->nextToothEvent;
			}
		}
	}

	// Hand them over one at a time. Scheduling may run due actions right here
	// (SingleTimerExecutor), and those may cancel an event still on the due list.
	while (true) {
		AngleBasedEvent *current;
		{
			chibios_rt::CriticalSectionLocker csl;

			current = m_dueEventsHead;
			if (!current) {
				break;
			}
			m_dueEventsHead = current->nextToothEvent;
			current->nextToothEvent = nullptr;
		}

		// time to fire a spark which was scheduled previously
		scheduling_s * sDown = &current->eventScheduling;

#if SPARK_EXTREME_LOGGING
		efiPrintf("time to invoke [%.1f, %.1f) %d %d",
			  currentPhase, nextPhase, getRevolutionCounter(), time2print(getTimeNowUs()));
#endif /* SPARK_EXTREME_LOGGING */

		// In case this event was scheduled by overdwell protection, cancel it so
		// we can re-schedule at the correct time
		// [tag:overdwell]
		engine->scheduler.cancel(sDown);

		scheduleByAngle(
			sDown,
			edgeTimestamp,
			current->getAngleFromNow(currentPhase),
			current->action
		);
	}
}

bool AngleBasedEvent::shouldSchedule(float currentPhase, float nextPhase) const {
	return isPhaseInRange(this->enginePhase, currentPhase, nextPhase);
}

float AngleBasedEvent::getAngleFromNow(float currentPhase) const {
	float angleOffset = this->enginePhase - currentPhase;
	if (angleOffset < 0) {
		angleOffset += engine->engineState.engineCycle;
	}

	return angleOffset;
}

#if EFI_UNIT_TEST
// todo: reduce code duplication with another 'getElementAtIndexForUnitText'
AngleBasedEvent * TriggerScheduler::getElementAtIndexForUnitTest(int index) {
	AngleBasedEvent * current;

	LL_FOREACH2(m_angleBasedEventsHead, current, nextToothEvent)
	{
		if (index == 0)
			return current;
		index--;
	}
	criticalError("getElementAtIndexForUnitText: null");
	return nullptr;
}
#endif /* EFI_UNIT_TEST */

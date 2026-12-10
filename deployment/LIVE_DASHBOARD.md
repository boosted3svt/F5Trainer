# Live instructor dashboard

The interactive [dashboard preview](dashboard-preview.html) demonstrates guided controls with sample objects. It runs locally in a browser. The production dashboard now implements this interaction design against the exercise repository.

## Instructor workflow

Select a VIP to reveal its traffic rate and Start/Stop controls. Display its default pool and member health beside it. Each VIP has an independent request rate, and shared pools aggregate the attributed traffic. With no VIP selected, rate controls stay hidden. Form validation identifies missing fields beside their controls before submission.

Choose a fault type, then its eligible targets. A pool-member fault reveals the pool selector, followed by the members belonging to that pool. Choose a persistent failure or a cycle, which reveals separate down and healthy durations. The active issues panel shows the target, phase and Start/Stop/Delete controls. Restrict incompatible faults on the same target and explain the existing issue inline.

A Pause exercise control pauses all automatic traffic and fault progression. Resume continues from the retained phase. Instructor activity shows applied changes and trainee mitigation separately. Time remains an internal engine coordinate. Routine instructor actions use rates and durations.

Scenario selection, authoring, checkpoints and trainee review remain accessible from the console navigation. The preview concentrates on the live exercise controls.

## Runtime integration implemented

1. Add persistent workload generators and recurring fault definitions to the existing versioned runtime state. Each definition stores its appliance, target, enabled state and recurrence cursor. Older snapshots load with empty generator/fault collections.
2. Run one container-owned scheduler process. Use monotonic elapsed time and bounded transactions to call the deterministic advancement engine. Use whole requests per second with one-second logical ticks. Serialize scheduler updates with trainee and instructor writes through the repository. Fault boundaries remain ordered independently of tick frequency.
3. Coordinate pause, checkpoint restore and scenario replacement with the scheduler using the existing world replacement lock. Reset the wall-time anchor on replacement or process restart. Resume saved logical progress without generating a backlog for container downtime.
4. Apply health faults through a separate effective overlay over existing health inputs. Stopping/deleting one fault removes its contribution and preserves underlying scenario health, topology and trainee administration. Define precedence for overlapping node/member/topology failures.
5. Render status from repository reads and refresh the dashboard automatically. HTML forms remain the mutation entry points. Package all scripts/styles locally for offline use. Use conditional controls, native validation and inline error redisplay. Preserve the existing CLI and deterministic manual stepping when live scheduling is paused.

## Runtime behavior

- Owner approved continuous traffic and faults while the trainee is disconnected, until the instructor pauses the exercise.
- Owner approved keeping the underlying fault active after administrative mitigation until the instructor stops it. Re-enabling the object can expose the failure again.
- Implemented resolution is one second, with one-second minimum fault durations and exercise-wide Pause/Resume. Each generator accepts 0–1000 whole requests per second. Native manual stepping is available while live scheduling is paused.

## Acceptance

Validate multiple VIP rates into one pool, faults across scheduled boundaries, independent node/member failures, conflicts, stop/delete restoration, pause/resume, checkpoint restart, scenario replacement, HA ownership changes and stale/deleted targets. Test that background activity continues without a browser and never duplicates ticks across container restart. Verify the GUI with keyboard input and on narrow screens.

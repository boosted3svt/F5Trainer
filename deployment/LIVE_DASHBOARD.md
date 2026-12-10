# Live instructor dashboard proposal

The interactive [dashboard preview](dashboard-preview.html) demonstrates guided controls with sample objects. It runs locally in a browser. It is the proposed interaction design for the production dashboard.

## Instructor workflow

Select a VIP to reveal its traffic rate and Start/Stop controls. Display its default pool and member health beside it. Each VIP has an independent request rate, and shared pools aggregate the attributed traffic. With no VIP selected, rate controls stay hidden. Form validation identifies missing fields beside their controls before submission.

Choose a fault type, then its eligible targets. A pool-member fault reveals the pool selector, followed by the members belonging to that pool. Choose a persistent failure or a cycle, which reveals separate down and healthy durations. The active issues panel shows the target, phase and Start/Stop/Delete controls. Restrict incompatible faults on the same target and explain the existing issue inline.

A Pause exercise control pauses all automatic traffic and fault progression. Resume continues from the retained phase. Instructor activity shows applied changes and trainee mitigation separately. Time remains an internal engine coordinate. Routine instructor actions use rates and durations.

Scenario selection, authoring, checkpoints and trainee review remain accessible from the console navigation. The preview concentrates on the live exercise controls.

## Runtime integration

1. Add persistent workload generators and recurring fault definitions to the existing versioned runtime state. Each definition stores its appliance, target, enabled state and recurrence cursor. Older snapshots load with empty generator/fault collections.
2. Run one container-owned scheduler process. Use monotonic elapsed time and bounded transactions to call the deterministic advancement engine. Carry fractional requests between ticks. Serialize scheduler updates with trainee and instructor writes through the repository. Fault boundaries remain ordered independently of tick frequency.
3. Coordinate pause, checkpoint restore and scenario replacement with the scheduler using the existing world replacement lock. Reset the wall-time anchor on replacement or process restart. Resume saved logical progress without generating a backlog for container downtime.
4. Apply health faults through a separate effective overlay over existing health inputs. Stopping/deleting one fault removes its contribution and preserves underlying scenario health, topology and trainee administration. Define precedence for overlapping node/member/topology failures.
5. Render status from repository reads and refresh the dashboard automatically. HTML forms remain the mutation entry points. Package all scripts/styles locally for offline use. Use conditional controls, native validation and inline error redisplay. Preserve the existing CLI and deterministic manual stepping when live scheduling is paused.

## Decisions for owner review

- Continue while the trainee is disconnected, or pause automatically.
- Continue an underlying fault after administrative mitigation, or end it automatically. If automatic termination is selected, define accepted mitigation predicates per fault type. Recovering a health result alone may be a cycle's normal healthy interval.
- Default proposal is one-second scheduler resolution, minimum one-second fault durations, and exercise-wide Pause/Resume. Subsecond scheduling would require a broader time representation change.

## Acceptance

Validate multiple VIP rates into one pool, faults across scheduled boundaries, independent node/member failures, conflicts, stop/delete restoration, pause/resume, checkpoint restart, scenario replacement, HA ownership changes and stale/deleted targets. Test that background activity continues without a browser and never duplicates ticks across container restart. Verify the GUI with keyboard input and on narrow screens.

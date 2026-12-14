# Hill-climbing a metric

For "make X faster (or smaller) until Y": repeated improvement of one measurable thing. A one-off slowness is
the main procedure, not this loop.

1. **Pick a case that shows the complaint**, with realistic data size, history and concurrency. If no case
   reproduces it, fix the reproduction first.
2. **Fix one metric, its direction and a stop rule** that pairs a target with a minimum number of attempts
   ("at least 50% better than baseline and at least 10 attempts"), so one lucky early win does not end the run.
3. **Build the measuring command, prove it can tell cases apart, then freeze it.** Vet it with
   [benchmark-checklist.md](benchmark-checklist.md) and make it print its error count and how much work it did.
   Record the baseline and a green run of the tests that must keep passing.
4. **Keep an attempt log outside the repo** (one row per attempt: hypothesis, change, before, after, tests,
   kept or reverted) and read it before each attempt.
5. **One change, one measurement, keep or revert.** Each hypothesis names a mechanism ("move X off the start-up
   path because it blocks the first render"), not "try caching something". Keep a change only when the metric
   moves past the noise and the tests stay green; otherwise revert it fully. One commit per kept change.
6. **Past the first plateau**, after several reverts in a row: change category, combine near-misses, re-read the
   code. Correctness and simplicity outrank the number.
7. **Stop** when the rule is met or the ideas left are not worth their cost. Never loosen the rule to meet it.

Report: metric and target, baseline to final with the percentage, attempts kept and reverted, one line per kept
change, the log's path, and the next idea you would try.

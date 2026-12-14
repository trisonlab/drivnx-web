# Benchmark checklist

Use it for every performance number you report or act on: a before and after, a regression claim, a choice
between libraries or settings. Answer each question with evidence from a run, not from reading the code.

Before running: write the claim you expect to make, in the words you would ship ("export is 30% faster at p50
on the 60k-row dataset"); read what the measuring script times and ignores; check the machine is idle
(`uptime`, `nproc`) or alternate the sides so both see the same noise, and say so.

1. **What limits it?** Name the limiter (CPU on one core, I/O wait, the database, the load generator) from a
   profiling run you do not report, since profilers slow the work. A change that did not move the number is
   explained by the limiter: find it before calling the change useless.
2. **Was each side set up like production?** Release builds, production flags, pools, batching, caches as warm
   as production sees them, same versions and data. A side on defaults compares configurations, not code: tune
   it and measure again before picking a winner.
3. **Does the number break a limit?** Compare with disk and network bandwidth, cores times cost per operation,
   and the share of time the changed part took (removing 10% of the work can save at most about 11%). A result
   past a limit measured a cache, a no-op or a bug.
4. **Did it error?** Count failures and non-success responses and check outputs are correct. Rejections are fast,
   timeouts slow. Add the count if the script lacks it.
5. **Does it repeat?** At least 5 runs per side, alternated (A, B, A, B) so warm-up and drift favour neither.
   Report the median and range. A gap smaller than the run-to-run spread is no measurable difference.
6. **Does it matter end to end?** Next to a micro result, measure the path a user waits on with realistic sizes
   and concurrency, and give the micro result as a share of it.
7. **Did the work happen?** Confirm it ran inside the timed region: the request arrived, rows were written, the
   result was used. Lazy code, unawaited promises and timeouts time work that never ran.

One quick ballpark the user asked for may be a single run: still check 4 and 7 and say it is one run. A choice
between options is never a ballpark.

## Report
- Verdict first: **faster**, **slower**, **no measurable difference** or **inconclusive**.
- One number with its unit, run count, range and limiter: "p50 41 ms -> 33 ms, median of 7 runs per side, range
  32-35 ms after, bound by JSON parsing on one core".
- Inconclusive when the limiter is unknown, a side ran untuned, or 4 or 7 could not be checked; name the gap.

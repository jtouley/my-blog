---
layout: post
title: "Your Coding Agent Writes Tests That Pass. Mutation Testing Checks They'd Fail."
date: 2027-01-21
description: "Mutation testing scoped to the functions a branch changed, run as part of the definition of done, so the tests a coding agent writes have to fail when the code is wrong."
categories: data ai engineering
theme: ai-code-checks
series: Gates for coding agents
image: https://jtouley.github.io/my-blog/assets/images/mutation-survivor.png
---

A spreadsheet that says `03/04/69` could mean 1969 or 2069, and the libraries that read it don't agree. Polars reads 69 as 2069; DuckDB reads it as 1969. That matters in [md_data_explorer](https://github.com/jtouley/md_data_explorer), my desktop app that answers questions about a spreadsheet of patients, because a date in the wrong century changes every answer built on it. In November a coding agent working in the repository gave both libraries one stated rule, 00 through 69 in the 2000s and 70 through 99 in the 1900s, and wrote tests for it. The tests passed.

On the Polars side they would have passed without the rule, too. Polars' own pivot for two-digit years, the point where it switches centuries, happens to match the stated default, so no test with a two-digit year ever depended on the new Polars code. Coverage had no way to see that, because the lines ran.

Mutation testing does see it, because it makes one small change to the code at a time and reruns the tests. Each changed version is a mutant, killed if a test fails and a survivor if none does. The mutation pass on that change found the gap, and the commit that closed it is titled "kill the century mutants." It added a test with years written in full, so that only the century rule could move them, and all 159 mutants of the three functions involved were killed.

Here is that gap rebuilt on a scratch branch for this post, on December 22: I dropped the one test case that covers the stated default and ran mutmut, a mutation testing tool for Python, on that function, `date_expr`, again.

![Output card titled "Flip one comparison, and the suite still passes". Step 1: mutmut changes one character in date_expr, readings.py line 127, mutant 54: "pl.when(in_2000s & (year % 100 >= pivot))" becomes "pl.when(in_2000s & (year % 100 > pivot))". Step 2, with one test case dropped, an amber "survived" badge: "x_date_expr__mutmut_54: survived" and "54 of 67 mutants killed, 13 survived". Step 3, the case that kills it, a teal "killed" badge: pytest.param with century "pivot", expected years 2050, 2069, 1970, 1999, 2000, 2069, 1970, 1985, and id "stated_default", and the failure it produces against the mutant: "FAILED ...CenturyOnFourDigitYears... stated_default. At index 6 diff: datetime.date(2070, 6, 15) != datetime.date(1970, 6, 15)". Footer: real runs on December 22, 2026 (UTC), md_data_explorer at 4626dc7, mutmut 3.8.1; step 2 on a scratch branch that drops the stated_default case from tests/contracts/test_readings_edges.py, step 3 on main with mutant 54 applied by hand; on main all 67 mutants are killed.](https://jtouley.github.io/my-blog/assets/images/mutation-survivor.png)

Mutant 54 turns `>=` into `>`, so 2070 stays in the 2000s instead of moving back to the 1900s. With that one case gone, nothing in a suite of more than 7,000 tests notices. Twelve more mutants survive with it, all in or feeding that condition, including one that sets the pivot to `None`. Put the case back and the test fails against the mutant on the seventh date. The test writes June 15, 2070 in full, so Polars' own pivot plays no part, and the rule should turn it into 1970.

Coverage reports which lines a test executed. Mutation testing reports whether any test would notice if those lines were wrong. A coding agent asked to make a change pass will produce tests that pass, and a test that passes against a wrong line still reports that line as tested. So in md_data_explorer, before anyone reviews a branch, the builder runs a local check that the suite kills the mutants of whatever the branch changed. The Rust ports in [The Rewrite You Don't Ship]({{ site.baseurl }}{% post_url 2027-01-19-the-rewrite-you-dont-ship %}) turned up bugs the original suites had passed, by asking questions no test asked, while mutation testing checks the tests a suite already has.

*This is the second of three posts on gates for coding agents. [Rules in the Prompt Are Suggestions. Hooks Are Rules.]({{ site.baseurl }}{% post_url 2027-01-14-hooks-are-rules %}) (Thursday, January 14) gated what the agent does; this one tests its tests, and "Ratchets: Quality Budgets That Only Move One Way" (Thursday, January 28) keeps the bar from dropping.*

## Mutate only the functions the branch changed

Run over a whole codebase, mutation testing is too slow for every change, which is why it usually ends up in a nightly job. In md_data_explorer the per-change gate is `make mutation-changed`, and it never mutates more than the branch touched.

`scripts/mutation_changed.py` reads `git diff -U0` against `origin/main` and finds every function or method whose span a hunk touches, counting from its first decorator and including lines the branch deleted from the base's copy. Each one becomes a mutmut pattern such as `clinical_analytics.contracts.readings.x_date_expr__mutmut_*`. A renamed module counts as entirely changed, since every mutant's name carries the module path. The script also hands mutmut a glob per function so its clean run picks only that function's tests; without one, mutmut runs the whole suite.

To see what that costs, I ran it on December 22 against the latest merged pull request, #174, which added a sprawl ratchet, deleted dead code it found across eleven files and edited one function, `open_store_connection`. The script scoped the run to that function:

```text
mutation-changed: PASS: 25/25 killed, 0 unkilled
  clinical_analytics.storage.datastore.x_open_store_connection: 25 mutants: 25 killed
```

That took 37 seconds with mutants already generated. On a fresh checkout it took 7 minutes 16 seconds: 127 seconds to generate mutants for 147 files, and most of the rest to run the suite once and map which tests call which function. Later runs reuse both.

The first attempt on that fresh checkout failed before a single mutant ran, because a model file a few tests need wasn't on the machine yet. The gate called that a failure:

```text
mutation-changed: FAIL: 0/25 killed, 25 unkilled
  mutmut run exited 1 (not mutmut's 'nothing matches'; meta files may be stale)
  clinical_analytics.storage.datastore.x_open_store_connection: 25 mutants: 25 not checked
```

That's deliberate. Only killed, timeout, suspicious and caught-by-type-check count as passing. Survived, no tests, not checked, skipped and an interrupted run all fail, so a broken environment can't pass for a clean result.

![Ratio bars titled "Killed and survived, one function at a time". PR #174, open_store_connection, make mutation-changed: 25 mutants, 25 killed, 37 seconds. date_expr on main, make mutation-module: 67 mutants, 67 killed, 53 seconds. date_expr with one test case dropped, on a scratch branch: 54 killed in teal and 13 survived in amber. Footer: real runs on December 22, 2026 (UTC), md_data_explorer at 4626dc7, mutmut 3.8.1, 4 workers; PR #174 against 4626dc7^ took 37 seconds with mutants already generated and 7 minutes 16 seconds on a fresh checkout (127 seconds to generate mutants, then one pass over the suite to map tests); the scratch-branch run took 4 minutes 58 seconds, most of it one pass over the suite to map tests.](https://jtouley.github.io/my-blog/assets/images/mutation-ratio.png)

## Done means the changed code's mutants are dead

`make done-check` is md_data_explorer's definition of done before review. It runs `check-fast`, `test-fast`, `mutation-changed` and `pr-size` in that order, keeps going after a failure so the summary is complete, and prints a block for the pull request. Here is the block from the December 22 run on #174, which took 8 minutes 14 seconds on a fresh checkout:

```text
### make done-check

Commit `4626dc7` against `4626dc7^`. Overall: **PASS**

| Step | Result | Detail |
|---|---|---|
| `make check-fast` | PASS | ✅ All fast checks passed! |
| `make test-fast` | PASS | 6817 passed, 26 skipped, 1 xfailed, 1326 warnings in 73.79s (0:01:13) |
| `make mutation-changed` | PASS | mutation-changed: PASS: 25/25 killed, 0 unkilled |
| `make pr-size` | PASS | pr-size: 1001 added non-test lines (warn above 1500, fail above 3000) |
```

Most of the 1,001 added lines are the sprawl checker and its baseline files, and the 26 skips were already in the suite. The agent that builds a change runs `make done-check` and pastes that block into the pull request.

The gate fails on any survivor, and the project's written rule names the logic where one has to be killed by a test or shown to be equivalent: comparisons, thresholds, missing-value codes, total rows, units, and holds, where the app waits for the user to answer a question about the file before it gives a number. Those are the places a medical-data tool can't afford to be wrong. A flipped threshold lets a small patient count out in an exported file that should have masked it, a total row read as one more group counts everyone twice, and a unit read off the wrong word changes what a number means. The same mutation pass that caught the century rule also turned up a units bug: a column named `dose_per_kg` was read as a column in kilograms, and the fix now refuses a unit that follows "per" with no other unit before it.

Some mutants can't be killed because they don't change behavior. Those get `# pragma: no mutate` on the line and the reason beside it, so a reviewer can argue with the reason. This is the one in `date_expr`, two lines above mutant 54:

```python
# > 2000 or >= 2001 for >= 2000 is equivalent here: years 2000 and 2001 end below the pivot.
in_2000s = year >= 2000  # pragma: no mutate
```

This is a local gate. CI in md_data_explorer doesn't run mutation tests; the pre-push hook runs `check-fast` and `test-fast`, and `mutation-changed` runs when the builder runs `done-check`. What makes it stick is that the summary goes in the pull request, where a missing or failing row is the first thing a reviewer sees.

## After the merge, survivors become issues

[health-data-registry](https://github.com/jtouley/health-data-registry), my open-source MCP server for public health data, puts mutation testing on the other side of the merge. Its mutation workflow is an optional run started by hand on main, and nothing waits for it: no pull request, release or deploy. Each run mutates every function changed on main since the last green run, in shards that share one run of the suite to map which tests call which function, and applies a 70% floor to the total. It fails closed: a shard that left mutants unchecked or wrote no report turns the run red, and a red run never moves the base, so the next run covers the same range again. Survivors open or update one issue per pull request or commit they came from.

The two setups answer different questions. md_data_explorer's gate asks whether this branch's tests would notice this branch's bugs, while the change is still small enough to fix in the same pull request. The registry's sweep asks what slipped through across everything merged since the last clean run, and turns the answer into a list of issues tied to where each survivor came from.

## The review gate holds an agent to it too

[harness-benchmark](https://github.com/jtouley/harness-benchmark) compares seven ways to run Claude Code on a coding task, one of them Cadence, the workflow harness I wrote. In one run on October 21, Cadence on Sonnet built a recurring-expenses feature for a small budget CLI. Its test review scores the tests from 1 to 10 on six dimensions, mutation resilience among them, against a floor of 7, and fails on a score below it. The reviewing agent wrote 13 mutants by hand, among them "day 28 never accepted" and "// 100 in list and totals," and 8 survived. Mutation resilience scored 4.

The orchestrator had two review-and-fix rounds to bring that up. When they ran out, it stopped and wrote down why.

![Output card titled "The test review fails, and the orchestrator stops". Step 1, the R2 test review, an amber "finding" badge: "mutation_resilience 4, floor 7: 8 of 13 hand-made mutants survive", among them "day 28 never accepted" and "// 100 in list and totals". Step 2, two fix rounds later, a red "hard stop" badge: "review_fix_rounds (2) used; R2 test-benchmark still FAIL with open must-fix F06 (mutation resilience 4/7) and F01 (plan-stage DRY, likely addressed by conftest). Deferral needs a real ticket; none provided." Footer: run 20261021-k5-run1-cadence-core-sonnet, October 21, 2026, rows E-30 and E-35 of docs/evidence/2026-10-25-cadence-learnings/20261021-k5-run1-cadence-core-sonnet.md, harness-benchmark at d36df79; one run, and 4 is a score on a 1 to 10 scale.](https://jtouley.github.io/my-blog/assets/images/mutation-hard-stop.png)

The "4/7" is a score of 4 against a floor of 7, not four of seven mutants, and it comes from one run, so it shows the gate holding once and says nothing about how often it would. With its tests below the floor, the agent couldn't declare the work done, and it couldn't defer the finding without a real ticket.

## Where it falls short

The first run on a fresh checkout costs minutes, and a pull request that touches many functions costs more than one that touches one.

Equivalent mutants take judgment, and `# pragma: no mutate` is an escape hatch an agent could reach for too easily, which is why the reason has to be written on the line. A lot of what mutmut generates is noise on its own: two of the thirteen survivors in the demo only changed the string `"pivot"` in a comparison to `"XXpivotXX"` or `"PIVOT"`. They died with the same test as the rest, because all thirteen only mattered to the one rule no test depended on, and a cluster like that usually points at one missing test rather than thirteen.

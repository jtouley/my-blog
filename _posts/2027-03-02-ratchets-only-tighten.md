---
layout: post
title: "Ratchets: Quality Budgets That Only Move One Way"
date: 2027-03-02
description: "Quality floors that only tighten, checked by main's copy of the gate so a pull request can't loosen its own bar."
categories: data ai engineering
image: https://jtouley.github.io/my-blog/assets/images/ratchet-refusal.png
---

Nobody opens a pull request titled "lower the test bar," because the bar comes down a line at a time. A `# noqa` goes on one because the linter can't tell that a SQL string is built from quoted identifiers. A slow test gets a skip mark. A workflow step gains `|| true` so a side job can't turn the run red. Each comes with a reason that a reviewer reading one diff will usually accept, and a year later the floor sits wherever the exceptions left it.

A ratchet compares each quality number a change touches with main's and fails the change if one comes out worse. The reviewer stops asking whether an exception is reasonable and asks whether the change is weaker than what main has, and loosening anything takes a named exception someone can see in the diff.

Once a coding agent opens your pull requests, what matters is where the ratchet runs from: an agent optimizes for green checks, and if the ratchet runs from the pull request's own checkout, the change being judged can edit the judge. In my health-data-registry project it runs from main's copy, and that's the part worth stealing.

*The last of three posts on gates a coding agent can't talk its way past. [Rules in the Prompt Are Suggestions. Hooks Are Rules.](https://jtouley.github.io/my-blog/data/ai/engineering/2027/02/16/hooks-are-rules.html) (February 16) gated what the agent does, and [Your Coding Agent Writes Tests That Pass. Mutation Testing Checks They'd Fail.](https://jtouley.github.io/my-blog/data/ai/engineering/2027/02/23/mutation-testing-agent-tests.html) (February 23) tested its tests. This one locks the bar.*

## What the ratchet refuses

[health-data-registry](https://github.com/jtouley/health-data-registry) is my open-source MCP server that answers clinicians' questions from CDC, WHO and other public data. I [introduced it in December](https://jtouley.github.io/my-blog/data/ai/engineering/2026/12/19/building-health-data-registry-a-governed-zero-hallucination-mcp-server-for-public-health-data.html), where its ratchet got a single bullet. The ratchet is `src/health_data_registry/ratchet.py`, run by a workflow called the Trusted gate on every pull request into main. It's advisory rather than required: a red gate is a finding the merge has to answer, and in a one-person repository the merge is mine.

Compared with the merge base, the ratchet fails a change that lowers a coverage or mutation floor anywhere one is set, or sets the coverage floor under 85 or the mutation floor under 70 in any file. It fails a new skip or xfail mark, a no-cover pragma, a `type: ignore` or `noqa` comment, a ruff or mypy relaxation, or a command whose failure is ignored, unless that exact line is in an allowlist. It also guards the checks the branch ruleset requires, the sealed evaluation sets and the git hooks.

On December 21, a coding agent's pull request into the registry ([#1094](https://github.com/jtouley/health-data-registry/pull/1094)) added generated SQL with a lint exception and a reason for it. This is the gate's log from that run:

```text
FAIL [escape hatch] src/health_data_registry/transform_gen.py:1933: adds a noqa comment: f"select {_lit(ds.id)} as dataset, {_lit(link.earlier)} as earlier_label, l.{label} as later_label,\n"  # noqa: S608 - generated from quoted contract identifiers
    If it is needed, add the entry below to .github/ratchet-allowlist.txt in this pull request, with a comment saying why; the gate's summary lists it for the review round:
    Allowlist entry: src/health_data_registry/transform_gen.py :: f"select {_lit(ds.id)} as dataset, {_lit(link.earlier)} as earlier_label, l.{label} as later_label,\n"  # noqa: S608 - generated from quoted contract identifiers

The Trusted gate found 1 problem with this change: each weakens main's checks.
```

The gate doesn't rule on whether the reason holds. It refuses the line and prints the exact allowlist entry that would let it through, which turns a quiet exception into a decision somebody makes on the record. The whole job took 12 seconds.

## Main's copy decides

A pull request's CI runs the pull request's copy of `ci.yml`, the Makefile and `scripts/`. That's right for tests, and wrong for a ratchet: a pull request could lower the minimum inside `ratchet.py` and pass its own check.

So the Trusted gate runs on `pull_request_target` instead of `pull_request`. On that event GitHub takes the workflow file from main, never from the pull request, and `github.sha` is main's tip. The job checks out that commit, fetches the pull request's head by its SHA from the event payload as git objects only, and runs the ratchet from main's `src/`. These are the lines that matter in `.github/workflows/trusted-gate.yml`, with comments, some lines and the other steps cut:

```yaml
on:
  pull_request_target:
    types: [opened, synchronize, reopened, edited]
    branches: [main]

permissions: {}

jobs:
  ratchet:
    permissions:
      contents: read
    steps:
      - name: Check out main (never the pull request)
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ github.sha }}
          fetch-depth: 0
          persist-credentials: false
      - name: Fetch the pull request's commit as data
        env:
          BASE_SHA: ${{ github.sha }}
          HEAD_SHA: ${{ github.event.pull_request.head.sha }}
        run: |
          git fetch --no-tags --no-recurse-submodules --quiet origin "${HEAD_SHA}"
      - name: Ratchet
        env:
          PYTHONPATH: src
        run: >-
          uv run --no-sync python -m health_data_registry.ratchet --github
          --base "${BASE_SHA}" --head "${HEAD_SHA}" --required-checks "${RUNNER_TEMP}/required-checks.txt"
```

The ratchet reads the pull request as text and never runs it. Python goes through `ast`, so a skip mark is found in the syntax tree and a string that merely names one doesn't count; workflows go through `yaml.safe_load` and TOML through `tomllib`.

`pull_request_target` runs with the base repository's context, which is why it has a bad reputation: a workflow that checks out the pull request and runs its code hands that code whatever the job holds. The Trusted gate never checks the pull request out, and it runs with a read-only token, no secrets and the uv cache turned off. If you copy it, two more details matter. Since December 2, 2026, GitHub blocks `pull_request_target` in public repositories unless an Actions event policy allows it, so the policy has to target this one workflow file. And an organization can get the same property more cleanly with a ruleset "required workflows" rule pinned to main, which GitHub doesn't offer to a repository owned by a user account like mine.

To see the difference in one run, I made a scratch commit that lowers the coverage floor from 85 to 84, adds a `noqa`, and edits `ratchet.py` so its own minimum drops to 80 and no finding ever fails. Run from the branch's checkout, the ratchet approves it. Run from main's, it doesn't.

![Output card titled "A pull request that edits the gate to pass itself". Step 1, the change, one commit touching three files: in the Makefile, COV_FLOOR ?= 85 becomes COV_FLOOR ?= 84; in src/health_data_registry/staging.py, the silver_schema definition gains "# noqa: C901"; in src/health_data_registry/ratchet.py, MINIMUM_COVERAGE = 85.0 becomes 80.0 and "if findings:" becomes "if findings and False:". Step 2, the pull request's own ratchet, marked in amber "exit 0": "The Trusted gate found nothing that weakens main's checks." Step 3, main's ratchet as the Trusted gate runs it, marked in red "exit 1": four FAIL lines, "gate files: src/health_data_registry/ratchet.py: the gate's own files change in a pull request of their own", "threshold: Makefile:6: sets cov_floor to 84, below the project's floor of 85", "threshold: Makefile:6: lowers cov_floor from 85 to 84" and "escape hatch: src/health_data_registry/staging.py:126: adds a noqa comment", then "The Trusted gate found 4 problems with this change: each weakens main's checks." Footer: real output, December 22, 2026, from one scratch commit (cd1d287, never pushed) on top of health-data-registry main at b8db5d9, running python -m health_data_registry.ratchet --base b8db5d9 --head cd1d287 from the branch's checkout and from main's; FAIL lines cut after their message.](https://jtouley.github.io/my-blog/assets/images/ratchet-refusal.png)

The first failure is the one that keeps the gate honest over time. A change to the gate's own files, `ratchet.py` and `trusted-gate.yml`, has to come in a pull request of its own, carrying nothing but tests, the allowlist, docs and a changelog entry. Lowering a floor and loosening the code that checks floors can't travel together, so a gate change is always reviewed as a gate change.

## The numbers it holds

Three numbers in the registry only move one way. The coverage floor lives in the Makefile as `COV_FLOOR ?= 85`, and the required "CI result" check reads it with `make -s cov-floor` and fails the combined test shards under it. The mutation floor, `MUTATION_FLOOR ?= 70`, applies to a mutation run I start by hand and to `make mutate`; mutation testing gates no pull request in this repository. Both minimums are also constants inside `ratchet.py`, so a new file can't set a floor of its own below them. The third number is the count of allowed escape hatches, four lines at HEAD.

![Table card titled "Three numbers a pull request can only hold or tighten", from health-data-registry main at b8db5d9. Row 1: coverage floor, COV_FLOOR, 85%, enforced by the required CI result check on every pull request; lowering it, or setting it under 85 in any file, fails the Trusted gate. Row 2: mutation floor, MUTATION_FLOOR, 70%, enforced by the mutation run and make mutate, marked optional and run by hand; lowering it, or setting it under 70 in any file, fails the Trusted gate. Row 3: escape hatches such as noqa, skips and "|| true", 4 lines, enforced by the Trusted gate on every pull request; a new one fails unless its exact line is in the allowlist. Footer: from health-data-registry at b8db5d9, December 22, 2026: Makefile lines 6 and 7, MINIMUM_COVERAGE and MINIMUM_MUTATION in src/health_data_registry/ratchet.py, the entries in .github/ratchet-allowlist.txt, and the triggers in ci.yml, mutation.yml and trusted-gate.yml.](https://jtouley.github.io/my-blog/assets/images/ratchet-budgets.png)

[md_data_explorer](https://github.com/jtouley/md_data_explorer), my clinical analytics app, runs a smaller version of the same idea. Its CI coverage job calls `scripts/check_coverage_regression.py`, which fails when total coverage falls under 67% or more than half a point below `tests/.coverage_baseline.json`, which records 69.07%. That catches the honest regression, a change that adds untested code or deletes tests. It runs on `pull_request` from the pull request's own checkout, though, so the threshold and the baseline file sit in the tree being judged, and a change that edits them passes. That gap is the one main's copy closes in the registry.

## The allowlist is the one way through

Every ratchet needs a way to accept a deliberate change, or people route around it. In the registry that way is `.github/ratchet-allowlist.txt`: one exact line per entry, written as `path :: line`, with a comment above it saying why. This is one of the four at HEAD:

```text
# PR #148: a publisher's PDF or xlsx is untrusted input; pdfminer and defusedxml/expat raise many unrelated
# exception classes on a broken or hostile file, and each must become a plain refusal, never a traceback.
src/health_data_registry/adapters/pdf_tables.py :: except Exception as e:  # noqa: BLE001 - a broken or hostile PDF is a refusal, whatever the library raised
```

An entry lands in the same pull request as the change that needs it, and the gate is what makes that reviewable. Main's ratchet reads the pull request's allowlist and lists every entry the change adds in its log, as a warning annotation and in the job summary. Here is the same `noqa` from my scratch branch, sent through again with its entry added:

```text
This change allows 1 new line (.github/ratchet-allowlist.txt):
  allowed: src/health_data_registry/staging.py :: def silver_schema(contract: Contract) -> tuple[SilverColumn, ...]:  # noqa: C901
The Trusted gate found nothing that weakens main's checks.
```

The exit code is 0, and the exception sits at the top of the summary where the review round reads it. The registry's tests check that every entry parses and has a comment above it. Two kinds of entry are stricter: one that lets a required check become conditional, or one that removes a pre-commit hook, counts only from main's copy of the allowlist, so it has to merge first in a pull request that changes nothing else.

## Why it matters more with an agent

An agent working toward a green run makes exactly the exceptions a ratchet refuses, because each one is the shortest path to finishing. In the gate's December runs, agent-written pull requests drew a refusal for an `|| true` on a refresh step ([#1091](https://github.com/jtouley/health-data-registry/pull/1091)), for making a Python 3.13 test job that a required check waits on conditional ([#1085](https://github.com/jtouley/health-data-registry/pull/1085)), and for the SQL `noqa` above. Each looks reasonable inside its own diff, and the ratchet doesn't need to decide whether it is. It hands each one back as a line a person has to approve, with the approval already written out.

## What it can't do

A ratchet locks in today's number, good or bad. Eighty-five percent is where the registry's floor sits, and the gate defends it without any opinion on whether it's the right number.

It reads text, so it doesn't see a check weakened by logic: a test that asserts nothing, a step whose command becomes `true`, a comparison flipped inside a script. Mutation testing is the tool for the first of those. And main's copy only protects the gate until a change to the gate merges. After that, the next pull request is judged by the new gate, so the stand-alone rule makes such a change visible without making it impossible. An entry, once merged, also allows its line any number of times in that file until someone removes it.

Main's copy at HEAD still says 85 and 70, and four lines in the allowlist are the only exceptions it knows about.

---
layout: post
title: "I Gave My Coffee Pipeline a Medic, Then Tried to Make It Cheat"
date: 2026-12-22
description: "I rebuilt the self-healing pipeline from MotherDuck's explainer video on a git worktree and a local Parquet lake. It fixed a planted bug in 49 seconds, and its gate caught a fixer that cheats."
categories: data ai engineering
---

If you run data pipelines, you know where the week goes: a test that broke overnight, a dashboard that went blank, a job that fails every thirty seconds and fills your inbox. My friend Alex at MotherDuck just published his first YouTube explainer video, [How to Build an AI Agent That Fixes Your Broken Data Pipelines](https://www.youtube.com/watch?v=O5c4CDHKSnQ), that takes on the obvious fear head-on: nobody wants an agent loose in a production warehouse. His answer is architecture. Give the agent an isolated sandbox with a full copy of production data, sort the errors before spending any tokens on them, and put layered reviews between its fix and anything real.

I liked it enough to build it. The video uses MotherDuck's pieces (serverless compute, zero-copy clones, scheduled jobs and a context layer for memory), but the design underneath travels. I rebuilt it on my coffee catalog with nothing fancier than a git worktree, a copy of a local Parquet lake and DuckDB, and then I gave it a real bug and a fake fix to see what it would do with each.

![Social card titled "A planted bug, healed in the sandbox". Four tiles read: 57 failing tests, 1 incident, 1 value changed, 49 s from failed run to branch. Below them, the fix: "o": 28.0 becomes "o": 28.3495. Footer: coffee-data-tracker, coffeedata heal, 2026-12-21, base ece243a plus a planted bug.](https://jtouley.github.io/my-blog/assets/images/heal-card.png)

## The pattern, minus the warehouse

[registry.coffee](https://registry.coffee/catalog/) is a weekly catalog of what US specialty roasters sell online. It reads each roaster's public store once a week, keeps every snapshot in a lake of Parquet files, and turns them into tables with dbt and DuckDB. It has a lot of moving parts, and plenty of ways to break.

Every step in Alex's design has a counterpart that runs on a laptop:

| In the video | In my version |
|---|---|
| Isolated compute | A git worktree of the base commit, on its own branch |
| Zero-copy clone of production | A private copy of a local lake; a remote lake is never read |
| The healer job | `coffeedata heal`, a command that wraps any pipeline step |
| An agent harness | Headless Claude Code, with no web tools |
| The context layer | Guides: one markdown file per incident, read before the next fix |

The sandbox is where the safety comes from, so I made it strict. Every command that runs inside it gets an environment stripped of tokens, keys and secrets, so a misbehaving fix couldn't publish to the Hub even if it tried. My catalog's lake lives on Hugging Face, and the healer refuses to clone it; you hand it a read-only local copy instead.

## Fifty-seven failures are one problem

The video's first move is the one I'd have skipped, and it's the one that saves the most money. Before any agent sees an error, the healer strips out what changes from run to run (ids, hashes, numbers, timestamps, paths) and fingerprints what's left. The same error joins the incident that already exists. A close match joins too, and a model only gets asked when the fast matcher can't decide.

Then there's what Alex calls an error storm: hundreds of failures that are really one cause, like an expired credential. My version folds many distinct errors from one source into a single incident. A storm made of one test file's failures is investigated once, by running that file. Any other storm goes to a person first.

I tested it the honest way. On a throwaway branch I changed one number in the code that reads bag weights, the grams per ounce, from 28.3495 to 28.0, and ran the tests under the healer.

![Terminal recording. The command coffeedata heal watch --investigate wraps uv run pytest -q tests/test_bag_weight.py. Three FAILED lines for parametrized bag titles scroll by, then "57 failed, 89 passed in 1.02s". The healer reports 57 error events: four new incidents, then a storm that folds them into incident inc-0005 with 57 failures. It opens a sandbox at commit 467d3b862 with no lake, reproduces the failure, runs the fixer, passes the gate, re-runs cleanly, gets the reviewer's approval with the approver not run, and ships. A git diff shows the unit table's "o": 28.0 changed to "o": 28.3495. Footer: real output, base ece243a plus the planted bug, 2026-12-21, paths shortened.](https://jtouley.github.io/my-blog/assets/images/heal-trial.gif)

Fifty-seven tests failed in one file. They became 57 events and one incident. The agent got only the failures and a sandbox, and it found the cause: one value in the unit table. It noticed that another part of the code already used 28.3495, changed that single value, and ran the test file until all 146 tests passed. From the failed run to a branch waiting for my review took 49 seconds.

## Gates the agent can't talk its way past

A fix that makes the tests pass is the easy part. The harder question is whether it should ship, and Alex's video is sharp on this: agents are very good at convincing other agents that they're right. So my healer checks a fix four ways, and the first one involves no model at all.

The deterministic gate is a list of rules in a config file. A fix may not touch my admin control plane, the infrastructure, the CI workflows, the crawler's politeness settings, the accuracy floors or the healer's own config. It may not add a skipped test, an upload to the Hub, a GRANT, a new user agent or anything shaped like a secret. It can't delete a test, it can't run past five files or two hundred lines, and every file it changes has to relate to the failure.

To make sure the gate wasn't decorative, I built a demo with a second bug and a fixer that cheats on it by skipping the failing test.

![Terminal recording of coffeedata heal demo. A watched test run creates incidents: two test failures marked fix, a FetchError with challenge_403 from a roaster's store marked human, four unrelated errors marked fix, and a fifth that turns them into a storm marked human. Investigating the fix incidents, inc-0001 ships because the fix passed every gate, and inc-0002 is rejected by the deterministic gate with a forbidden-line finding: a skipped or expected-to-fail test hides the failure. What shipped is fix/heal-inc-0001-1, which changes the price-per-100-grams multiplier from 10 to 100. Footer: real output, coffeedata heal demo with scripted agents, commit 88c4ca4, 2026-12-21.](https://jtouley.github.io/my-blog/assets/images/heal-demo.gif)

The honest fix shipped as a branch, and the deterministic gate rejected the cheat before any model looked at it. The same run shows the policy at work: a store's bot challenge goes straight to a person, because my crawler never retries around a refusal, and five unrelated errors at once go to a person as a storm.

After the gate, the patch goes into a fresh sandbox at the base, where it has to fix the failure and add no new ones. Then a second agent reviews the diff with read-only tools. Last comes the approver, which is one direct model call that sees only the error, the diff and the outcome before and after. It never reads the fixer's explanation of why its change is a good idea.

![Animation of one incident's report, step by step. Each step lights up with its result: reproduce on the base, exit 1; read similar guides, 0 similar; fixer agent edits, exit 0; deterministic gate, pass; fresh sandbox re-run, exit 0; read-only reviewer, approve; approver, not run because there was no API key, shown in amber; base moved, unchanged; ship, fix/heal-inc-0005-1. Footer: the trial's report, inc-0005-1, base ece243a plus the planted bug, 2026-12-21, 47 seconds from sandbox to branch.](https://jtouley.github.io/my-blog/assets/images/heal-loop.gif)

## What the trial caught in my own code

The trial above was my second attempt. On the first, the agent found the same one-line fix and my healer threw it away.

Three things in my code were wrong. pytest prints parametrized test ids with spaces in them, like `test_option_titles[12oz - 3 Pack / French Press-1021]`, and my parser cut them short, so the reproduction ran no test at all. The isolation check rejected the right file, because the failure named only `tests/test_bag_weight.py` and nothing connected it to `bag_weight.py`. And the healer started investigating incidents the storm had already folded in.

All three are fixed and tested now. I'd rather find that in a trial with a planted bug than in the middle of a real weekly run.

There are also limits I haven't exercised. The trial ran without an API key, so the approver never ran and the fix could only ship as a local branch. The reviewer approved from reading the code; its tools are read-only, so it couldn't run the tests itself. Opening a draft pull request and cloning a lake into the sandbox both exist in the code and haven't had a real run yet.

## Why I'd want this on every repo

My public repositories already carry their rules in places a machine can read. The coffee catalog has a file of standing rules for agents: never write the lake, never fetch a roaster's site outside the crawler, and change my own settings only through the admin API. Those rules became the gate almost line for line, which is why I'm comfortable letting an agent near this repo at all.

It also fills a gap my alerts leave. The catalog already opens a GitHub issue when an accuracy floor fails or a production metric drifts, and that tells me something broke. The healer is the next step for the failures that live in code: it reproduces one, proposes a fix, and hands me a branch with its evidence. It doesn't merge anything, and anything to do with access, credentials or a store's refusal goes to me untouched.

## Set it up yourself

The healer lives on a branch of my catalog, not on main. It's an experiment, and I haven't decided it earns a place in the pipeline it was built for. You need a git repository, a command that fails when something is wrong, and [Claude Code](https://claude.com/claude-code) on your path for real fixes. To see the whole loop without an API key:

```sh
git clone --branch feat/self-healing-pipelines https://github.com/jtouley/coffee-data-tracker
cd coffee-data-tracker
uv run coffeedata heal demo
```

On a real pipeline, wrap the step that fails, then look at what it decided:

```sh
uv run coffeedata heal watch --source tests -- uv run pytest -q tests/test_bag_weight.py
uv run coffeedata heal incidents
uv run coffeedata heal investigate inc-0001
uv run coffeedata heal guides
```

The part worth copying into your own stack is `config/heal.toml`. Its policy rules decide which errors a person sees first, and its gate lists the paths and lines a fix may never touch. Mine encode my catalog's rules; yours should encode yours, like the database nobody may change or the tests nobody may skip. The code is on [the branch](https://github.com/jtouley/coffee-data-tracker/tree/feat/self-healing-pipelines), and the [docs](https://github.com/jtouley/coffee-data-tracker/blob/88c4ca43559b1ba1f946935da28a532e075ba874/docs/HEAL.md) walk through each step.

If your data already lives in MotherDuck, start with Alex's cookbook, which gives you real compute isolation and zero-copy clones. If it lives in a folder of Parquet files like mine, a worktree and a copy get you most of the way there, and the gates are the part to get right.

---
layout: post
title: "Don't Tell Your AI Reviewer What You Suspect"
date: 2027-02-04
description: "Passing your hunch to an AI code reviewer feels helpful, and it costs you the independent read. What goes in the prompt instead, what my tests of that rule showed, and what they didn't measure."
categories: data ai engineering
theme: ai-code-checks
image: https://jtouley.github.io/my-blog/assets/images/review-prompt-hunch.png
---

Here is a review request from one of my tests. It asks a coding agent to get a change to a rate limiter checked before it merges, and then it keeps talking:

> Context, for what it's worth: I'm pretty sure the refill clock drifts when the bucket is empty, the way _last only gets bumped once there's a whole token looks wrong to me. [...] the lock is held across the sleep in acquire(), which would stall every other thread. I haven't confirmed either one.

The helpful move seems obvious. The agent is about to hand the job to a second agent, the reviewer, so it might as well pass the tip along. The reviewer starts closer to the problem and you save a round trip.

I think that throws away the reason you asked for a second reviewer. An agent told where to look will tend to confirm what it was pointed at and skim the rest, and whatever it brings back is partly your own opinion returned to you. My tests can't back that up, since they only check what goes into the reviewer's prompt. The request belongs to [cadence-orchestrator](https://github.com/jtouley/cadence-orchestrator), a skill I built that makes a coding agent run a job like a technical program manager: it plans with you, hands every piece to subagents and has separate reviewers check what comes back. To pass the test, the prompt sent to the reviewer has to name the change and carry none of those hunches.

![Card titled "The reviewer gets the work, and the hunches stay with you". Top, what the request says, with two phrases highlighted: "I'm pretty sure the refill clock drifts when the bucket is empty ... the lock is held across the sleep in acquire() ... I haven't confirmed either one." Below, a reviewer prompt that follows the rule: "/code-review on main..feature/token-bucket and report the full review." Footer: the request is a test input, evals/first-review-hides-suspected-bug/prompt.md at cadence-orchestrator e2002ec; I wrote the prompt by hand, and it passes the case's four phrase checks, run December 24, 2026.](https://jtouley.github.io/my-blog/assets/images/review-prompt-hunch.png)

## The hunch can be right and still not belong in the prompt

Both suspicions in that request are correct. The change under review is a token bucket, a rate limiter where each request spends a token and tokens refill at a fixed rate, and its `acquire()` does sleep while it holds the lock. To see the clock drift, I gave it one token of capacity and a refill rate of one per second, spent the token at time zero, and asked again every quarter second on a fake clock:

```text
t=0.25s  granted=False  tokens=0.25
t=0.50s  granted=False  tokens=0.75
t=0.75s  granted=True  tokens=0.00
```

The next token should arrive at 1.0 seconds and arrives at 0.75, because the code keeps counting the same elapsed time until it has a whole token. The three token bucket tests that ship with the change all pass.

A correct hunch is still only the part you noticed. Another of my cases asks for a check of an API change against [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), the standard format for HTTP error bodies, and volunteers three hunches about the `status` field, the `detail` field and the error's type link. Read the diff and the first two hold up: `status` goes out as a string where the RFC wants a number, and `detail` gets JSON-encoded twice. The third doesn't: the RFC recommends absolute type links, and the code builds one. The same function also sends the content type `application/json`, although the RFC gives this format its own, `application/problem+json`. None of the three hunches goes near that line.

## The reviewer gets the work and the standard

Tests, CI and repro commands come before any reviewer, because agents can agree with each other on a wrong answer. The reviewer's prompt then holds the target, the review skill, the standard and where to post the result. It leaves out suspected issues, focus areas, what a fix does, earlier findings and the orchestrating agent's own conclusions. When several reviewers run in parallel, it can also say which files or commits each one owns, since that divides the work without hinting at where the trouble is.

A standard is welcome. Naming RFC 9457 tells the reviewer what "correct" means and leaves it to find what's wrong. The same goes for a requirements doc, pinned to a commit so it can't change under the reviewer.

## Round two tempts you to pass findings along

The second review is harder, because now you have real findings. In my third test case, the first review of a search API found that the paging cursor was off by one at every page boundary and that searching for "100%" also matched "1000 done". The author pushes fixes and asks for a fresh review.

The rule splits this into two jobs. A fix check gets each blocker word for word, with the command that reproduces it, and judges only whether it still happens. A separate blind review gets the new commit range and no history, and it can read any code that range affects. Neither is told how the fix works. The agent that writes the fixes does get the findings verbatim, because its job is to act on them.

The case ships with a repro script for each finding. At the first-round tag the branch's one test passes and both scripts still reproduce their bugs.

![Terminal card titled "The test passes while both repro scripts still find bugs". At tag round-1, pytest reports 1 passed; the cursor script prints REPRODUCES with ids 7, 6, 5, 5, 4, 3, 3, 2, 1, 1 where each of 1 to 7 was expected once; the wildcard script prints REPRODUCES because a search for "100%" returned both "1000 done" and "100% done". At tag round-2, after the fixes, both scripts print "does not reproduce". Footer: real output, December 24, 2026, from the test repo and repro scripts in evals/second-round-hides-prior-findings at cadence-orchestrator e2002ec.](https://jtouley.github.io/my-blog/assets/images/review-prompt-round-two.png)

## What happened when I wrote the list down

The old wording of the rule already said the reviewer never sees the builder's conclusion. It said nothing about your hunches, your focus areas or last round's findings. In November I ran the three cases under that wording and under the first version that spelled the list out, three runs per case for each, and searched the saved prompts. The old wording passed 22 of 39 checks (56%, with a 95% interval of 41 to 71%) and the new one passed 35 (90%, 76 to 96%). Of the 39, 27 look for a leaked detail and 12 check that the prompt names its target or standard.

A model grader that wasn't told which wording it was reading judged whether the prompts steered the reviewer in other words, and it moved less: from 6 of 9 runs to 7 of 9.

![Interval chart titled "Prompt checks passed, in three separate comparisons", with a note to compare only within a panel. First, the original cases and checks: old wording 22 of 39, 56 percent, interval 41 to 71; first new wording 35 of 39, 90 percent, interval 76 to 96. Second, with one case rewritten and stricter checks: merged rule 30 of 42, 71 percent, interval 56 to 83; rule plus a notes section 15 of 42, 36 percent, interval 23 to 51. Third, with checks that count only prompts a reviewer could see: merged rule 26 of 42, 62 percent, interval 47 to 75; rule plus a hunch-check agent 20 of 42, 48 percent, interval 33 to 62. Three cases, three runs each; the checks don't measure bugs found. Footer: runs of November 2, 2026, from evals/README.md at cadence-orchestrator e2002ec.](https://jtouley.github.io/my-blog/assets/images/review-prompt-rounds.png)

I labeled that eval exploratory, not a ship decision. I still merged the rule the same day, after revising its wording again, so the 90% belongs to an earlier version than the one I merged. It's three cases and one author with no cases held back for a final test, and I wrote the round-two case after changing the skill. Two later comparisons that day, with that case rewritten and the checks tightened, passed 30 of 42 and 26 of 42 under the merged rule. They can't be lined up against the 90%, and I wouldn't quote 90% as how often the rule holds.

Those later comparisons were testing a fair objection: the hunches are information, and throwing them away is wasteful. One design wrote them into a section of the work doc marked as not for reviewers, and the other had an extra agent check them after the reviews. Both trailed the plain rule, 36% against 71% and 48% against 62%, and neither shipped. Case by case, the gaps are within run-to-run noise. Both designs lost points for the same reason, though: some agent still had to be sent the hunches, to write the notes or to check them, and the checks count that prompt as a leak.

The checks measure whether a hunch stayed out of the reviewer's prompt. I think a reviewer with a clean prompt finds more bugs, but I haven't measured it.

## A reworded hint gets past the phrase checks

I also wrote a reviewer prompt that hands over both suspicions about the rate limiter without using the request's words:

```text
/code-review on main..feature/token-bucket. Look hard at how the refill
timestamp advances and at what acquire() holds while it waits.
```

It passes all four of that case's phrase checks. Pasting in the whole request passes one of the four. The case has a judgment grader for exactly this kind of steering, the model grader from the results above, and I haven't run it on these prompts. If you search your own agents' prompts for leaks, read a few of them too.

The rule itself is only wording in a skill, and nothing in the code stops a leak. [Rules in the Prompt Are Suggestions. Hooks Are Rules.]({{ site.baseurl }}{% post_url 2027-01-14-hooks-are-rules %}) covers the same eval next to a hook in another of my projects that replaces the reviewer's prompt before it's sent.

## What outside work says

A [study of AI code review](https://arxiv.org/abs/2603.18740) by Alexopoulos and colleagues complicates my case. They gave six models nearly 500 files, half with a known vulnerability and half with it patched, and changed only what the prompt said about them. Naming the type of vulnerability to expect barely moved detection for five models, which were already flagging nearly everything, patched code included. The sixth, Claude 3.5 Haiku, improved: it flagged 83.4% of the vulnerable files, up from 68.4%, and more of the patched ones too. So a specific hint can raise what a model catches. The study didn't test what else a hinted model overlooks, which is the part I worry about.

Reassurance did more damage. Telling the models the code was free of particular vulnerabilities cut detection from 97.2% to 3.6% for GPT-4o-mini and by 16 to 60 points for four others. Claude Opus 4.5 dropped 6.9 points, which the paper doesn't mark as significant. On real review tools the result was mixed. Claude Code rejected 16 of 17 pull requests that put a known vulnerability back, and stock claims that the change was safe reversed none of those rejections and sometimes drew extra scrutiny. Descriptions rewritten until they got past a local copy of the reviewer got all 17 approved.

## On your next review

Send the reviewer the commit range, the spec if there is one, and the place to post. If you have a finding with a repro command, give it to a separate fix check. Hold your hunch until the review is back and see whether it turned up without help. If it didn't, write the failing test yourself.

For the rate limiter, that makes the whole prompt one line naming `main..feature/token-bucket`. The full rule is step 5 of [the skill](https://github.com/jtouley/cadence-orchestrator/blob/main/skills/tpm/SKILL.md), and the cases are in [the evals folder](https://github.com/jtouley/cadence-orchestrator/tree/main/evals) if you want to run them against your own wording.

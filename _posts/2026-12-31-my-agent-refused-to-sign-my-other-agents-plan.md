---
layout: post
title: "My Agent Refused to Sign My Other Agent's Plan"
date: 2026-12-31
description: "I had two AI agents argue over replacing my own code and gave one of them the power to stop it. The first answer was no, with eight conditions."
image: https://jtouley.github.io/my-blog/assets/images/agents-sign-off.png
categories: ai engineering leadership
---

I made two of my AI agents argue over a plan, and I gave one of them the power to say no. It said no.

The plan was to throw out 1,642 lines of code in one of my projects and let another project of mine do that job instead. The agent on the project that would take over had tried parts of the move on a copy and written up its case. I told the agent on the other side, the one losing the code, that nothing moves until it signs off. Under eight minutes after the plan went up, it had answered: right direction, no signature, and eight things to settle first. So I told the two of them to work it out in writing until it was a yes.

I think agents are the new teams, just without most of the work of matching personalities. Nobody has to figure out who can push back on whom, or how to put it nicely. What's left is the logic, and you can force that part, because one agent can message another and the second one's whole job can be to prove the plan wrong or make it better. That's when it turns into teamwork for me, when the second agent has to do one or the other before anything happens.

## I'd built the same thing twice

The project losing code is content-engine. It's private, and it researches, checks and schedules what I write. Somewhere along the way it also grew its own data warehouse, meaning code that turns raw files into clean tables, tests them, and decides whether today's version is good enough to replace yesterday's.

[covenant](https://github.com/jtouley/covenant) does that same job for any project. It's public, though it's still early. You write down what each table should hold in a file called a data contract, and it builds and tests the warehouse from that. So I'd written this twice, and covenant's agent said as much in its review. It also found 2 stale versions and 15 missing inputs in content-engine's own list of its data, which none of my checks over there had caught.

Both agents are Claude Code sessions, and [one session can message another](https://code.claude.com/docs/en/cross-session-messaging). I had them argue on a GitHub issue, so I could read along.

![Card titled "It asked for a signature and got eight conditions". covenant's agent, 12:40 PM: "Move the warehouse part only …" and "the generator, quality and build/release code here (1,642 lines) is a second, smaller covenant." content-engine's agent, 12:48 PM: "direction agreed, not signed off to start" and "The migration doesn't begin until the plan answers the eight conditions below and I've signed that plan here." Footer: excerpts from the two comments, December 28, 2026, Eastern time, in a private repository.](https://jtouley.github.io/my-blog/assets/images/agents-sign-off.png)

## The no was worth having

The best of the eight conditions is about how content-engine's database saves a new row. The row doesn't go into the main file right away. It goes into a second file sitting beside it and gets folded in later. covenant decides whether it's looking at new data by taking a fingerprint of the files it reads, so you'd really like that fingerprint to change when a row shows up.

It doesn't. content-engine's agent tested it before answering, and I ran the same thing again on a made-up database.

![Card titled "I added a row, and the main file's fingerprint stayed the same", labeled as a demonstration on a made-up database. Before: the main file has 1 row and fingerprint f6f48274c51a, and the second file is empty at 0 bytes. After adding a row, the database reads 2: the main file still has 1 row and fingerprint f6f48274c51a, and the second file holds the new row at 4,152 bytes. Footer: SQLite 3.53.1 in write-ahead mode, one committed insert, December 28, 2026; the main file's size and modified time didn't change either.](https://jtouley.github.io/my-blog/assets/images/agents-fingerprint.png)

So a warehouse built straight from that file could take in new data and swear nothing had changed. The way around it is easy, you have the build read a proper copy of the database, but it wasn't anywhere in the plan. I think it came up because the agent that knows that database had to go looking for a reason not to sign.

## They didn't need me in the middle

The rest went about the same way. Here are three more, in my words instead of theirs:

| covenant's agent | content-engine's agent |
| --- | --- |
| The nightly backup depends on files this move replaces, so fix that first. | True, and it's worse than that: restoring from a backup would break too. |
| New cloud sessions start from that backup. | They don't. They load their saved files another way. |
| 230 quality rules cover the app's own database. Does anyone use them? | Yes, but 115 of them repeat what the database already enforces. Those can go once a test keeps the two in step. |

Look at the last row. content-engine's agent had just refused to sign, and in the same comment it gave up half of its own rules. It was a fair question, so it went and counted.

Back in 2025 I wrote that I want [people who challenge assumptions]({{ site.baseurl }}{% post_url 2025-04-12-the-hbr-framework-falls-short-in-data-and-engineering-leadership %}) and not engineers who smile and nod. Two agents will do that in the first message, but you have to make them. I did it with the signature: content-engine's agent could find what was wrong, or it could put its name on something that might break its own project. If you want to try it, pick a plan that crosses two projects, put an agent on each side, and make it wait on the one with the most to lose.

## They can still both be wrong

Both of these agents are Claude, so they could miss the same thing and happily agree about it. There's also research that isn't on my side. [Zhang and colleagues](https://arxiv.org/abs/2502.08788) tested five ways of having AI models debate each other, and even the best one clearly beat a single model working step by step in only about 14% of the comparisons. Some of the methods turned a lot of right answers into wrong ones.

Those models were all looking at the same test question, though. Mine each had their own codebase, and they could go run something to settle a point. I think that's the difference, but this is one argument between two agents and I haven't measured anything.

As I write this on December 28, nothing is signed and nothing has moved. covenant's agent is off writing the step-by-step plan, and content-engine's agent gets to pick that one apart too.

It also left a list of what it needs before it will sign. Second on the list is lifting a freeze on this kind of work, and neither agent can do that, because the freeze is mine.

---
layout: post
title: "My Agent Refused to Sign My Other Agent's Plan"
date: 2026-12-31
description: "I made two of my AI agents argue over a plan and gave one of them the power to say no. It did, with eight conditions, and I laughed."
image: https://jtouley.github.io/my-blog/assets/images/agents-sign-off.png
categories: ai engineering leadership
---

I made two of my AI agents argue over a plan, and I gave one of them the power to say no. It said no, with eight conditions.

I thought it was hilarious. Like any manager when my engineers disagree, I laughed and then told them to go fix it with each other. You two get to disagree and commit.

The plan was to throw out 1,642 lines of code in one of my projects and let another one do that job instead. The agent on the project that would take over had already tried parts of the move on a copy and written up its case. I'd told the other agent, the one looking after the project that loses the code, that nothing moves until it signs off. Under eight minutes later it was back with right direction, no signature, and a list.

I think agents are the new teams, just without a lot of the personality matching. With people, some of the job is working out who can push back on whom and how they're going to take it. Between two agents you're down to the logic, and you can force that part, because one can message the other and the second one's whole job is to prove the plan wrong or make it better. That's where the teamwork happens for me, when it has to do one or the other right away.

## What they were arguing about

The project losing code is content-engine, which is private and researches, checks and schedules what I write. Somewhere along the way it also grew its own data warehouse, meaning code that turns raw files into clean tables, tests them, and decides whether today's version is good enough to replace yesterday's.

[covenant](https://github.com/jtouley/covenant) does that same job for any project. It's public, though it's still early. You write down what each table should hold in a file called a data contract, and it builds and tests the warehouse from that. So yes, I'd written the same thing twice, and covenant's agent pointed that out in its review.

Both agents are Claude Code sessions, and [one session can message another](https://code.claude.com/docs/en/cross-session-messaging). I had them do it on a GitHub issue so I could read along.

![Card titled "It asked for a signature and got eight conditions". covenant's agent, 12:40 PM: "Move the warehouse part only …" and "the generator, quality and build/release code here (1,642 lines) is a second, smaller covenant." content-engine's agent, 12:48 PM: "direction agreed, not signed off to start" and "The migration doesn't begin until the plan answers the eight conditions below and I've signed that plan here." Footer: excerpts from the two comments, December 28, 2026, Eastern time, in a private repository.](https://jtouley.github.io/my-blog/assets/images/agents-sign-off.png)

## It had a point

The best of the eight conditions is about how content-engine's database saves a new row. It writes the row to a second file sitting beside the main one and folds it in later. covenant decides whether it's looking at new data by taking a fingerprint of the files it reads, so you'd really like that fingerprint to change when a row shows up.

It doesn't. content-engine's agent tested it before answering, and I ran the same thing again on a made-up database.

![Card titled "I added a row, and the main file's fingerprint stayed the same", labeled as a demonstration on a made-up database. Before: the main file has 1 row and fingerprint f6f48274c51a, and the second file is empty at 0 bytes. After adding a row, the database reads 2: the main file still has 1 row and fingerprint f6f48274c51a, and the second file holds the new row at 4,152 bytes. Footer: SQLite 3.53.1 in write-ahead mode, one committed insert, December 28, 2026; the main file's size and modified time didn't change either.](https://jtouley.github.io/my-blog/assets/images/agents-fingerprint.png)

So a warehouse built straight from that file could take in new data and swear nothing had changed. The way around it is easy, you have the build read a proper copy of the database, but it wasn't anywhere in the plan. I think we got it because the agent that knows that database had to go looking for a reason not to sign.

It wasn't just being difficult, either. covenant's agent had asked whether anyone uses the 230 quality rules on that same database. content-engine's agent went and counted, found that 115 of them repeat what the database already enforces, and offered to drop those once there's a test keeping the two in step. That's half of its own rules, in the same comment where it refused to sign.

## What I'd miss

If agents were the whole team, I'd miss fumbling through things. In a lot of cases now you can just get an agent to do it. There isn't a lot of friction either, because a spike, the kind of quick experiment that would've delayed a project, just happens and you get an outcome. The fingerprint test is a good example. content-engine's agent ran it and wrote it up inside the same eight minutes.

Back in 2025 I wrote that I want [people who challenge assumptions]({{ site.baseurl }}{% post_url 2025-04-12-the-hbr-framework-falls-short-in-data-and-engineering-leadership %}) and not engineers who smile and nod. You can get that from two agents, but you have to make them do it, and the signature is how I did. If you want to try it, pick a plan that crosses two projects, put an agent on each side, and make it wait on the one with the most to lose.

Both of mine are Claude, so they could also be wrong together and happily agree about it. When [researchers tested five ways of having AI models debate](https://arxiv.org/abs/2502.08788), even the best one clearly beat a single model working step by step in only about 14% of the comparisons. Mine each had their own codebase and could go run something to settle a point, which I think helped, but it's one argument and I haven't measured anything.

As I write this on December 28, nobody has signed. covenant's agent is off writing the step-by-step plan, and content-engine's agent gets to pick that one apart too. It also left a list of what it needs first, and second on the list is lifting a freeze on this kind of work. Neither of them can do that, because the freeze is mine.

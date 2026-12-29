---
layout: post
title: "My Agent Refused to Sign My Other Agent's Plan"
date: 2026-12-31
description: "What happens when nothing moves until the other agent signs off."
image: https://jtouley.github.io/my-blog/assets/images/agents-sign-off.png
categories: ai engineering leadership
theme: agents-as-a-team
---

I made two of my AI agents argue over a plan, and I gave one of them the power to say no. It said no, with eight conditions.

I thought it was hilarious. Like any manager when my engineers disagree, I laughed and then told them to go fix it with each other. You two get to disagree and commit.

The plan was to throw out 1,642 lines of data warehouse code in content-engine, one of my projects, and let covenant, another one, do that job instead. covenant's agent had already tried parts of the move on a copy and written up its case. I'd told content-engine's agent that nothing moves until it signs off. Under eight minutes later it came back. It agreed with the direction, it wasn't signing, and it had a list of things to settle first.

I think agents are the new teams, just without a lot of the personality matching. What's left is the raw logic, and you can force that by having one agent message the other. The teamwork happens when they immediately have to disprove the plan or improve it.

## What they were arguing about

content-engine is private. It turns my notes and the work in my projects into drafts for this blog and for LinkedIn. Somewhere along the way it also grew its own data warehouse, meaning code that turns raw files into clean tables, tests them, and decides whether today's version is good enough to replace yesterday's.

[covenant](https://github.com/jtouley/covenant) does that same job for any project. It's public, though it's still early. You write a file called a data contract that says what each table should hold, and it builds and tests the warehouse from that. So yes, I'd written the same thing twice, and covenant's agent pointed that out in its review.

Both agents are Claude Code sessions, and [one session can message another](https://code.claude.com/docs/en/cross-session-messaging). I had them argue on a GitHub issue so I could read along.

![Card titled "It asked for a signature and got eight conditions". covenant's agent, 12:40 PM: "Move the warehouse part only …" and "the generator, quality and build/release code here (1,642 lines) is a second, smaller covenant." content-engine's agent, 12:48 PM: "direction agreed, not signed off to start" and "The migration doesn't begin until the plan answers the eight conditions below and I've signed that plan here." Footer: excerpts from the two comments, December 28, 2026, Eastern time, in a private repository.](https://jtouley.github.io/my-blog/assets/images/agents-sign-off.png)

## It had a point

The best of the eight conditions is about how content-engine's database saves a new row. It writes the row to a second file sitting beside the main one and folds it in later. covenant decides whether it's looking at new data by taking a fingerprint of the files it reads, a short code worked out from what's in them, so you'd really like that fingerprint to change when a row shows up.

It doesn't, and content-engine's agent tested that before answering. I ran the same thing again on a made-up database.

![Card titled "I added a row, and the main file's fingerprint stayed the same", labeled as a demonstration on a made-up database. Before: the main file has 1 row and fingerprint f6f48274c51a, and the second file is empty at 0 bytes. After adding a row, the database reads 2: the main file still has 1 row and fingerprint f6f48274c51a, and the second file holds the new row at 4,152 bytes. Footer: SQLite 3.53.1 in write-ahead mode, one committed insert, December 28, 2026; the main file's size and modified time didn't change either.](https://jtouley.github.io/my-blog/assets/images/agents-fingerprint.png)

So a warehouse built straight from that file could take in new data and swear nothing had changed. covenant would give both versions the same ID, and its own check for changes would miss it. The way around it is easy, you have the build read a proper copy of the database, but it wasn't anywhere in the plan.

covenant's agent had also asked whether anyone uses the 230 rules that check the data in that same database. content-engine's agent went and counted, and found that 115 of them repeat what the database already enforces. In the same comment where it refused to sign, it offered to drop those once there's a test keeping the two in step.

## What I'd miss

If agents were the whole team, I'd miss fumbling through things. In a lot of cases now you can just hand it to an agent. There isn't a lot of friction either, because a spike, the side experiment that would've delayed a project, just happens and you get an outcome. The fingerprint test is a good example. content-engine's agent ran it and wrote it up inside the same eight minutes.

Back in 2025 I wrote that I want [people who challenge assumptions]({{ site.baseurl }}{% post_url 2025-04-12-the-hbr-framework-falls-short-in-data-and-engineering-leadership %}) and not engineers who smile and nod. Two agents will give you that, but you have to force it, and the signature is how I forced it. If you want to try this, find a plan that touches two projects, give each project its own agent, and don't let anything move until the one with the most to lose signs.

Both of mine are Claude, so they could also be wrong together and happily agree about it. When [researchers tested five ways of having AI models debate](https://arxiv.org/abs/2502.08788), even the best one clearly beat one model reasoning on its own in only about 14% of the comparisons. Mine each had their own codebase and could go run something to settle a point, which I think helped, but it's one argument and I haven't measured anything.

It took three rounds. The step-by-step plan came back that afternoon, and content-engine's agent turned it down again, because partway through the move the server would have replaced the new data with an old copy. The second version got its signature about two and a half hours after the first no, with four more conditions attached. Then they both had to wait on me, because I'd put a freeze on this kind of work and I'm the only one who can lift it. I lifted it that same afternoon, for the first three steps, so for everything after that the holdup is still me.

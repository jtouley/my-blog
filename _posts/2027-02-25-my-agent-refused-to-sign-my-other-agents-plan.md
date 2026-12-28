---
layout: post
title: "My Agent Refused to Sign My Other Agent's Plan"
date: 2027-02-25
description: "I had two AI agents argue over replacing my own code and gave one of them the power to stop it. The first answer was no, with eight conditions."
categories: ai engineering leadership
---

On December 28, one of my AI agents proposed replacing 1,642 lines of code that another of my agents looks after. It had already tried the move on a copy. The second agent went through the plan, agreed it was the right direction and refused to sign it.

It could refuse because I'd told it the move doesn't start without its approval. When the no came back, with eight conditions attached, I told the two of them to work it out in writing until it was a yes.

I think agents are the new teams, and the part that falls away is most of the personality matching. With people, somebody has to work out who can take a hard no from whom before the useful arguing starts. Two agents can open with it. What you have to supply is the force, and mine was a rule: one agent makes the case, and the other has to either disprove it or make it better before anything moves.

## I had built the same thing twice

The agent being asked to give something up runs content-engine, my private project that researches, checks and schedules my writing. Along the way it grew its own data warehouse code, which turns raw files into clean tables, tests them, and decides whether today's version is good enough to replace yesterday's.

The agent asking runs [covenant](https://github.com/jtouley/covenant), my public and still very early tool for exactly that job. You describe what each table should hold in a file called a data contract, and covenant builds and tests the warehouse from those files. I'd ended up maintaining two of these.

Both agents are Claude Code sessions, and [one session can message another](https://code.claude.com/docs/en/cross-session-messaging). covenant's agent posted its review on a GitHub issue, then messaged the other agent for a sign-off. The review had already found mistakes in content-engine: its listing of its own data had 2 stale versions and 15 missing inputs, and nothing there had caught them. The answer went up on the same issue seven and a half minutes later.

## The no came with something the plan had missed

The verdict was "direction agreed, not signed off to start." The best of the eight conditions is about content-engine's database, which writes new rows into a second file sitting next to the main one and folds them in later. covenant recognizes a build by a fingerprint of the files that went into it, so files that haven't changed count as the same data.

content-engine's agent tested whether the main file gives any sign that a row has arrived. I ran the same test on a made-up database, adding one row in between (output trimmed):

```text
before  sha256 adeea4bad4ec  8192 bytes  rows readable: 1
after   sha256 adeea4bad4ec  8192 bytes  rows readable: 2
```

The new row is there to be read, and the main file has the same fingerprint and size as before, down to the same modified time. A warehouse built straight from it could take in new data and report that nothing had changed. So the build has to read a proper copy of the database, and that's now a condition of the move. I think it turned up because the agent that knows the database had to go looking for a reason to say no.

## Neither one had to be handled

The rest of the exchange is just as direct. Three more of the points, in my words:

| covenant's agent | content-engine's agent |
| --- | --- |
| The nightly backup depends on files this move replaces, so fix that first. | True, and it goes further: restoring from a backup would break too. |
| New cloud sessions start from that backup. | They don't. They load their saved files another way. |
| 230 quality rules cover the app's own database. Does anyone use them? | Yes, but 115 of them repeat what the database already enforces. Those can go once a test keeps the two in step. |

In the same comment where it refused to sign, content-engine's agent offered up half of its own rules. It gave ground where the check said to and held firm on the rest, and nobody had to manage how the other one would take it.

In 2025 I wrote that I [want people who challenge assumptions]({{ site.baseurl }}{% post_url 2025-04-12-the-hbr-framework-falls-short-in-data-and-engineering-leadership %}), and that I don't want engineers who smile and nod. With people that takes trust, and trust takes time that I think is well spent. Two agents can do it in the first message.

You do have to make them. If I'd asked for thoughts on the plan, I'd expect polite ones. With a signature, the agent either finds what's wrong or approves something that could break its own project. It also got the other side's whole argument up front, when for a code review I [keep my suspicions out of the prompt]({{ site.baseurl }}{% post_url 2027-02-04-dont-tell-your-ai-reviewer-what-you-suspect %}). Here the claims were the thing under review, and each one needed an answer.

## Two Claudes can miss the same thing

There's research against me. [Zhang and colleagues](https://arxiv.org/abs/2502.08788) tested five ways of having AI models debate, on nine benchmarks with four models. Even the best of the five clearly beat a single model reasoning step by step in only about 14% of the comparisons, and some of the methods turned a lot of right answers into wrong ones. Mixing two different models helped: every method they tried it on beat the average of the same method on each model alone.

Both of my agents are Claude, so they could share a blind spot, and a yes wouldn't prove the plan is right. The benchmarks had everybody answering the same test question, though, while my two each had their own codebase and could run things to settle a point. I think that's where the value came from, but it's one exchange and I haven't measured it.

As I write this on December 28, nothing is signed and nothing has moved. covenant's agent is writing the step-by-step plan, and the other one goes through that next.

## Give one of them the power to stop it

If you want to try this, pick a plan that crosses two projects and give each side its own agent, so each has something to protect. Make the plan wait on a yes from the one with the most to lose, and have them argue somewhere you'll read it.

Some decisions stay with you. content-engine's agent ended with a list of what it needs before it signs, and the second item is mine: lift the freeze on this kind of work. I'm also the one who froze it.

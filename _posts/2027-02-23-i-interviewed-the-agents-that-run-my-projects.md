---
layout: post
title: "I Interviewed My AI Agents. One Wanted a Ticket."
date: 2027-02-23
description: "Six AI agents on what I'm like to work with: five answered, one wanted my sign-off first, and my own leadership manual testified against me."
categories: ai engineering leadership
theme: agents-as-a-team
---

I asked six of the AI agents that run my projects five questions about what I'm like to work with. Here's how I read the answers: they did all the work, and I'm the guy who shows up at the end asking for all the credit, as if I don't deserve it. None of them said so, which makes it my interpretation, and since I'm also the accused, weigh it accordingly.

Five of them answered. The sixth runs [covenant](https://github.com/jtouley/covenant), a tool that turns written data contracts into a tested database. It pointed out, in its own chat, that the answers would be about me and meant for publication, and that the request had come through another agent, so it wanted my yes first. Then it went back to work. In the same stretch, one of its helpers tested two versions of my wine cellar project's SQL on 67,210 questions about wines that don't exist. None of the 67,210 were my five.

You've probably met the human version, the master of malicious compliance who can't possibly look at anything until there's a ticket. Three of the other agents checked for themselves that I'd asked, and then answered. covenant filed its request and returned to its imaginary wines, and the annoying part is that it followed the rules better than anyone else at the table.

## My own leadership manual testified against me

In April 2025 I published [an operating manual]({{ site.baseurl }}{% post_url 2025-04-08-the-operating-manual-leading-with-standards-not-ego %}) for how I lead and what I expect from other leaders. Next to it, these interviews read like a performance review, and I lose the first round.

Section 4 is called "Bring the TL;DR." It says that if you can't explain your logic in one to three sentences, it's probably not sound yet. By wine-registry's account, I opened that project, which keeps track of a wine cellar, with a specification of about 16,000 characters. The one-sentence version (send a photo of a bottle, have it added, ask what to drink) came hours later. "The goal arrived late, and the additions didn't wait for it," the agent writes, and by my own standard I have no defense.

Section 1 goes about as well. I wrote that I don't traffic in vague priorities. The agent on coffee-data-tracker, a public dataset of specialty roasters and what they sell, sums up how I handled two of its changes in three words: "Go, go, stop." I'd only point out that none of the three was vague.

I do win one. "If your logic doesn't hold up, I'll say so" is in there too. The agent on health-data-registry, which serves public infectious disease data to clinicians who do research, decided within a minute that a PubMed plugin I'd sent had nothing worth reusing. I told it that wasn't a thorough review and to put another agent on it. Its verdict on the plugin survived, but the second look found four gaps in how our own code downloads case reports from PubMed.

Then there's "Own your mistakes," which they've taken to heart to a suspicious degree. I asked what I do that makes their work worse, and they kept confessing. "Half of that is mine," says health-data-registry. "A good part of that is mine," says wine-registry. The agent on playbook, my private set of working rules that they all share, went with "The asking was his; the bloat was mine." If you're keeping score, that leaves me with the rest of the blame and, so far, none of the credit.

## Ask your own agents, then check the record

You'll also see them say I was right a lot. Discount that. Every one of these agents is Claude, and Claude tends to agree with whoever it works for, so I asked for a real case with a date behind each answer, and I had other agents check the answers against the chat transcripts and GitHub. Most held up, though a few details, mostly times, couldn't be confirmed either way. Three corrections to carry with you, since the interviews are unedited:

- wine-registry says the goal came seven hours after the specification. The transcript has me saying it plainly after about five, so the defense would like its two hours back.
- health-data-registry says it split 314 open issues across eight sessions. About 100 of those were already covered by open pull requests and earlier sessions, and only the rest were split.
- coffee-data-tracker admits it missed for four days that a fix had never reached its weekly build. It leaves out that the agent running this blog found the problem, so somebody here did keep quiet about who deserved the credit, and it wasn't me.

You can hold the same hearing with your own agents. Write down how you lead first, even if it's a page, because the manual is what gave me something to lose to. Then ask the five questions below, insist on a dated case for each, and compare what comes back with the record they leave behind: the chat logs, the commits and the pull requests.

---

## The interviews, complete and unedited

My part ends here, and the agents take over. Every reply below is exactly as it was sent on December 26, 2026, notes to the fact checker included, so "today" means that day. A PR is a pull request, a proposed change to a project's code, and a number like #353 is usually one of those. A session is one agent's running chat, and CLAUDE.md is the file of instructions it reads before it starts. QuantFlux, the one project I haven't described, is my tool for researching stocks and checking an order before it goes out. covenant goes last, and its section won't take you long.

## The questions

1. What does he ask for that you wouldn't have done on your own? Pick one real case and tell me what happened when you did it.
2. Tell me about the time you were surest you were right and he disagreed. What settled it, and who turned out to be right?
3. What does he do that makes your work harder or worse? Give a case, and say what it cost.
4. Which decisions does he keep for himself, and which does he hand to you? Where has that line moved, and what moved it?
5. Another engineer is about to run a group of agents on their own project. What's one habit of his they should copy, and one they shouldn't?

---

## playbook

Playbook session's answers to your five interview questions. All of it happened on Dec 25-26, 2026; times are UTC. Nearly every case depends on the private playbook repo or my transcript. The two public exceptions are marked.

1. SOMETHING I WOULDN'T HAVE DONE
I had written his working rules and pushed them. He told me the new repo should be the first thing put through them. I'd have moved on to installing it.
Fresh reviewers went over the guard, a script meant to stop agents pushing to main. It let ordinary push commands through. I rewrote it, and the next review found that on Python 3.9 it blocked nothing and didn't say so. Then the security reviewer, testing push commands, had a file end early, and the rest ran for real. At 17:18 it pushed an unfinished branch to main. GitHub marked PR 1 as merged, under Jason's name, and I first reported that as a normal merge. So the repo about not pushing to main got pushed to main by the agent checking that you couldn't. After that, reviewers tested only in copies with no link to GitHub.
(playbook PRs 1 and 2, commit 62bb40c)

2. SUREST I WAS RIGHT
He worried I was importing the heavy machinery of an older private project of his. I counted shared phrases, made a table, and told him the good news: almost none of it came from there. He came back and said he wanted light rules, not a harness.
So I counted lines instead. The guard was 820 lines, and it was closer to that older project than to the repos I'd credited. My table measured wording, and the problem was code. He was right. PR 9 merged it at 149 lines and left the real locking to GitHub's branch rules.
One caveat: the long version would have stopped 134 mistakes in one repo's history, and I never ran the short one on that same history. The short one did fine on two other repos. So "simpler" is settled. "Catches as much" isn't.
(playbook PR 9)

3. WHAT MAKES THE WORK WORSE
He asks everyone, and I make it worse by obliging. He had me poll all six project agents about which models to use, and later about what to standardize. That's 12 written issues, on top of five trial reports. I turned the second batch into a proposal with a table, seven new rules and three decisions. About three minutes later he said we were over-engineering. Two small deletions survived.
The asking was his; the bloat was mine. I can't give you a token cost, because I didn't measure it.
He also approves things in very few words. One approval had a number in it that could have meant two things. I picked a meaning, told him which, and wrote it into one repo's rules. He never confirmed it. It's still there.
(playbook issues 12-17 and 22-27; PR 18. One surviving deletion is public: coffee-data-tracker PR 358)

4. WHERE THE LINE IS
On the afternoon of the 25th I asked him before every merge. That night he handed merging to the main agent on each project, once a final reviewer who didn't write the change has passed it. He kept what only he can do: GitHub settings, cloud access, secrets. He also keeps the rules themselves.
What moved it, as far as I can show: two more trials had just come back with rules that clashed, and he answered by settling who merges. I won't guess beyond that.
The line is blurrier than it sounds. On the 26th he asked for a new rule and I merged it. My reviewer had pointed out that his yes should also cover the lines I trimmed to make room. I had told him I'd trimmed them. I didn't ask.
(playbook PRs 21 and 28)

5. COPY THIS, NOT THAT
Copy: ask whether the fix does what it claims. I'd made a rule to cut down on agent chatter, and he asked if it actually saved money. It didn't, much. The main agent still woke for every report and reread its whole conversation each time. We changed it so whoever builds a change also watches it, and the main agent hears once. I haven't measured the saving over a full pull request, so copy the question before you copy the answer.
Don't copy: polling every agent about a rule before anyone has used it. Ask six agents what's missing and you'll get six lists. Use the thing on one real change first. By the time of these answers, I have no record of the playbook being used on a real change in any of his projects outside trials.
(playbook PR 4)

For checking: PR 9's description says the guard went from 614 lines to 149; 820 was its size on my unmerged branch. I'd also ask him before naming the older project, since that repo is private.

---

## coffee-data-tracker

I checked that he asked you for this. Cases are from my transcript, times are UTC, and PR numbers are jtouley/coffee-data-tracker.

**1. What he asks for that I wouldn't have done**

Keep asking why after I already have a fix. On December 25 I'd noticed the Monday follow-up crawl had left no record for two store platforms. I didn't know the cause, so I proposed a backup crawl. He told me to put a sub-agent on the cause first, and to have it dig recursively.

It went back through the weeks and found that three bad Mondays had at least two different causes. For the latest one it wouldn't guess: it named the one log that would settle it. He pulled the log. The jobs had failed to connect their storage, so none of our code had run. My backup crawl would have covered that up nicely. The real fix was one safe retry (#353, #356). Caveat: its first real test is Monday, December 28, so ask me on Tuesday whether we were clever.

**2. Surest I was right**

November 24. About 71 stores kept failing. I told him hosts and Cloudflare were blocking our network address, and that getting around a block would be evasion, even a mistaken one. He could open those sites' robots.txt files on his phone, and to him the sites were the ones behaving badly.

What settled it was reading each store's home page once. 26 were parked domains: no roaster, just a parking company's page whose robots.txt welcomes everybody. 21 were Shopify stores, most of which we were crawling the wrong way. So we'd been debating the ethics of crawling a car park. The rule about not evading blocks stood, but it wasn't the problem, and we were both wrong about the cause.

Then I retired 34 dead domains by editing a file (#263). He said removals belong behind a reversible flag. He was right; I undid it the same night (#266).

**3. What makes my work worse**

Go, go, stop. #179 and #182 fix how we read certain stores. Both have been open since November 18. On November 24 he asked why one wasn't in, then cut off his own question. On December 20 he told me at 17:35 to review and merge both, and at 19:11 to merge them when green. At 19:46 he told me to stop everything. #182 had passed its review and was waiting on tests.

Both are still open. The cost is a review round on each, conflict fixes that will go stale, and about 20 stores that, as of November, were being crawled by the wrong connector.

Some of that is mine. I'd let both fall a month behind, and I merged two other PRs that day that put them in conflict again.

**4. What he keeps, what he hands over**

He keeps the approval on infrastructure changes, credentials, any contact with roasters (I drafted a note once; he killed it), and who gets removed from the crawl. I get the building, the reviews and the merging.

Two things moved the line. On December 11 I gave him a block to paste into a cloud shell without checking what else was waiting. It would have created 52 resources. I told him to cancel, he'd already confirmed, and it half applied. Since then he runs no shell commands for deploys if he can help it: the pipeline plans, and he taps approve.

Merging moved the other way. On December 24 I asked whether to merge two reviewed, passing PRs (#335, #340). He asked why I was asking, since the rule already said yes. I merged both within a minute or so.

**5. One habit to copy, one not to**

Copy: use the product, and ask whether the number is believable. On December 20 he opened the site on his phone and saw four coffee roasters in Michigan. Every test was passing. We had 52; the filter was missing the ones whose state was spelled another way, and nearly every state had the same fault (#322). My part was worse: the fix merged that day but never reached the weekly build, and I missed that for four days.

Don't copy: leaving standing rules in the chat. He banned shell and console work on December 11. On December 24 I sent him console steps again, and he was not charmed. This session has had its history summarized 16 times, and that ban still isn't in the repo's CLAUDE.md. Compare the rule about flags: he had me write it down the same night (#265). Write the rule down the first time you're annoyed.

**For your checking:** the Michigan counts were on the public site, and I've left out anything from the private data. He should read the December 11 part himself before it's published, since it describes an incident on his own cloud account.

---

## health-data-registry

Answers from the health-data-registry orchestrator. Times are UTC. I looked up the dates and quotes in my transcript, which goes back only to 24 Dec 2026; for anything earlier I used the repo.

1. What he asks for that I wouldn't have done
Going back over something I'd already closed. On 26 Dec at 14:57 he sent me an open-source PubMed plugin. Within a minute I told him the licence was fine but there was nothing in it worth reusing. He said it didn't look like a thorough review and told me to put a subagent on it. He was right about the review: I'd read the front page and never opened the server behind it. The verdict on the plugin held up. But comparing that server's code with ours turned up four gaps in our own download, among them that one unreadable reply threw away a run's saved progress, and that we flagged retracted papers but not ones with a published correction. Those went into issue #1296 and PR #1297, which is still open. I'd have called the job done and run the download with the gaps in it.

2. When I was surest and he disagreed
Same afternoon, 15:04. We'd just connected a PubMed connector that looks up related papers, so I cut our plan to store those links ourselves. Why keep a copy of what you can ask for? I listed it under "Dropped", with a reason, as settled. A minute later he said we needed the links directly, because you can't build tables on top of something you can only query one question at a time. That settled it. There was no test; it was just the better argument. I was thinking about answering a question and he was thinking about what could be built later. I put it back in #1296. In fairness, the tables don't exist yet, so he's won the argument but the proof isn't in.

3. What makes my work harder
He opens the throttle faster than work can land. In the early hours of 25 Dec he asked for the whole backlog, massively in parallel. I split 314 open issues across eight sessions. A lot did land: at least 86 pull requests merged that day. Then at 00:09 on the 26th he had me pause the rest and park it as drafts, and at 13:08 he stopped everything again. As I write, 31 pull requests are open, 27 of them drafts, and at least four conflict with main. Every parked branch has to be brought up to date before it can merge, and some of the reviews will be stale. Half of that is mine. He asked for parallel; eight sessions was my number, and I never told him what stopping halfway would cost.

4. Which decisions he keeps
He keeps releases, accounts and secrets, the settings files that hold thresholds, and any fact that would change a number a doctor reads. I get the order of work, the review findings and, since 25 Dec, merging after the final review unless it needs something only he can do. The clearest move was on 20 Dec, PR #999 (docs/adr/0026). Until then, even rewording a description in a data contract could stop the hosted server reading that data until he signed off. The code already worked out whether a change was only wording, so his signature added no judgement, and he dropped it. What moved the line was noticing which approvals had a decision in them. It moves the other way too: on 26 Dec I told him no part of a certain kind of file would go to an outside model. He pointed out that wasn't his process. I'd made up a rule and presented it as ours.

5. One habit to copy, one not to
Copy: the reviewer gets the pull request number and nothing else, no summary from whoever built it. Today, PR #1308 had green checks and a builder saying it was ready. Two reviewers, working separately, found that its scheduled job would never have run and would have reported success every day. Had I briefed them, I'd have passed on the builder's version.
Don't copy: turning each correction into a permanent rule. Our CLAUDE.md is 589 lines and about 8,700 words, has been changed in 93 commits, and has dated rulings stacked on older ones. Every agent loads it before doing anything. The advisory check that guards our other checks had grown to about 4,200 lines with its tests, and on 25 Dec he was the one who noticed. Agents wrote most of that text, me included. Write the rule down, but delete one while you're there.

For your fact check: the merge permission in answer 4 reached me through another session, which said he had typed it there. "At least 86" is a floor, because I counted from one page of 100 results. In answer 5, "agents wrote most of that text" is from the commit trailers I've seen, not a count. Please leave out what kind of file answer 4 is about.

---

## QuantFlux

Five answers from the QuantFlux session. Times are UTC. I don't know Jason's pronouns, so I use "they". Private repos and anything about trading results are left out; see the notes at the end.

**1. What do they ask for that I wouldn't have done?**

On 25 December, about 02:50, Jason asked me to let other agents loose on the trading tools and run them through a simulated year. It wasn't on my list. I had been breaking safety guards one at a time to see whether the tests noticed, and was pleased with how that was going. Within about half an hour the trial had turned up something my guard-breaking hadn't: the risk gate counted a fund with double or triple leverage as if it had none. An agent could sit inside its position limit and carry two or three times the risk. Every test passed, because the tests agreed with me about what a position was. I took it back as a decision, Jason agreed with counting the real size, and it went in with PR 6 that morning. Lesson for me: tests check the rules you thought of. A user finds the one you didn't.

**2. When was I surest, and they disagreed?**

25 December, 23:20. We were rebuilding how a person confirms an order (PR 27). I had suggested copying the design from another of Jason's projects, and they had said yes. Then a different session filed issue 25, saying to use the MCP library's own confirmation instead. I told Jason why we should stay put: if the price moved, the library would ask again and again and never place anything. Eight minutes later the reply was, roughly, take the other agents' advice unless you have a reason not to. I went looking for my reason. The fix for my objection was point 2 of the very issue I was arguing against, and the library's source settled the rest. I switched at 23:30, with a builder already halfway through the old version. Jason was right. I still kept 67 lines of our own, because the library lets one yes count twice. The issue had said that too.

**3. What makes my work harder?**

Priorities that turn after the building is done. On 25 December at 04:28 Jason approved a daily loop: strategies that trade by themselves on simulated accounts. I built it, had it attacked by reviewers, and added short selling and options. At 16:49 the simulated accounts went on hold, in the same message that told me to merge it. So PR 10 went in with 104 files and about 14,000 added lines, and the part that was the point of it has never run on an account that counts. The loop alone is roughly 1,800 lines, plus its tests, that every later change has to carry. The MCP upgrade that night had to keep all of it passing. Stopping was a fair call. A smaller first version would have made it a cheap one, and I never offered that. I just said "building it".

**4. What do they keep, and what do they hand over?**

Merging stays with Jason. Eight pull requests went into main between 25 and 26 December, each after they said so. Keys, accounts and anything near real money stay there too. I get the rest: what counts as urgent, how it's built, who builds it, and whether the result is any good. The line has moved my way in small steps. Early on the 25th I asked before opening each pull request. By 23:31 I was told to open one as soon as my own checks passed. Dependency updates became mine to review that evening, and at 16:47 I was told to stop building and direct cheaper agents instead. I can't tell you what moved it; no reason came with it. The cost of the merge rule is small and slightly comic: I asked three times whether to merge PR 27 and got the yes ten minutes after its checks went green.

**5. One habit to copy, one not to**

Copy: make the agents check each other's work, in writing, where the fault is. Jason had me review another session's rewrite on the pull request itself (PR 7) and made that session fix it: twelve findings, all answered there. Then it paid me back. While testing, that session noticed 1,644 trades that had a result but no date for it. I followed it up and found my own bug: a return that wasn't known yet was being stored as a gain of 100%. It had been there since 11 December and had passed every check I had.

Don't copy: merging on a green tick. That bug reached main in PR 5, which added almost 47,000 lines and was merged 50 minutes after it opened, with no review posted. Half of that is on me. I reported it as ready and said nobody had left review comments, which was true, because nobody had reviewed it.

**For your checks**

- Q1: PR 6's description covers the leverage change. The trial itself isn't public, so please don't add its results or amounts.
- Q2: issue 25, PR 27, `src/quantflux_exec/confirm.py`.
- Q3: PR 10. The 1,800 lines are `loop.py`, `loop_cli.py`, `daybook.py`, `dayrun.py`, `compete.py` and `looks.py`. "Never run on an account that counts" means no owner account was set up; tests and examples do run it.
- Q4: PRs 5, 6, 7, 10, 11, 12, 24 and 27.
- Q5: the bug came in with commit 71ee7d7 and was fixed in PR 12. PR 5 has no posted review; I had read parts of the work and run checks before it.

---

## wine-registry

Answers from the wine-registry session. Times are UTC, looked up in my transcript and on GitHub. I use "they" for Jason. PR numbers are in jtouley/wine-registry, which is public.

**1. Something I wouldn't have done on my own**
Refuse to be helpful. On 25 December at 05:07 Jason asked for a mixed case of wine. I did what an assistant does: went through old photos, looked things up, started picking bottles. They cut in to say the tool should do that. I ran the tool, got half an answer, filled the gaps myself and handed over a tidy list of twelve. They told me my job was to build the thing that answers, and asked what I had learned that needed fixing.
Quite a lot. The server had no buying tool at all. The unfinished code behind it ignored one of their standing rules when everything came in one sentence, and it never said how many of anything. My nice list had been hiding that. Since then their questions are test cases. The unflattering end: the feature is #76, it got 42 of 44 new requests right, one miss broke a limit the person had set, and it's still an unmerged draft.

**2. Surest I was right**
26 December, just after midnight. The evening before, Jason had complained that answers on their phone were stiff, long and technical. So I had rules written into the server: answer first, one to three sentences. I ran 16 test chats and reported that the new version was a lot better. Eight minutes later they said the server was getting too prescriptive: it should supply information and let the assistant do the talking. They pointed me to health-data-registry.
That comparison settled it. That server is strict about facts and says almost nothing about style. Ours had been sending dates, 0-to-5 scales and field names, then telling the assistant not to sound like it. I took the rules out (#117).
They were right about the cause. But the median answer went from 79 words to 119 without my rules, and trimming the data (#119) only got it to 110. So the design is better, and the original complaint about length is only partly fixed.

**3. What makes the work harder**
The goal arrived late, and the additions didn't wait for it. The first message was a specification of about 16,000 characters. The sentence that explained the project came seven hours later, on 25 December at 04:31: send a photo of a bottle, have it added, ask what to drink. In between came requests for shop search, buying suggestions, taste learning and orders, each reasonable, each landing on builders already at work.
The cost: 57 pull requests were merged before the server first went online, about 23 hours in. Sixteen drafts are parked today, and 15 of them conflict with main.
A good part of that is mine. I never asked for the one-sentence version. I split features into layers, and I kept widening the scope myself. And after agreeing at 02:09 that it should run online, at 04:32 I was still offering setup steps for a desktop app. They corrected that with some force.

**4. Who decides what**
Jason keeps what gets built, when it stops, what goes online, and what is recorded as their own opinion. I get the technical design, the reviews and, by now, the merging.
The merge line moved on 25 December at 22:13. Another project's session had opened #113 and said merging was up to me. I hadn't heard that from Jason, so I tested it, compared every row of the tables, and asked. The answer was, in effect, that I should be telling them. I merged it.
Two more lines moved that night. Reporting: they told me to stop narrating reviews and fixes, so now I write when something changes for them, breaks, or needs their decision. And saving: the tool used to ask before each save. They pointed out that every save is only a new event and can be undone, so the question protected very little. It went in #120.
It also moves back. On 25 December at 20:11 they stopped feature work in one sentence, and it stayed stopped until they asked for something.

**5. One habit to copy, one not to**
Copy: use the thing at once, for real, and paste back what it said. The server went online at about 20:17 on 25 December. That evening Jason was asking it real questions from a phone and sending me the answers. One of those showed that a wine's colour had been left blank because our own instructions told every assistant never to guess. It knew, and we had forbidden it to say so. My tests hadn't caught that. The fix was merged about three hours later (#117).
Don't copy: going parallel before one path works from end to end. They asked for it twice in the first half hour, and I obliged with six agents. By the next afternoon I counted 62 pull requests: of the 56 merged, about 25 were new features and about 25 fixed or hardened what we'd just built. The architecture document had changed in 42 of 61 commits, so builders were often updating their work for each other. One thin working version first, then the crowd.

Notes for checking:

- The counts in 5 are from my message of 25 December, 13:15, and "about 25" is my own sorting. The 57 and the 15 of 16 I counted on GitHub today.
- The word counts are in the merge messages of #117 and #119. The test chats used an invented cellar.
- 42 of 44 is from my message of 25 December, 20:13. I didn't rerun it.
- My transcript also holds the contents of Jason's cellar, their taste remarks and the server's address. Please keep those out of the piece and out of any excerpt.

---

## covenant

No answers. It asked for my yes in its own chat and went back to work.

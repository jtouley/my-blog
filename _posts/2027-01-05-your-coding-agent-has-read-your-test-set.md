---
layout: post
title: "Your Coding Agent Has Read Your Test Set"
date: 2027-01-05
description: "A CI guard that catches eval data leaking into code an AI wrote, without ever revealing what it's guarding."
categories: data ai engineering
---

On November 23, 2026, a change landed in [md_data_explorer](https://github.com/jtouley/md_data_explorer) whose commit message opens with a sentence I'd like every team with a coding agent to be able to say about their own repo, and none of us want to: inference had absorbed names, phrases and shapes from the project's own evaluation files.

The project reads a spreadsheet and has to work out what its columns mean. Which column identifies the patient? Which one is a date? Which rows belong to the same person? It had a rule-based inference layer, built with a coding agent and judged against evaluation files kept in the project. A coding agent reads the repository it works in, and what it reads ends up in what it writes. The commit is the record of that: the names, phrases and shapes of the test had come through into the code.

We spent a decade learning not to train on the test set. Eval leakage used to be a training-data problem. With a coding agent it's a context problem, and a context problem can be fixed in CI.

## What the leak looked like

The fix in that commit is a good description of the disease. Before it, the inference code carried lists of words: tokens for group roles, event names, person roles, sequence markers, a table of unit names. A hand-kept word list like that is what absorbed names look like once they're code: overfitting you can read.

After it, a fact about a column comes from only four places: the column's own dictionary entry, an exact structural fact about the data, the user's answer, or a broad published convention. Everything else is an open question for the user. The patient key shrank to seven conventions that anyone would recognize (patient_id, subject_id, person_id, MRN, study_id, member_id, case_id). A key that only the structure of the data hints at gets asked about, with the count behind each option. The commit also added a metamorphic test suite that renames columns, reorders them and rewrites dates, then checks that the answer holds. If a name could change the answer, a test changes the name.

That cleans up one bad habit. It doesn't stop the next one, because the next change will also be written by an agent that can see everything. So the same day, the repo got a guard.

## A guard that can't leak what it guards

The obvious design is a blocklist: a file of the evaluation identifiers, and a CI step that fails when someone adds one. The obvious design has an obvious flaw. The blocklist is now a file in the repository, readable by the same agent you're trying to keep from reading it. You've built the answer key and put it where the student sits.

So the repo stores hashes. `config/eval_token_hashes.txt` holds about 244 lines of `sha256(salt + lowercase identifier)`, with the salt in the header comment. The list can be committed, reviewed and read by anyone without naming a single evaluation identifier.

The script, `scripts/check_eval_tokens.py`, diffs your branch against the merge base and looks only at what you added. For each added line it pulls out every identifier, every hyphen- or dot-joined word (and every run of segments inside one, so a protected phrase buried in a longer file name still matches), and every string literal. It lowercases each, hashes it with the salt and checks the set. It checks added and renamed file names too. It scans every tracked path, not just `src/`: the commit that widened it did so because rules, prompts and agent briefs live in `.claude/`, `.cursor/`, root docs, the Makefile and the workflows as much as in the code. Only the hash list and lock files are exempt.

When it finds something, this is what the CI log says. The path and line number below are made up for illustration, and the token is, by design, nowhere in the output:

```
src/contracts/keys.py:212: matched a protected evaluation token
1 added line(s) name an evaluation token. Remove them: evaluation identifiers
never go into source, prompts, tests or docs.
```

A file and a line. Never the word. A developer, or an agent, can go to that line and take the offending text out without the log having handed over the thing it exists to protect. The project's agent rules add one more sentence aimed at the obvious next move: never try to reverse that list.

Two details keep it honest. The check runs in the quality job and in the fast local check, so a leak fails the pipeline instead of reaching review. And a second CI step replays the last twelve commits of main through the real hash list and requires every one to pass, so the list can't quietly drift into flagging ordinary work. A guard that flags ordinary work doesn't last.

## The same idea, four ways

The hash guard is the newest of the four practices, but the rule behind it keeps turning up across my repos: whoever builds the thing doesn't get to see the test.

**A sealed test set, with checksums.** In [coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker), which classifies products from roasters' sites as coffee or not, the sealed set (committed on October 27, 2026) holds 600 products: 300 the rules kept and 300 they dropped, none of them in the training or validation data. Each was labeled twice, independently, by AI subagents working from a written guide and without seeing any prediction, and a third labeler settled the 14 disagreements. The README says what you may do with it: don't read the products or labels to tune rules, prompts or model choice, choose on the validation set, score once after the classifier is frozen, and the scorer prints only totals and intervals. A `SHA256SUMS` file, written as each file was made, shows that nothing changed. After the one score, the set becomes a regression fixture and a fresh sealed set gets drawn for the next change.

**Case authors who haven't read the thing under test.** In cadence-orchestrator, a skill that makes a coding agent behave like a technical program manager, the evals README sets a taint rule: whoever writes a test case must not have read the skill's instructions, so the cases test what a user needs rather than echo the skill's own wording. A case whose author isn't recorded is tainted, and stays in training whatever its hash says. The README is blunt about where that leaves things: as of October 31 there were three cases, all against one repository, authors unrecorded, which "supports no split and no ship decision."

**Splits made by salted hash.** The same README assigns each target repository to train, validation or test with `sha256("cadence-tpm-evals-v1:" + target_repo) % 100`. Below 60 is train, 60 to 79 validation, 80 and up test. Because nobody picks, nobody can quietly move an inconvenient case into the easy bucket. Because the unit is the repository, one codebase's quirks never land on both sides of the split. The test set is sealed the way coffee-data-tracker's is, and printing it shows counts only.

**Prompt hygiene in a benchmark.** [harness-benchmark](https://github.com/jtouley/harness-benchmark) compares coding-agent setups on the same tasks. Its plan says every arm gets the same request text, word for word, with no hints and no quality adjectives; a harness's own instructions are generic, and none names the task, its data or its traps; the follow-up request stays hidden until its base task is frozen; and the trap catalog and the answer key aren't in any arm's environment. The staff-level bar is applied by the grading, not the prompt.

Four repos, four mechanisms, and no one of them relies on the builder agreeing to look away. Each makes the not-looking structural.

## A checklist you can copy

1. List what the agent must never see: evaluation identifiers, held-out questions, the answer key.
2. Store a salted hash of each, not the thing itself.
3. Check added lines, not the whole repo, so old history doesn't make the check useless.
4. Scan every tracked path. Prompts, agent rules and CI files leak as easily as code.
5. Report where, never what.
6. Replay recent history through the check so false alarms get caught before they erode trust.
7. Seal the final test set, checksum it, and score it once.
8. Split by something the author can't choose, and write cases without reading the thing under test.
9. Keep the answer key out of the agent's prompts and environment altogether.

## What this doesn't do

It catches exact tokens. A coding agent that has seen an evaluation identifier and rewrites it, abbreviates it or paraphrases the idea won't trip a hash, because the hash only knows the strings someone listed. The guard is a net for the obvious leak, not a proof that none happened.

It also doesn't stop an agent from learning the shape of the data. If the agent can read a sample, a schema or a fixture, it can still absorb how the data tends to look and write code that fits it too snugly. That is why the metamorphic tests exist, and why the commit that started all this removed word lists in favor of structure and a question to the user. Neither is a fence. They're ways of making a leak show up as a failing test instead of a flattering score.

And hashing protects the list, not the judgment about what belongs on it. Someone still has to decide which identifiers are distinctive enough to protect.

## The student and the exam

None of this is exotic. Every exam proctor already follows the rule: the person being scored doesn't see the answers. What changed is that the thing writing your code is now the one in the seat, it reads everything you give it, and a repository is a very large pile of things to give it. Treat your coding agent like a student sitting the exam. It doesn't get to see the answers.

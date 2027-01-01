---
layout: post
title: "Your Coding Agent Has Read Your Test Set"
date: 2027-01-05
description: "A CI guard that catches eval data leaking into code an AI wrote, without naming what it's guarding."
categories: data ai engineering
theme: ai-code-checks
---

In November, I pushed a fix to [md_data_explorer](https://github.com/jtouley/md_data_explorer) with a commit message nobody using a coding agent wants to write: the rules that guess what each column means had absorbed names, phrases, and shapes from the project's own evaluation files.

The repo reads a spreadsheet and tries to infer what its columns mean—which column identifies the patient, which one is a date, which rows belong to the same person. I built that rule-based inference layer with a coding agent and graded it against evaluation files sitting in the same repository. A coding agent reads the repo it works in, and what it reads ends up in what it writes. In this case, the test set leaked straight into the code.

We spent a decade learning not to train on the test set. Eval leakage used to be a training-data problem. With a coding agent, it's a context problem, and CI can catch the obvious cases.

## What the leak looked like

Before the fix, the inference code carried lists of words to match against column names: tokens for group roles, event names, person roles, sequence markers, a table of unit names. The names it absorbed ended up in lists like those, where you can read the overfitting for yourself.

After it, a fact about a column comes from only four places: the column's own dictionary entry, an exact structural fact about the data, the user's answer, or a broad published convention. Everything else is an open question for the user. The patient key shrank to seven conventions that anyone would recognize (patient_id, subject_id, person_id, MRN, study_id, member_id, case_id). A key that only the structure of the data hints at gets asked about, with the count behind each option. The commit also added a metamorphic test suite that renames columns, reorders them and rewrites dates, then checks that the answer holds.

![Commit a1ffe32 in md_data_explorer, in three steps. Before: hand-kept word lists removed from contracts/inference.py, shown by name only: PERSON_ROLE_TOKENS, GROUP_ROLE_TOKENS, EVENT_TOKENS, GRAIN_KIND_WORDS, SEQUENCE_TOKENS, _NAME_UNITS and 6 more constants; the file lost 561 lines and gained 445. After: PATIENT_KEY_NAMES holds seven conventions: "patientid", "subjectid", "personid", "mrn", "studyid", "memberid" and "caseid". Anything else becomes a question built in code: "Which column identifies the patient:", then the candidate columns and the reason they were offered.](https://jtouley.github.io/my-blog/assets/images/test-set-de-overfit.png)

That cleans up one bad habit. It doesn't stop the next one, because the next change will also be written by an agent that can see everything. So the same day, the repo got a guard.

## A guard that doesn't name what it guards

The obvious design is a blocklist: a file of evaluation identifiers, the distinctive names in the sealed and held-out data, and a CI step that fails when someone adds one. The flaw is that the blocklist is now a file in the repository, readable by the same agent you're trying to keep from reading it, and it names things the rest of the repository doesn't. You've built the answer key and put it where the student sits.

So the repo stores hashes. `config/eval_token_hashes.txt` holds 244 lines of `sha256(salt + lowercase identifier)`, with the salt in the header comment. The list can be committed, reviewed and read by anyone without naming a single evaluation identifier.

The script, `scripts/check_eval_tokens.py`, diffs your branch against the merge base and looks only at what you added. For each added line it pulls out every identifier, every hyphen- or dot-joined word (and every run of segments inside one, so a protected phrase buried in a longer file name still matches), and every string literal. It lowercases each, hashes it with the salt and checks the set. It checks added and renamed file names too. An added line counts wherever it lands, because rules, prompts and agent briefs live in `.claude/`, `.cursor/`, root docs, the Makefile and the workflows as much as in the code. Only the hash list and lock files are exempt.

When it finds something, the token is, by design, nowhere in the CI output:

![The eval-token guard in md_data_explorer, in three steps. First, what anyone or any agent can read: config/eval_token_hashes.txt, whose header says "sha256(salt + lowercase identifier); salt=md-eval-v1", followed by 244 hashes, the first three shown cut to 40 of 64 characters. Second, a branch adds the line SPECIAL = "zebra_cohort", a synthetic token from the test suite. Third, what CI prints for python scripts/check_eval_tokens.py --base main: "src/contracts/keys.py:2: matched a protected evaluation token" and "1 added line(s) name an evaluation token. Remove them: evaluation identifiers never go into source, prompts, tests or docs." It exits 1.](https://jtouley.github.io/my-blog/assets/images/test-set-hash-guard.png)

CI prints a file and a line. A developer, or an agent, can go there and take the offending text out without the log having handed over the thing it exists to protect. The project's agent rules add one more sentence aimed at the obvious next move: never try to reverse that list. To be blunt about what that list is: a fast hash with the salt in plain view, over English and clinical words, falls to a dictionary attack. This is a context-window boundary, not cryptography. It stops an agent from passively absorbing the answer key, not a model that sets out to brute-force it.

Two details keep it honest. The check runs in the quality job and in the fast local check, so a leak fails the pipeline instead of reaching review. And a second CI step replays twelve merged commits, the last ones on main when the list was built, through the real hash list and requires every one to pass, so a change to the list can't quietly start flagging ordinary work.

## The same idea, four ways

The rule behind the hash guard keeps turning up across my repos: whoever builds the thing doesn't get to see the test.

**A sealed test set, with checksums.** In [coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker), which classifies products from roasters' sites as coffee or not, the sealed set (committed on October 27, 2026) holds 600 products: 300 the rules kept and 300 they dropped, none of them in the training or validation data. Each was labeled twice, independently, by AI subagents working from a written guide and without seeing any prediction, and a third labeler settled the 14 disagreements. The rules for using it are strict: don't read the products or labels to tune rules, prompts or model choice; choose on the validation set; and score once, after the classifier is frozen. The scorer prints only totals and intervals. A `SHA256SUMS` file, written as each file was made, shows that nothing changed. The one score was taken on October 28, so this set is a regression fixture now, and the next change that needs a full evaluation gets a fresh one. As of December 24, the labels hadn't had a spot-check by a person.

![The sealed test set in coffee-data-tracker. Running "sha256sum -c SHA256SUMS" in eval/sealed prints OK for all eleven files: sample.json, blind_0.json, blind_1.json, labels_A.json through labels_D.json, agreed.json, settled.json, inputs.json and pred_rules.json, and exits 0. In a scratch copy, one added newline in settled.json makes it print "settled.json: FAILED" and "sha256sum: WARNING: 1 computed checksum did NOT match", and exit 1. No product or label is shown.](https://jtouley.github.io/my-blog/assets/images/test-set-sealed-set.png)

**Case authors who haven't read the thing under test.** In cadence-orchestrator, a skill that makes a coding agent behave like a technical program manager, the evals README sets a taint rule: whoever writes a test case must not have read the skill's instructions, so the cases test what a user needs rather than echo the skill's own wording. A case whose author isn't recorded is tainted, and stays in training even when the hash split below would put it in validation or test. The README is blunt about where that leaves things: as of October 31 there were three cases, all against one repository, authors unrecorded, which "supports no split and no ship decision."

**Splits made by salted hash.** The same README assigns each target repository to train, validation or test with `sha256("cadence-tpm-evals-v1:" + target_repo) % 100`. Below 60 is train, 60 to 79 validation, 80 and up test. Because nobody picks, nobody can quietly move an inconvenient case into the easy bucket. Because the unit is the repository, one codebase's quirks never land on both sides of the split. The test set is still empty. Once it has cases it gets sealed the way coffee-data-tracker's is, and printing it shows counts only.

**Prompt hygiene in a benchmark.** [harness-benchmark](https://github.com/jtouley/harness-benchmark) compares coding-agent setups on the same tasks. Its plan says every setup gets the same request text, word for word, with no hints and no quality adjectives like "staff level"; the grading applies that bar instead. A harness's own instructions are generic, and none names the task, its data or its traps, the known causes of a wrong answer. The follow-up request stays hidden until its base task is frozen, and the list of traps and the answer key aren't in any setup's environment.

## A checklist you can copy

Items 1–6 are the hash guard. Items 7–9 are the wider eval hygiene around it.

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

It also doesn't stop an agent from learning the shape of the data. If the agent can read a sample, a schema or a fixture, it can still absorb how the data tends to look and write code that fits it too snugly. That is why the metamorphic tests exist, and why the commit that started all this removed word lists in favor of structure and a question to the user. Both are ways of making a leak show up as a failing test instead of a flattering score.

And hashing protects the list, not the judgment about what belongs on it. Someone still has to decide which identifiers are distinctive enough to protect.

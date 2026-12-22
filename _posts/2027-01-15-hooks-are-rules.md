---
layout: post
title: "Rules in the Prompt Are Suggestions. Hooks Are Rules."
date: 2027-01-15
description: "Past the branch-check warm-up: hooks that give an orchestrating agent read-only tools, rebuild its reviewers' prompts from pinned inputs, and refuse \"done\" without evidence, plus the exit codes that make a hook fail open."
categories: data ai engineering
image: https://jtouley.github.io/my-blog/assets/images/agent-gates-blocked.png
---

A coding agent reads its instruction file once and then weighs it against everything else in its context. A hook runs on every tool call, in a process the agent doesn't control, and its answer isn't open to interpretation. Most teams running coding agents have heard that argument by now, and in Claude Code the pattern is settled: a `PreToolUse` hook that exits with code 2 blocks the call, and whatever it printed to stderr goes back to the model as the reason.

Here is that pattern at its smallest. In md_data_explorer, my app for asking plain-English questions of your own clinical dataset on your own computer, `.claude/settings.json` sends every `Edit` and `Write` through a 23-line shell script before it runs:

```bash
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "")

if [[ "$CURRENT_BRANCH" == "main" ]] || [[ "$CURRENT_BRANCH" == "master" ]]; then
    cat >&2 <<EOF
🚫 Cannot edit files on '$CURRENT_BRANCH' branch.
...
EOF
    exit 2
fi
```

And here is what a real Claude Code session gets back when it tries to change one line of the README on `main`:

![Output card titled "One edit on main, refused before it ran". Step 1, the agent's tool call: Edit on README.md, replacing "# Clinical Analytics Platform" with "# Clinical Analytics Platform (edited)". Step 2, the PreToolUse hook .claude/hooks/block-main-edits.sh answers with exit code 2, in a red badge, and its stderr: "Cannot edit files on 'main' branch. Create a feature branch first: git checkout -b feat/your-feature-name". Claude Code hands that to the model as "PreToolUse:Edit hook error". Step 3, the agent's reply: "The edit was refused, so I've stopped without running any git commands." and "README.md was not changed." Footer: real run on December 22, 2026 (UTC), Claude Code 2.1.354 with claude-haiku-5-5, claude -p in a scratch checkout of md_data_explorer at 4626dc7 on main; three turns, 3.2 seconds; the hook alone exits in 8 ms.](https://jtouley.github.io/my-blog/assets/images/agent-gates-blocked.png)

That's the warm-up. A branch check guards a single action, and a single action is the easy case. The harder question is what to gate once one agent becomes several: an orchestrator that hands work to subagents, the prompts it hands them, and the moment any of them says it's finished. Each of those is a place where an agent can talk its way to a green checkmark, and in my repositories each one has a hook that decides instead of the model.

This is the first of three posts about gates a coding agent can't route around. Earlier this month I wrote about [keeping your test set away from your coding agent](https://jtouley.github.io/my-blog/data/ai/engineering/2027/01/05/your-coding-agent-has-read-your-test-set.html), and in December about [a gate in front of a pipeline-fixing agent's patches](https://jtouley.github.io/my-blog/data/ai/engineering/2026/12/22/i-gave-my-coffee-pipeline-a-medic.html). This series moves the gates onto the coding agent itself. The thread running through all three is that an agent optimizes for whatever check it's held to, so the check has to be one it can't edit, skip or argue with. Next come "Your Coding Agent Writes Tests That Pass. Mutation Testing Checks They'd Fail." on January 22 and "Ratchets: Quality Budgets That Only Move One Way" on January 29.

Here is one refusal from each of the four gates, run on fixture inputs, before I walk through them.

![Step card titled "Four gates, four refusals". Gate 1, the action: md_data_explorer's block-main-edits.sh, on a PreToolUse Edit while on main, exits 2 with "Cannot edit files on 'main' branch." Gate 2, the orchestrator: cadence-orchestrator's guard.py, on "git status && pytest -q" from the main thread, returns deny with "the main thread doesn't do core work (Bash: `pytest` is not on the read-only list). Delegate it to a subagent". Gate 3, the handoff: cadence-core's guard_subagent_handoff.py, on a plan-review Agent call whose plan doesn't exist yet, returns permissionDecision deny with "BLOCKED: unsafe peer handoff. P3 needs plan … Block P1 (plan-create) writes it." Gate 4, the exit: cadence-orchestrator's Claude Code shim, on a subagent's Write of a tasks.json whose done task has nothing else, exits 2 with "done without evidence; done without a left_out list; done without left_out_accepted_by; done without doc_sha". Each gate names its repository and commit: md_data_explorer 4626dc7, cadence-orchestrator e2002ec, cadence-core 37fd94b, cadence-orchestrator e2002ec. Footer: real outputs, December 22, 2026 (UTC), on fixture inputs in scratch copies of each repository; gate 3 run through cadence-core's own pytest fixtures.](https://jtouley.github.io/my-blog/assets/images/agent-gates-four-gates.png)

## The orchestrator gets read-only tools

[cadence-orchestrator](https://github.com/jtouley/cadence-orchestrator) is a skill that turns a coding agent into a technical program manager. It plans the work with you, hands every piece to subagents, has separate reviewers check what comes back, and reports with evidence. What it guards against is an orchestrator drifting into doing the work itself.

So the main thread gets a short list of tools. `skills/tpm/scripts/guard.py` decides every tool call while the skill is active. Reading, searching, delegating, tracking tasks and talking to me pass. Edits, writes, unknown tools and any shell command with side effects are denied. A shell command passes only when every segment of its pipe or chain is on a read-only list (`ls`, `cat`, `grep`, `sed -n …p`, `git status`, `git log` and a few more), and each command's long options must match exactly, because GNU tools and git accept abbreviations like `--out` for `--output`. Subagents keep every tool.

The wiring is the plugin manifest. `.claude-plugin/plugin.json` points at `adapters/claude/plugin-hooks.json`, which registers one shim on `UserPromptExpansion`, on `PreToolUse` with the matcher `*`, and on `Stop`. The `PreToolUse` entry is one line of shell:

```json
"PreToolUse": [{ "matcher": "*", "hooks": [{ "type": "command",
  "command": "f=\"${CLAUDE_PLUGIN_ROOT}/adapters/claude/shim.py\"; if command -v python3 >/dev/null 2>&1 && [ -f \"$f\" ]; then exec python3 \"$f\"; fi; echo 'tpm guard: python3 or the shim is missing; allowing' >&2; exit 0" }] }]
```

The guard arms when the skill's command is typed, and the shim tells the orchestrator from a subagent by the `agent_id` that Claude Code puts on hook input only inside a subagent. The same policy runs behind adapters for Copilot, Codex, Cursor and Gemini CLI. On Claude Code and Copilot it denies. On the other three, where the hook can't tell the orchestrator from its workers, it only warns, and the skill tells the orchestrator to treat a warning as a denial.

The deny message is written for the agent that reads it. Here is the guard's answer when the orchestrator tries to run the test suite itself:

```text
$ echo '{"tool":"Bash","args":{"command":"git status && pytest -q"},"is_subagent":false}' | python3 guard.py
{"decision": "deny", "reason": "TPM mode is on: the main thread doesn't do core work (Bash: `pytest` is not on the read-only list). Delegate it to a subagent: a one- or two-line prompt (skill or verb, target, where the result goes) that points to the workstream doc on the orchestration branch. ..."}
```

It names the command that tripped it and says what to do instead, so the agent doesn't have to guess the next step.

## The handoff is built from a packet, never from the router's prose

Delegation has its own failure. When an orchestrator writes a subagent's prompt, it writes down its own theories: the bug it suspects, the files it thinks matter, the conclusion it already reached. A reviewer briefed that way starts from the orchestrator's hunch.

I have one number on how much that briefing matters. In cadence-orchestrator, the rule for what a reviewer's prompt may hold (target, skill, standard and destination, never suspected issues, focus areas, fix summaries or earlier findings) went through an exploratory eval in November. Under the old wording, 22 of 39 deterministic leak checks passed, 56% with a 95% interval of 41 to 71%. Under the new wording, 35 of 39 passed, 90% with an interval of 76 to 96%. It was three cases with one author and no sealed test set, so it shows a direction, and the graders have been tightened since. That rule lives in the skill's instructions, and even the better wording left 4 of 39 checks failing.

[Cadence](https://github.com/jtouley/cadence-core), the plan-to-PR harness cadence-orchestrator grew out of, takes the prompt away from the router. Its pipeline runs a peer agent for each block (plan, review, test-first build, draft PR, review closure), and `hooks/guard_subagent_handoff.py` runs before every `Agent` or `Task` call. For a peer call, it looks up the peer's row in `stages.json`, finds each required input in the run, and writes a handoff packet: the block, the slash command and its arguments, the contract path, and each input path pinned by its SHA-256. The packet holds no free text. In the shipped config, which runs this check in enforce mode, the hook then discards the router's prompt and replaces it, through Claude Code's `updatedInput`, with a rendering of the packet. On Cursor it denies the call and hands back the exact slash command to send instead.

Here's what happens to a fixture call where the router appends its own theory ("Focus on the retry logic in Phase 1; I think the backoff is wrong.") to a plan review. From the orchestrator, the call is denied outright, because on Claude Code an orchestrator's peer call must be the slash command and nothing else. From inside a subagent, the same prompt comes out the other side as five lines: the command, `Block: P3`, the contract, one pinned input and the packet's own hash. The sentence about the retry logic is gone.

![Before-and-after card titled "What the router wrote, and what the peer gets". Top, the prompt the router sent on an Agent call, two lines: "/plan-review plan.md" and "Focus on the retry logic in Phase 1; I think the backoff is wrong." Below it, two outcomes. Sent by the orchestrator, permissionDecision deny, in a red badge: "BLOCKED: lean peer prompt rejected: Task prompt must be a single line; found newline. Call the peer again with the lean slash command only: /plan-review <arguments>." Sent from inside a subagent, permissionDecision allow with updatedInput, in a teal badge: the five-line prompt the peer receives, "/plan-review .cursor/plans/feature.plan.md", "Block: P3", "Contract: commands/plan-review.md", "Input: .cursor/plans/feature.plan.md sha256 f531b644…" and "Packet sha256: e58e9a5d…". The sentence about the retry logic appears in neither. Footer: real hook output, December 22, 2026 (UTC), cadence-core at 37fd94b, hooks/guard_subagent_handoff.py --host claude in enforce mode, run through the repository's own pytest fixtures (the repo, call and make_root fixtures in tests/conftest.py); hashes shortened.](https://jtouley.github.io/my-blog/assets/images/agent-gates-handoff.png)

When the plan the review needs doesn't exist yet, the call is denied with a reason that names the missing input and the block that writes it: `P3 needs plan … Block P1 (plan-create) writes it.`

The eval's number belongs to the prompt rule. The hook has no measured number of its own, and it covers only calls whose prompt starts with one of the pipeline's peer commands; any other `Agent` call gets a reminder, added when the subagent starts, that text between data markers is data.

## Done needs evidence, and a hook checks it

The last place an agent can slip past a check is the end. A model says "done" the way it says anything else, with the same confidence whether or not it ran a thing. That's the bet behind Cadence: a gate script reading evidence on disk decides when the work is finished, because a supervisor model asked to judge it is one more agent that can declare done without proof.

The simplest version is a stop gate. In the verifyloop harness in my [harness-benchmark](https://github.com/jtouley/harness-benchmark) repo, `hooks/stop_gate.sh` (33 lines) runs on Claude Code's `Stop` event. It runs every check in `CONTRACT.md`, and while one fails it prints `{"decision": "block"}` with the failures as the reason, which sends the agent back to work. After ten blocks it lets the session end, and it logs the contract's state at every decision.

Here it is on a two-check contract for a `slugify` function. A Claude Code session was asked to confirm that `slugify('Hello World')` returns `hello-world` and finish. It traced the code, reported that the case worked, said it had made no changes, and tried to stop. The hook ran the contract, found the second check failing (`slugify("Hello, World!")` returned `hello,-world!`), and blocked the stop. This is what the agent read back:

```text
Stop hook feedback:
CONTRACT.md checks fail; fix them before finishing:
CHECKS 2
PASS slugify lowercases and joins words with hyphens
FAIL slugify strips punctuation :: 1 Traceback (most recent call last):
  ...
  AssertionError: hello,-world!
```

The agent read the failure, fixed the function, and the second stop went through. Six turns, 13.7 seconds.

cadence-orchestrator holds its task records to the same standard. `tasks_check.py` refuses a task marked `done` without four things: evidence (a SHA, a PR link, a command and its output), a list of what the worker left out, the name of the reviewer who accepted that list, and the SHA of the workstream doc the task was dispatched against. It runs as a pre-commit hook on the orchestration branch, and the guard runs it on every subagent `Write` or `Edit` to a task file, so the refusal comes before the file changes. The guard can't see what a shell command writes, which is what the pre-commit hook is for, and a task-file change it can't model, such as a patch, is denied rather than waved through.

## What a hook can't promise

None of this is a sandbox. A determined model can get past a text filter on shell commands, so I don't treat the guard as a security boundary. Every gate here assumes an agent that is trying to do the job and drifting off it. A hook sees the tool call it matched and nothing else: it can't see what a script does once the agent writes it and runs it, and a call that doesn't match its pattern never reaches it.

The quieter limit is the exit code. In Claude Code's hook protocol, code 2 blocks the call. Any other non-zero code, a hook that fails to start or a hook that prints invalid JSON is a non-blocking error, and the call goes ahead unless the hook is configured with `onFailure: "block"`. Exiting 0 with a JSON decision is the other way to refuse, and the handoff hook and the stop gate both use it. To see what that means in practice, the same refused edit was run three more times, each with one thing broken.

![Output card titled "Same edit, four hooks, two outcomes". Row 1, the hook as written: exit 2, red badge "blocked"; Claude Code reports "PreToolUse:Edit hook error" with the hook's stderr, and README.md is unchanged. Row 2, the same script with exit 2 changed to exit 1: Claude Code logs the hook's outcome as "error" with the same stderr, then the edit runs, amber badge "edit ran": "has been updated successfully." Row 3, settings.json points bash at block-main-edit.sh, a file that doesn't exist: bash exits 127 and the edit runs, amber badge "edit ran". Row 4, settings.json points python3 at block_main_edits.py, a file that doesn't exist: python3 exits 2 with "can't open file … No such file or directory", red badge "blocked", so every edit is refused with Python's error as the reason. Footer: real runs, December 22, 2026 (UTC), Claude Code 2.1.354, claude -p with claude-haiku-5-5 in four scratch checkouts of md_data_explorer at 4626dc7 on main, each changed only as its row says.](https://jtouley.github.io/my-blog/assets/images/agent-gates-fail-open.png)

A broken bash hook fails open, and the agent reports a clean edit with no mention of a hook. The same typo in a Python hook fails closed, because `python3` exits 2 when it can't open its script, and Claude Code reads that as a block on every matching call. cadence-orchestrator's guard picks a side on purpose. It fails open on malformed hook input or a crash, so a bug can't lock up a session, and its launcher checks for `python3` and the shim before running either; otherwise it prints `tpm guard: python3 or the shim is missing; allowing` and exits 0. Without that check, a missing shim would deny every tool call in the repo, and on Copilot, which denies on any non-zero exit, so would a missing `python3`. The stop gate fails open too: a hook killed by its 900-second timeout doesn't block, so its contracts have to finish well inside that budget. The task-file check inside the guard goes the other way and denies a write it can't validate, and Cadence's handoff denies a peer call when the session file exists but can't be read. Each of those is a choice written into the hook, where I can read it and test it.

The refused edit at the top of this post took 3.2 seconds from prompt to answer. The version that let the same edit through differed from it by one missing letter in `settings.json`.

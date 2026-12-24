---
layout: post
title: "The Contract Is the Prompt"
date: 2027-01-26
description: "How a data contract writes the SQL, the refusals and the caveats an AI model hands back, so the rules travel with every answer."
categories: data ai engineering
image: https://jtouley.github.io/my-blog/assets/images/contract-prompt-three-layers.png
---

Ask my public-health server how many clinical *Candida auris* cases Michigan reported in 2025 through week 45, and the answer comes back with two numbers. CDC's 2025 weekly table said 147. Its 2026 table, printing the same weeks again, says 217.

Under those two numbers come more than twenty lines of notes. One tells the reader to take a running total at the latest week and never add one week's total to the next. Another says a week CDC marked with a dash has no number, so it never counts as zero. A third keeps clinical cases apart from screening detections, because the two are different series.

The model wrote none of those lines. They live in the data contract and the catalog entry for CDC's weekly table, and code attaches them to every answer from that table, whichever tool the model called.

That's the argument of this post. When you point Claude or any other model at a database, it knows only what you hand it. Hand it a schema and it learns column names and types. It doesn't learn that one column is a running total, that a dash means nobody reported, or that two series that look like one disease count different things. Those facts usually exist already, in a contract or a codebook somebody wrote for the next analyst. I put them where the model's tools have to read them, and the contract became the most useful context the model gets.

The project is [health-data-registry](https://github.com/jtouley/health-data-registry), an open-source MCP server (a connector that lets Claude call tools) that answers clinicians' questions from official public infectious-disease data from CDC, WHO and other publishers. Every dataset has an ODCS data contract and a semantic model beside it. I've written about [those two Michigan numbers]({{ site.baseurl }}{% post_url 2026-12-19-building-health-data-registry-a-governed-zero-hallucination-mcp-server-for-public-health-data %}) and about [the dbt pipeline the contracts generate]({{ site.baseurl }}{% post_url 2027-01-12-contracts-that-write-the-pipeline %}). This post is about the lines under the numbers, and what the contracts do while the model is asking.

## A schema gives the model types, not meaning

Here's the query most agents would write for that same question, against CDC's weekly table, where `m1` holds each week's count:

```sql
SELECT SUM(m1) AS cases FROM cdc_nndss_weekly
WHERE label = 'Candida auris, clinical' AND states = 'Michigan'
  AND year = 2025 AND week <= 45
```

It returns 15. The year-to-date column at week 45 says 147. Both columns are integers, and nothing in the schema tells the model that one of them is wrong for this question.

The semantic model tells it, on the week dimension: `non_additive: true`, with the reason "late reports reach only the year-to-date count, so a year's weekly counts add up to less than the year's own count." The contract says the same thing on the column, and declares the dash on each flag column as `noCasesCode`. A reviewer reads those declarations in a pull request, and the server reads them on every call.

![Three-layer card titled "What the contract did to one model-written query". Layer 1, the declarations, from health-data-registry's semantic/cdc_nndss_weekly.yaml and contracts/cdc_nndss_weekly.odcs.yaml: the mmwr_week dimension is non_additive: true, with non_additive_reason "late reports reach only the year-to-date count, so a year's weekly counts add up to less than the year's own count", and each flag column declares noCasesCode "-". Layer 2, the SQL: the query as written, SELECT SUM(m1) AS cases from cdc_nndss_weekly for Candida auris, clinical, Michigan, 2025, weeks up to 45; then the SQL that ran, which adds COUNT(*) FILTER(WHERE m1 IS NULL) AS cases_values_with_no_number. Layer 3, the answer: cases 15, cases_values_with_no_number 32, with the method line "Weekly counts undercount the year: reports that arrive late are added to the year-to-date count, not to the week they belong to", naming the year-to-date count (m3) at the year's last week as the figure without that problem. Footer: real output of query_sql from the hosted health-data-registry server, run December 21, 2026, source cdc_nndss_weekly, snapshot 20261125T011234Z-37ea683a9a1f; declarations as of health-data-registry 925fbe2.](https://jtouley.github.io/my-blog/assets/images/contract-prompt-three-layers.png)

So the server ran the model's sum and changed what came back. The SQL that ran gained a column, `cases_values_with_no_number`, because the contract says a dash has no number: 32 of those weeks had none. The method line under the answer says weekly counts undercount the year, quotes the semantic model's reason, and points to the year-to-date count as the figure without that problem.

## Why this doesn't live in a prompt

A system prompt can tell a model to be careful with running totals. It says so once, for every table, and leaves the model to decide when it applies. The rules I need are specific to a column: the dash in this CDC table, the clinical and screening series in the same one, a share published as a proportion in another. The damage the tools are built to prevent has one source: summed rates, total rows counted twice and bad joins all come from SQL a model wrote freely.

I used to hand-roll my contracts. I stopped because there was no reason to reinvent the wheel, and a universal standard gets more mileage. The Open Data Contract Standard comes from Bitol, whose technical steering committee is chaired by my friend Jean-Georges Perrin. Version 3.2.0 added a context section, which brings the best parts of a semantic layer into the contract itself. What a table means and how an agent may use it end up in one reviewed file.

## The contract writes the SQL

The registry's main tools never let the model write SQL at all. `get_series`, `get_rate`, `get_aligned_with_gbd` and the other named tools go through `query.py`, which compiles the semantic model's metrics into SQL with each metric's aggregation rule. For Michigan's year, that rule reads the running total at the year's last week instead of adding weeks, which is why `get_series` answers 178 for all of 2025. It keeps the 2026 table's 217, which covers only weeks 1 to 45, as a separate restatement and never merges the two.

`query_sql` is the escape hatch for questions the named tools don't cover. It accepts one read-only `SELECT` over catalogued tables with allowlisted functions, and it reads the same declarations, which is how the model's sum came back with an extra column and a note.

## The contract writes the refusals

Most of what the registry once refused, it now answers with a note. That rule changed in November, in a decision record titled "Show everything; qualify, don't decide," because a physician shouldn't be told there's no answer when the registry holds the data. What still refuses is structural. Here's a join across two *C. auris* sources, CDC's case counts and its lab network's resistance figures:

![Refusal card titled "A join the contracts don't declare". The question, as SQL sent to query_sql: SELECT w.states, w.m2, a.* FROM cdc_nndss_weekly w JOIN cdc_arln_cauris a ON a.year = w.year WHERE w.states = 'Michigan' LIMIT 5. The answer, refused: "That query can't run: The tables cdc_arln_cauris and cdc_nndss_weekly can't be combined: their contracts don't declare a join between them, so rows may not line up. Query each one on its own." Next step: "Use get_series, get_rate or describe_dataset, which answer most questions without SQL." Footer: real output of query_sql from the hosted health-data-registry server, run December 21, 2026; the refusal is raised by _check_pairs in src/health_data_registry/sql_guard.py at health-data-registry 925fbe2.](https://jtouley.github.io/my-blog/assets/images/contract-prompt-refusal.png)

The reason comes from the contracts, and so does the fix. A legitimate question that gets refused is fixed with a new metric or a declared relationship in the contract. An agent that gets something wrong is fixed the same way, with a change to a reviewed YAML file that every tool and every model reading that table picks up from the same place.

## Caveats travel with the number

The lines under the Michigan answer come from two files. The catalog entry holds caveats in plain clinical words, some for the whole table and some for one condition. The contract holds the codes and the declarations behind them, like the dash. Code attaches the right ones to every answer, so the model never has to remember to add them. It still writes the reply, but it writes it with every caveat in front of it.

![Card titled "Where the lines under Michigan's answer come from". The answer: compare_publications("Candida auris, clinical", 2025, ["Michigan"], week=45) returns 147 in CDC's 2025 weekly table and 217 in its 2026 table. Four lines printed under it, each with the file it comes from. The line on year-to-date counts (read the latest week, never add them across weeks) comes from catalog/cdc_nndss_weekly.yaml, caveats. The line on the dash (a flagged count has no number and is not read as zero) comes from contracts/cdc_nndss_weekly.odcs.yaml, noCasesCode on each flag column, worded in the catalog's caveats. The line keeping clinical and screening cases apart comes from the catalog's condition_caveats for Candida auris, clinical, a declaration I reviewed on 25 November 2026. The line on the registry's automated question sets comes from golive.py, CHECKS_PENDING. Footer: real output of compare_publications from the hosted health-data-registry server, run December 21, 2026; files as of health-data-registry 925fbe2.](https://jtouley.github.io/my-blog/assets/images/contract-prompt-caveat-sources.png)

`list_caveats` goes one step further and prints what the contract doesn't know. For this table, one open question is whether next year's figure for a year counts the same cases as that year's own, with the gaps that raised it: California's 2023 count was 1,275 in its own table and 551 in the next. Until a domain reviewer answers, both are returned as separate observations and neither is called final, which is why nothing under 147 and 217 says which one is right.

That follows the project's first rule. Only three things may change a number: the publisher's own codebook, a structural fact that can be checked exactly, and a declaration I've reviewed as maintainer. Whatever none of them settles stays written down as an open question, and an agent reading the contract sees the question too.

## The same rule when the data is yours

[md_data_explorer](https://github.com/jtouley/md_data_explorer) applies the idea to data nobody has documented yet. It's a desktop app for anyone in medicine with a spreadsheet of patients and a question: open a CSV, type "compare outcome by diabetes," and the app picks the analysis and runs it, with the language model running locally through Ollama, so nothing leaves the machine. Its decision record is titled "The data contract is the source of truth for what an uploaded file means."

Each upload gets its own ODCS contract, written once per version, with a semantics section filled by one inference pass: what one line is, which column names the patient, the one date format with a worked example, the missing-value codes and the units. Every part of the app reads it through one read API, and SQL the model writes must read it too and may not re-derive keys, dates or codes. When the inference isn't sure about a fact that would change a number, it records an open question in clinical words and leaves the values as they are. On screen, the facts read like "999 in grip means not recorded."

## What it doesn't do

A contract holds only what the publisher documented and what a maintainer declared after review. The model can still misread a correct answer or summarize away a caveat it was handed. The registry is moving to ELT, and some older load code still changes values before a contract can vouch for them. And CDC's weekly table, the one in every example here, hasn't yet been through the registry's automated question sets, and each answer from it says so in one line, beside the figures.

The contracts, semantic models and SQL guard are Apache-2.0 at [health-data-registry](https://github.com/jtouley/health-data-registry). The table in this post is described in `contracts/cdc_nndss_weekly.odcs.yaml`, and its semantic model is `semantic/cdc_nndss_weekly.yaml`.

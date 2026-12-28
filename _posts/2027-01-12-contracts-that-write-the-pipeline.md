---
layout: post
title: "Contracts That Write the Pipeline"
date: 2027-01-12
description: "Generating dbt models, tests, and AI query guardrails from a single ODCS file."
categories: data ai engineering
---

Most data teams maintain the same facts in three places: a contract or doc that describes a column, a dbt model that casts and renames it, and a test file that checks its bounds. Everything stays in sync until the first upstream schema change—then one file gets updated, the other two drift, and nobody notices until a dashboard looks wrong.

When I built health-data-registry—an open-source server that lets clinicians query CDC and public-health datasets—I had dozens of messy tables to model and zero interest in hand-writing staging SQL for all of them. More importantly, an LLM querying a warehouse doesn't have the tribal knowledge to spot when a model and a doc disagree; it just guesses.

So I collapsed the contract, the models, and the named tests into a single source. Each dataset gets one ODCS (Open Data Contract Standard) contract, and `make contracts` generates the dbt sources, staging models, intermediate models, and tests directly from it. The pattern isn't specific to healthcare—it's just what happens when you stop treating data contracts as documentation and start treating them as compiler input.

## The three copies

Public-health datasets are full of places where the three copies stop lining up. Take CDC suppression codes: a small count gets masked with a flag or left blank for privacy, meaning "there were cases here, just too few to publish." The contract documents that flag. Downstream, someone writing the dbt model needs a clean integer column for a chart, so they strip the flag, cast it to null, or coalesce it to zero. The dbt test runs against the model's output and passes. Nothing fails in CI, but "suppressed for privacy" just got quietly rewritten into "zero cases."

An analyst who works with that table every day might catch it because they know the dataset's quirks. An LLM querying the warehouse won't—it sees a clean integer column and confidently reports zero cases for a state or county that actually had them. That's why I wanted every fact written down once, in a file a human reviews in a pull request, with the models and tests generated from it.

## What the contract holds

Each dataset gets an [ODCS](https://bitol-io.github.io/open-data-contract-standard/latest/) v3.2.0 contract. It covers the schema, the units, the missing and suppression codes, and the quality rules. There were 117 of them on December 24, 2026, each next to a catalog entry that declares the dataset's grain and a semantic model that declares its metrics.

Take the CDC's table of antifungal resistance in *Candida auris*, a yeast. One row is one drug, one year and one place. The contract says so in the schema, and the usage note says what you may not do with it: never add rows across drugs, because one isolate (the yeast grown from one specimen) is tested against several, and never add the United States row to the states. That note is prose for a reader. The generator treats the structured parts of the contract as instructions.

Here is one of those parts, a quality rule on the column that counts resistant isolates:

```yaml
quality:
  - id: resistant_not_above_tested
    dimension: consistency
    severity: error
    type: sql
    description: "Resistant isolates are some of the tested isolates, so never more than them (an exact structural fact of a count of a subset)."
    query: "SELECT COUNT(*) FROM {object} WHERE number_of_resistant_isolates > number_of_isolates"
    mustBe: 0
```

And here is what `make contracts` writes into the intermediate model's schema file, without a human touching it:

```yaml
- odcs_check:
    name: cdc_arln_cauris_resistant_not_above_tested
    arguments:
      measure_sql: SELECT COUNT(*) FROM {object} WHERE number_of_resistant_isolates > number_of_isolates
      condition: measured = 0
    config:
      severity: error
      meta:
        dimension: consistency
        rule: resistant_not_above_tested
        contract: contracts/cdc_arln_cauris.odcs.yaml
      checks: Resistant isolates are some of the tested isolates, so never more than them (an exact structural
        fact of a count of a subset).
```

The query is the same string. The severity is the same. The test points back to the contract that produced it, and the generated file opens with a comment that says "Do not edit: change the contract and regenerate." The same rule also runs when the server reads a snapshot, through Python instead of dbt, so the build and the read path can't apply different versions of it.

Total rows work the same way. The contract for that table says the United States row is the one where `state_abbreviation = 'US'`. The generated intermediate model turns that into a column, `coalesce((state_abbreviation = 'US'), false) AS "is_total_row"`, and nothing downstream has to remember which row is the total.

## What gets generated, and what doesn't

The generator is one Python module, and nothing in the staging directory is written by hand. For every dataset it writes the raw source declaration, a typed staging model with an enforced dbt model contract, and a schema file with the tests the contract implies: row counts that must match between layers, not-null on required columns, accepted values for flag codes, a fill-rate check on columns the contract doesn't say may be empty, and the quality rules above. For marts it writes the SQL too, renaming and deriving columns as the contract declares.

Staging never drops or deduplicates a row. The business rules the contract states, such as which rows are totals, are added as columns beside the published values.

Two guards stop the generated files from drifting from the contract. Changing a field in the raw source declaration without bumping the contract's version is refused by the generator. And a `--check` mode, which the dbt build, the pre-commit hooks and CI all run, fails if regenerating would change a file in `transform/`. If I edit a contract and forget to regenerate, the build says so.

![Three-step card titled "Change one word in the contract, and the build won't run until the tests are regenerated". Step 1, edit the contract by hand: in contracts/cdc_arln_cauris.odcs.yaml, under the rule resistant_not_above_tested (dimension: consistency), "severity: error" becomes "severity: warn". Step 2, forget to regenerate, and the check refuses: "uv run python -m health_data_registry.transform_gen --check" prints "out of date: transform/models/intermediate/int_cdc_arln_cauris.yml (run make contracts)" and exits 1. Step 3, make contracts rewrites the generated test: in transform/models/intermediate/int_cdc_arln_cauris.yml, the config's "severity: error" becomes "severity: warn", with meta rule resistant_not_above_tested. Footer: real output, December 20, 2026, in a scratch copy of health-data-registry 925fbe2: one edit to the contract, then transform_gen --check (the first step of make transform, the pre-commit hooks and CI), then transform_gen; the edit was not committed anywhere.](https://jtouley.github.io/my-blog/assets/images/hdr-contract-drift.png)

The dbt unit tests aren't generated. The contract defines the expected behavior, but the fixtures are written by hand, dataset by dataset. They feed a few rows through a model and check the typing and the renaming, including a share that must stay a proportion between 0 and 1 and never be rescaled to a percent.

## The rule that stops a sum

The semantic model sits next to the contract and carries the part that decides whether a number can be added. Each dimension can be declared non-additive, with a reason. For the *Candida auris* table, the reason on the drug dimension is that the same isolate is counted under each drug it was tested against, and CDC's combined rows, such as the one for resistance to either of two related drugs, repeat the single-drug rows.

When someone asks the server for a total across drugs, it reads that declaration and refuses. A SQL query that adds up the isolates tested in the United States each year gets this back:

> This query adds up cdc_arln_cauris across antifungal_class, drug, region, whose values overlap or count different things (a Total row beside its parts, or different conditions), so the sum would count the same cases twice or mix different things. Filter each of them to one value in WHERE, or add it to GROUP BY to get one row per value.

## The contract against the publisher

A contract describes what a publisher served on the day someone read the codebook. Publishers change layouts without telling anyone. So a scheduled job, running every Friday, checks each contract against the live publisher and asks whether it still serves every field the contract reads. If it doesn't, the job opens an issue, or comments on the one that's open. A few adapters, the code that reads each publisher's data, already check the layout on every read, so the job skips those and says so in its output.

## What the AI sees

When a clinician's AI assistant queries the server, the tools it calls build their SQL from these same definitions: the column meanings, the units, the missing codes, the non-additive dimensions. They don't invent a join or a metric. When the semantic model declares that a published share is a proportion, the tool reports the published figure and doesn't compute a rate per 100,000 that the data can't support.

I covered the raw storage and guarded SQL layer in [an earlier post]({{ site.baseurl }}{% post_url 2026-12-19-building-health-data-registry-a-governed-zero-hallucination-mcp-server-for-public-health-data %}). If I were starting another pipeline tomorrow, this contract-first generator is the piece I'd bring over first.

## What this doesn't do

A contract only knows what the publisher actually states. The CDC doesn't declare a key for the *Candida auris* table, and the generated staging model says so in a comment, so nothing there enforces one row per drug, year and place. The contract does check for repeats, but it only warns, because that's an observation about the data and the CDC never promised it. The portal's own data dictionary returned a 404 when the contract was written, so the column meanings come from the CDC's profile page and the data itself, and that's logged in the contract too.

The ELT migration also isn't finished. The goal is to land raw data untouched and push every transformation into staging and dbt where contracts and tests can see it. Right now, some older load code still mutates values on the way in, and a contract can't vouch for data that changed before it arrived. That's tracked in [issue #104](https://github.com/jtouley/health-data-registry/issues/104).

A good contract documents ugly data instead of smoothing it over. In 2021, the *Candida auris* dataset recorded only two tested isolates in Michigan. The pipeline keeps that row, and anyone who asks the server about resistance to the drug fluconazole there that year gets the CDC's published share, 0.5, with a note that it rests on two isolates.

The full project—contracts, generator, and drift workflow—is Apache-2.0 at [health-data-registry](https://github.com/jtouley/health-data-registry).

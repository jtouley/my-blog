---
layout: post
title: "Contracts That Write the Pipeline"
date: 2027-01-12
description: "Generating dbt models, tests, and AI query guardrails from a single ODCS file."
categories: data ai engineering
---

Most data teams maintain the same facts in three places: a contract or doc that describes a column, a dbt model that casts and renames it, and a test file that checks its bounds. Everything stays in sync until the first upstream schema change—then one file gets updated, the other two drift, and nobody notices until a dashboard looks wrong.

When I built health-data-registry—an open-source server that lets clinicians query CDC and public-health datasets—I had 72 messy tables to model and zero interest in hand-writing staging SQL for all of them. More importantly, an LLM querying a warehouse doesn't have the tribal knowledge to spot when a model and a doc disagree; it just guesses.

So I collapsed the contract, the models, and the named tests into a single source. Each dataset gets one ODCS contract, and `make contracts` generates the dbt sources, staging models, intermediate models, and tests directly from it. The pattern isn't specific to healthcare—it's just what happens when you stop treating data contracts as documentation and start treating them as compiler input.

## The three copies

When a contract, a model, and a test are written separately, each one makes a small, locally reasonable choice—and over time those choices stop lining up.

Public-health datasets are full of places where that breaks. Take CDC suppression codes: a small count gets masked with a flag or left blank for privacy, meaning "there were cases here, just too few to publish." The contract documents that flag. Downstream, someone writing the dbt model needs a clean integer column for a chart, so they strip the flag, cast it to null, or coalesce it to zero. The dbt test runs against the model's output and passes. Nothing fails in CI, but "suppressed for privacy" just got quietly rewritten into "zero cases."

An analyst who works with that table every day might catch it because they know the dataset's quirks. An LLM querying the warehouse won't—it sees a clean integer column and confidently reports zero cases for a state or county that actually had them. That's why I wanted every fact written down once, in a file a human reviews in a pull request, with the models and tests generated from it.

## What the contract holds

Each dataset gets an [ODCS](https://bitol-io.github.io/open-data-contract-standard/latest/) v3.2.0 contract. It covers the schema, the units, the missing and suppression codes, and the quality rules. There are 72 of them in the repo today, each next to a catalog entry that declares the dataset's grain and a semantic model that declares its metrics.

Take the CDC's table of antifungal resistance in *Candida auris*. One row is one drug, one year and one place. The contract says so in the schema, and the usage note says what you may not do with it: never add rows across drugs, because one isolate is tested against several, and never add the United States row to the states. A contract entry like that is prose a human wrote from the publisher's codebook, and the generator treats the structured parts of it as instructions.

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
```

The query is the same string. The severity is the same. The test points back to the contract that produced it, and the generated file opens with a comment that says "Do not edit: change the contract and regenerate." The same rule also runs when the server reads a snapshot, through Python instead of dbt, so the build and the read path can't hold different ideas of what "resistant" means.

Total rows work the same way. The contract for that table says the United States row is the one where `state_abbreviation = 'US'`. The generated intermediate model turns that into a column, `coalesce((state_abbreviation = 'US'), false) AS "is_total_row"`, and nothing downstream has to remember which row is the total.

## What gets generated, and what doesn't

The generator is one Python module, and its own docstring is blunt about the scope: nothing in the staging directory is written by hand. For every dataset it writes the raw source declaration, a typed staging model with an enforced dbt model contract, and a schema file with the tests the contract implies: row counts that must match between layers, not-null on required columns, accepted values for flag codes, a fill-rate check on columns the contract doesn't say may be empty, and the quality rules above. For marts it writes the SQL too, renaming and deriving columns as the contract declares.

Staging never drops or deduplicates a row. The business rules the contract states, such as which rows are totals, are added as columns beside the published values.

Two guards stop the generated files from drifting from the contract. Changing a field in the raw source declaration without bumping the contract's version is refused by the generator. And a `--check` mode, which the dbt build, the pre-commit hooks and CI all run, fails if regenerating would change a file in `transform/`. If I edit a contract and forget to regenerate, the build says so.

![Three-step card titled "Change one word in the contract, and the build won't run until the tests are regenerated". Step 1, edit the contract by hand: in contracts/cdc_arln_cauris.odcs.yaml, under the rule resistant_not_above_tested (dimension: consistency), "severity: error" becomes "severity: warn". Step 2, forget to regenerate, and the check refuses: "uv run python -m health_data_registry.transform_gen --check" prints "out of date: transform/models/intermediate/int_cdc_arln_cauris.yml (run make contracts)" and exits 1. Step 3, make contracts rewrites the generated test: in transform/models/intermediate/int_cdc_arln_cauris.yml, the config's "severity: error" becomes "severity: warn", with meta rule resistant_not_above_tested. Footer: real output, December 20, 2026, in a scratch copy of health-data-registry 925fbe2: one edit to the contract, then transform_gen --check (the first step of make transform, the pre-commit hooks and CI), then transform_gen; the edit was not committed anywhere.](https://jtouley.github.io/my-blog/assets/images/hdr-contract-drift.png)

I should be exact about what isn't generated. The dbt unit tests are written by hand, one file per dataset: they feed a few rows through a model and check the typing and the renaming, including a share that must stay a proportion between 0 and 1 and never be rescaled to a percent. The contract defines the expected behavior, but I still write those test fixtures by hand.

## The rule that stops a sum

The semantic model sits next to the contract and carries the part that decides whether a number can be added. Each dimension can be declared non-additive, with a reason. For the *Candida auris* table, the drug dimension says: one isolate is tested against every drug, and the combined rows repeat the single-drug rows.

When someone asks the server for a total across drugs, the query layer reads that declaration and refuses. The message it returns says the counts would be added up across groups that overlap or count different things, and that the user should pick one value or ask to see each on its own row. Instead of relying on a system prompt to tell the LLM to be careful, the query layer enforces the same YAML that sets the test severities. Without explicit grain and aggregation rules in the repo, a model will happily average rates across unequal states.

## The contract against the publisher

A contract describes what a publisher served on the day someone read the codebook. Publishers change layouts without telling anyone. So a scheduled job, running every Friday, checks each contract against the live publisher and asks whether it still serves every field the contract reads. If it doesn't, the job opens an issue, or comments on the one that's open. One catch: a few adapters check the publisher's layout on every read already, so the job skips those, and says so in its output rather than counting them as checked.

A wiki page goes stale quietly; a contract fails a build.

## What the AI sees

The tools clinicians' assistants call build their SQL from these same definitions: the column meanings, the units, the missing codes, the non-additive dimensions. They don't invent a join or a metric. When the semantic model declares that a published share is a proportion read as published, the tool reports it that way and doesn't compute a rate per 100,000 that the data can't support. When an open question in a contract is unresolved, the affected metric declines to answer rather than guess.

I covered the raw storage and guarded SQL layer in [an earlier post]({% post_url 2026-12-19-building-health-data-registry-a-governed-zero-hallucination-mcp-server-for-public-health-data %}). If I were starting another pipeline tomorrow, this contract-first generator is the piece I'd bring over first.

## What this doesn't do

A contract only knows what the publisher's codebook actually states. If the CDC doesn't declare a primary key, the contract can't invent one. In the *Candida auris* table, the generated staging model explicitly comments that no key is declared, so there is no grain test—and the uniqueness check is downgraded to a warning because it's an observation about the data, not a guarantee from the source. Even the portal's own data dictionary returned a 404 when the contract was written, so that's logged as a limitation too.

The ELT migration also isn't finished. The goal is to land raw data untouched and push every transformation into staging and dbt where contracts and tests can see it. Right now, some older load code still mutates values on the way in, and a contract can't vouch for data that changed before it arrived. That's tracked in [issue #104](https://github.com/jtouley/health-data-registry/issues/104).

That's really the point of doing this in the first place: a good contract doesn't smooth over ugly data, it documents it and enforces the boundaries. In 2021, the *Candida auris* dataset recorded only two tested isolates in Michigan. The pipeline doesn't drop the row or hide it—it keeps the number, flags the caveat in the catalog, and forces any downstream query (human or AI) to deal with the data as it actually is.

The full project—contracts, generator, and drift workflow—is Apache-2.0 at [health-data-registry](https://github.com/jtouley/health-data-registry).

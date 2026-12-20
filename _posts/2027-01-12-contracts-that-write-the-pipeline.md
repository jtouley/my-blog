---
layout: post
title: "Contracts That Write the Pipeline"
date: 2027-01-12
description: "How ODCS contracts generate the dbt models, the tests and the SQL an AI is allowed to run."
categories: data ai engineering
---

Most data teams keep the same facts in three places. The data contract says a column is a count of isolates. A dbt model types it as an integer. A test asserts it is never negative. Three files, one fact, and three chances for them to disagree after the next schema change.

In health-data-registry, an open-source server that answers clinicians' questions about CDC and other public-health data, I collapsed the contract, the models and the named tests into one source. Each dataset has one contract, and `make contracts` writes the dbt sources, the staging models, the intermediate models and the named tests from it. The idea has little to do with health data. It matters to anyone who wants an AI to query a warehouse without guessing.

## The three copies

When a contract, a model and a test are written separately, each one makes a small, reasonable choice, and the choices stop lining up. Say the contract allows a column to be empty. The model coalesces it to zero because a dashboard needs a number. The test checks the model, so it passes. Nobody compared the three, and the zero is now a fact about the world that the publisher never stated.

A person can often notice this, because a person knows which column is odd. An AI reading your warehouse can't. Every fact you left undeclared becomes something it has to infer, and it will infer confidently. So I wanted each fact written down once, in a place a reviewer reads in a pull request, with everything else derived from it.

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

I should be exact about what isn't generated. The dbt unit tests are written by hand, one file per dataset: they feed a few rows through a model and check the typing and the renaming, including a share that must stay a proportion between 0 and 1 and never be rescaled to a percent. The contract says what to test; the tests themselves are still hand-written.

## The rule that stops a sum

The semantic model sits next to the contract and carries the part that decides whether a number can be added. Each dimension can be declared non-additive, with a reason. For the *Candida auris* table, the drug dimension says: one isolate is tested against every drug, and the combined rows repeat the single-drug rows.

When someone asks the server for a total across drugs, the query layer reads that declaration and refuses. The message it returns says the counts would be added up across groups that overlap or count different things, and that the user should pick one value or ask to see each on its own row. The refusal doesn't come from a prompt telling the model to be careful. It comes from the same YAML that sets the test severities.

That is the reason the grain and the aggregation rule live in a file. A model that can't see what a row means will happily average rates across unequal states.

## The contract against the publisher

A contract describes what a publisher served on the day someone read the codebook. Publishers change layouts without telling anyone. So a scheduled job, running every Friday, checks each contract against the live publisher and asks whether it still serves every field the contract reads. If it doesn't, the job opens an issue, or comments on the one that's open. One catch: a few adapters check the publisher's layout on every read already, so the job skips those, and says so in its output rather than counting them as checked.

That job is the difference between a contract and a wiki page. The wiki page goes stale quietly. The contract fails a build.

## What the AI sees

The tools clinicians' assistants call build their SQL from these same definitions: the column meanings, the units, the missing codes, the non-additive dimensions. They don't invent a join or a metric. When the semantic model declares that a published share is a proportion read as published, the tool reports it that way and doesn't compute a rate per 100,000 that the data can't support. When an open question in a contract is unresolved, the affected metric declines to answer rather than guess.

I wrote about the rest of the system, the raw storage and the guarded SQL, in [an earlier post]({% post_url 2026-12-19-building-health-data-registry-a-governed-zero-hallucination-mcp-server-for-public-health-data %}). This one is about the part I'd copy first if I were starting a different pipeline: write each fact down once, and make everything else a derivation of it.

## What this doesn't do

The contract knows only what the publisher's codebook says. If CDC doesn't state a key, the contract can't promise one. For the *Candida auris* table, its staging model carries a comment that the contract declares no key, so no test checks the grain, and the uniqueness rule is a warning, not an error, because it records something observed in the data that the publisher never stated. The contract also says the portal's own data dictionary was returning a 404 on the date the contract was written, and the contract records that as a limitation.

The move to ELT isn't finished. The proposal is that raw data is stored as sent and every change to a value happens in staging and the dbt models, where a contract and a test can see it. Until that lands, older load code still changes some values on the way in, and a contract can't vouch for a value that was changed before it saw it. That's tracked in [issue #104](https://github.com/jtouley/health-data-registry/issues/104), and it's open.

The project is [health-data-registry](https://github.com/jtouley/health-data-registry), Apache-2.0, and the contracts, the generator and the drift workflow are all in the repository. The *Candida auris* table has 1,250 rows, from 2016 through 2024, and in Michigan in 2021 the network tested two isolates. The table keeps that row, and the catalog entry tells readers to take a share built on two isolates with care.

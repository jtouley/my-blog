---
layout: post
title: "Two Reports, One Week, and a Build That Won't Guess"
date: 2027-03-02
description: "Declare what your data means in a standard contract and covenant writes the SQL and tests from it. Shown on two reports that tie: it refuses until you say which one wins, then publishes that row whole."
categories: data ai engineering
theme: data-contracts
image: https://jtouley.github.io/my-blog/assets/images/covenant-tie-refused.png
---

Say one county sends two reports for week 12. One says 120 cases and calls the number provisional, the other says 125 and calls it revised, and you want a single row for the latest week. I made these numbers up, and it takes very little DuckDB to get them wrong:

```sql
create table reports as
from (values ('county-a', 12, 120, 'provisional'),
             ('county-a', 12, 125, 'revised'))
  t(area, week, cases, note);

create table newest as
select area, week, max(cases) as cases, min(note) as note
from reports group by area, week;
```

The answer is 125 cases, provisional, which nobody reported: the query took the count from one report and the note from the other. I then asked the result the usual questions, whether any week appears twice, whether a count is missing or negative and whether the note is one of the two allowed words, and got zero problems for each.

The query did what I asked of it. I never told it that a count and its note belong together, or which report beats which, and those are facts about the data that I'd rather write down once than remember in every query. I've been building a library called [covenant](https://github.com/jtouley/covenant) around that, and this is the sentence I want it to live up to:

> A standards-first, contract-driven data compiler that derives transformations, validation and serving behavior from declared data semantics, with independent verification of the results.

In plain words, you describe your data in a file that follows an open standard, and a program writes the code that builds the tables, checks them and decides whether readers get them. Then something that didn't write that code looks at what came out. The release you can install today, which is pre-alpha, does the building, checking and publishing. The independent look is decided and not built.

## The contract is a standard file

A data contract says what a table's columns are, what types they have, what rules they follow and what one row stands for. covenant reads contracts written in the [Open Data Contract Standard](https://bitol-io.github.io/open-data-contract-standard/latest/), which is YAML, so the description of your data isn't locked inside the tool that runs it. Here is one column from the contract for my invented reports:

```yaml
- name: cases
  physicalType: BIGINT
  logicalType: integer
  required: true
  logicalTypeOptions: {minimum: 0}
```

Generating from a description isn't new. dbt's [MetricFlow](https://docs.getdbt.com/docs/build/about-metricflow) writes the SQL for metrics you've defined in YAML, and the [Data Contract CLI](https://github.com/datacontract/datacontract-cli) turns an ODCS contract into dbt tests and runs them. covenant goes from the contract to the tables as well as the tests. I've written before about [contracts that generate a pipeline]({{ site.baseurl }}{% post_url 2027-01-12-contracts-that-write-the-pipeline %}), and I'd generate every line of the SQL if I could.

## Ask for the latest whole row, and a tie stops the build

The first thing derived is the transformation, the SQL that turns what arrived into the table people read. For "one row per county, the latest one, kept whole", covenant has a word you type into the contract, `latest`. It is covenant's own addition, in the slot the standard leaves for a tool's properties:

```yaml
- {property: latest, value: {key: [area], order: [week desc]}}
```

I gave it the same two reports. It wrote the SQL and a test that there is one row per county, and the build stopped on that test:

![Card titled "Two reports tie for week 12, and covenant won't pick one". The contract line asks for latest, with area as the key and week, descending, as the order. The file: county-a, week 12, 120 cases, provisional; county-a, week 12, 125 cases, revised. The build's output: "Refused: nothing is served yet. newest_row.unique_key: One row per "area". More of one key are rows that tie in the order of latest, and differ. 1 breaks this." Footer: invented data, covenant v0.6.0 (commit 0d1b9a4), a first build, run January 2, 2027; the rest of the output is cut.](https://jtouley.github.io/my-blog/assets/images/covenant-tie-refused.png)

Refusing is the right answer here. You and I can guess that a revised number replaces a provisional one, but nothing I had declared said so. The order named the week, both reports are for the same week, and any row the program picked would have been its own opinion presented as the publisher's. The [documentation](https://github.com/jtouley/covenant/blob/v0.6.0/docs/models.md) puts it as "covenant doesn't pick one."

So I declared it, by adding the notes to the order from best to worst:

```yaml
- {property: latest, value: {key: [area],
    order: [week desc, {column: note, ranking: [revised, provisional]}]}}
```

The SQL covenant generated now ends like this:

```sql
qualify
    rank() over (
        partition by src."area"
        order by
            src."week" desc, case when src."note" = 'revised' then 1 when src."note" = 'provisional' then 2 else 3 end asc
    ) = 1
```

It built, and the table holds county-a, week 12, 125 cases, revised, the row the publisher sent, with nothing mixed into it. The refusal comes back if the precedence doesn't settle things: I tried two reports both marked revised, with different counts, and that build stopped too.

The guarantee belongs to `latest`. covenant also lets you ask for columns one at a time with `last`, and there a tie takes the greatest value of each column, so a published row can mix two reports. The documentation says that as well, and a [decision I merged on January 2](https://github.com/jtouley/covenant/blob/main/docs/decisions/0007-typed-operations.md) says that where a choice like this matters, covenant has to be told or refuse, which `last` doesn't do yet.

## A declared rule becomes the check, and the check decides what's served

Validation comes from the same file. `required: true` and `minimum: 0` on that column became two tests, one that the count is never empty and one that it's never below zero, and I didn't write either. Serving follows from them. covenant builds into a new database file and moves readers to it only if no rule marked as an error fails, so when I sent a count of -4 after the good build, the good build stayed in front of readers:

![Card titled "A negative count stops the build, and readers keep the last good table". The new file: county-a, week 12, -4 cases, revised. The build's output: "Refused: build-cc80… is still served. reports.between_cases: Every cases is at least 0. 1 breaks this." What readers still get: county-a, week 12, 125 cases, revised. Footer: invented data, covenant v0.6.0 (commit 0d1b9a4), run January 2, 2027; the build id is shortened and the rest cut.](https://jtouley.github.io/my-blog/assets/images/covenant-refused-minimum.png)

The contract can only give you what logically follows from it. A lower bound is enough to write a check. Knowing that a column holds a rate tells you neither what it was divided by nor whether it's per hundred or per 100,000, and the same January decision says those facts have to be declared before anything is calculated from them.

## Something that didn't write the SQL has to look

Every test so far came from the same contract as the SQL it was testing, so a mistake in how covenant reads the contract can land in both. The last part of the sentence is there for that, and it is the part covenant doesn't have. The idea is to compare what was published with what arrived, using code the generator had no hand in, and for a table like this one you can write it yourself in a line of DuckDB:

```sql
from newest except from reports;
```

Run against the table from the top of this post, it returns county-a, week 12, 125, provisional, the row nobody reported. Run against the table covenant built with the declared precedence, it returns no rows. `except` also treats two empty values as the same, where an anti join written with `using` would report a row with an empty note even though it was sent that way.

In a one-off experiment, which isn't part of covenant yet, one AI agent planted 14 mistakes inside covenant and wrote a comparison with the source that didn't use covenant's SQL builder. The build's own checks caught none of the mistakes, and the comparison caught all of them. That is less impressive than it sounds, because one agent wrote both the mistakes and the comparison, so the test wasn't blind, and covenant's own test suite wasn't run against them.

Wrong declarations also got past everything, the comparison included. Comparing with the source can't know you declared the wrong thing, so for that you need an expected answer written by hand, a few input rows and the row they should produce. A second person writing it helps less than you'd hope: when [Knight and Leveson](https://doi.org/10.1109/TSE.1986.6312924) had 27 versions of one program written independently from one specification, the versions failed together substantially more often than expected.

## What works today

| Part | Today |
| --- | --- |
| Tables and tests from a contract | Works |
| A failing build isn't served | Works |
| A tie between whole rows stops, or follows your ranking | Works |
| A tie between single columns stops | Decided |
| Comparing results with the source | Decided |

"Works" means it is in the release you can install, and "decided" means it is written down in the repository as a decision with no code behind it. Where a contract can't say something, covenant takes your SQL.

You don't need covenant to run the comparison. Take a table of yours that keeps one row out of many, the latest order or the current address, select the columns you copy through from it, and put `except` and the same columns from the source after that. Whatever comes back is a row nobody sent you.

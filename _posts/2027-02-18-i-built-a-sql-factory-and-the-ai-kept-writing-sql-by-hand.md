---
layout: post
title: "My AI Wrote SQL by Hand Wherever the Generator Stopped"
date: 2027-02-18
description: "I generate SQL from data contracts, and the AI that helps me build it still wrote 80 of 107 models by hand in one project. A new definition of config and a bigger generator took that to 1 of 389."
categories: data ai engineering
theme: data-contracts
image: https://jtouley.github.io/my-blog/assets/images/sql-factory-old-row.png
---

I set up my data projects so that I wouldn't have to hand-write their SQL. Each table gets a contract, a file that says what its columns mean and what has to be true of them, and [a generator writes the SQL from that]({{ site.baseurl }}{% post_url 2027-01-12-contracts-that-write-the-pipeline %}). A rule is supposed to go in one place and be rewritten into every query that needs it.

One of those projects is [coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker), [a weekly catalog of what US specialty coffee roasters sell online]({{ site.baseurl }}{% post_url 2027-01-19-the-rewrite-you-dont-ship %}). The day after Christmas, 80 of its 107 dbt models, each one a SQL file that builds a table, had been written by hand, which here means no generator wrote them. By New Year's it was 1 of 389. I build all of this with Claude, and the AI had worked on the generator, so how was it deciding what to write around it?

## Was it all driven by config?

Late on Christmas night I asked whether the SQL was driven by configuration. "Partly," said the AI. "The plumbing is generated and the business rules are handwritten."

You can count how much of it was handwritten. My generators put a "do not edit" line at the top of every file they write, so a model without that line is handwritten. Here it is for coffee and for three other projects of mine:

```bash
git ls-files '*models/*.sql' | xargs grep -Li 'do not edit' | wc -l
```

| Handwritten models | December 26 | January 1 |
| --- | --- | --- |
| coffee-data-tracker | 80 of 107 | 1 of 389 |
| [wine-registry](https://github.com/jtouley/wine-registry) | 51 of 64 | 51 of 64 |
| [health-data-registry](https://github.com/jtouley/health-data-registry) | 15 of 653 | 15 of 717 |
| [QuantFlux](https://github.com/jtouley/QuantFlux) | 0 of 55 | 0 of 62 |

Coffee had its own small generator, and it only wrote the first two layers of tables, base and staging. Its total jumped from 107 models to 389 partly because a model is now allowed only one step.

Before blaming the AI for all of it, I should show you the door I left open. On Christmas Day I had moved wine onto [covenant](https://github.com/jtouley/covenant), [a library I started on Christmas Eve]({{ site.baseurl }}{% post_url 2027-02-16-id-already-built-the-part-of-ducklake-i-needed %}) that turns a contract into the SQL, the tests and the decision to publish, so all my projects follow the same rules. covenant [by default refuses a handwritten model that has no contract](https://github.com/jtouley/covenant/blob/v0.6.0/src/covenant/project.py#L626), and QuantFlux keeps that default. Wine's configuration turns it off:

```yaml
handwritten: allow
```

It went in with the move, since wine has handwritten models with no contract, and the check refuses those. I hadn't asked for that. I'd assumed we were building everything from configuration, because that's the design I'd described the whole way through the spec and the build. But I guess I was never explicit that I wanted as much of it in config as could exist. An AI reads `allow` as permission, which is what it is. In a scratch copy, `refuse` stopped only 30 of wine's 51 models, and the other 21 got through because each has a contract describing the finished table, whoever wrote the SQL underneath.

That late-night exchange was about coffee, which the AI was then moving onto covenant, bringing over only the simple handwritten models a contract could already describe. So I asked the AI for its definition of SQL a contract could have generated. "covenant's current limits decided what counted as config." If the generator could already write a model, it was configuration, and if it couldn't, it was a business rule, to be written by hand. By that logic the generator never needs to learn anything.

Prompting is funny like that, because even when I argued for the custom DSL we've since built, a small language for describing tables so nobody has to write the SQL, the AI argued vehemently that it wasn't needed.

## The same limit decided how tables got built

That night we also argued about rebuilding. My projects threw every table away and built it again from the raw files on each run, and the alternative is an incremental build, which keeps the last table and works out only the rows that changed. The AI had only looked up past build times before telling me "incremental models would gain little now." Coffee's conventions page ruled them out, and covenant could then make a view or a table and nothing else, so again the tools' limits stood in for what the project needed.

So I asked for a test on real data, and the reply was "My argument for full rebuilds was wrong." That test used coffee data I don't publish, so I ran it again for this post on my [public copies of CDC data](https://huggingface.co/datasets/jtouley/health-data-registry), and the answer was less tidy.

There are two ways to find the changed rows. The usual one takes whatever is dated later than the newest row you already have:

```sql
{% raw %}{% if is_incremental() %}
where week_end > (select max(week_end) from {{ this }})
{% endif %}{% endraw %}
```

The other compares the new file with the old one, matching rows on the columns that identify them (the key), and works out the ones that are new or different. These are medians of nine runs, and a row is wrong if it doesn't match a full rebuild:

| CDC table | Full rebuild | Newest rows only | By key |
| --- | --- | --- | --- |
| Weekly disease counts: 2,100,840 rows, no old ones changed | 2.41 s | 0.10 s, 0 wrong | 0.56 s, 0 wrong |
| Hospital stays: 128,148 rows, 2,968 old ones changed | 0.20 s | 0.03 s, 2,992 wrong | 0.16 s, 0 wrong |
| ER visits: 705,653 rows, 363,384 old ones changed | 0.64 s | 0.05 s, 363,384 wrong | 1.19 s, 0 wrong |

The hospital figure of 2,992 includes 24 rows that CDC had removed and the date filter kept. The rest are old rows that CDC changed after the fact, and there can be a lot of them. One new week of emergency-room data changed more than half of the rows that were already there, going back to October 2022, and the date filter never goes back for them:

![Card titled "The usual shortcut loads the new week and keeps a flu number CDC has since changed". Real output for the United States, week ending December 17, 2022, flu's smoothed share of emergency visits. Full rebuild: 5.69. Newest rows only: 2.02. Compared on the key: 5.69. A solid bar says 363,384 of 702,460 old rows left wrong. Footer: run December 26, 2026, on DuckDB 2.0.1 with health-data-registry's generated SQL at commit e441c21; CDC data from the public dataset jtouley/health-data-registry, releases 2026-12-23 and 2026-12-24.](https://jtouley.github.io/my-blog/assets/images/sql-factory-old-row.png)

[dbt's own guide](https://docs.getdbt.com/best-practices/materializations/4-incremental-models) calls the full rebuild "the easiest and most accurate option" and suggests reloading the last few days to catch late arrivals, but on the ER table even reloading the last two years would leave 183,223 rows wrong. dbt's caution was earned, and on that table the full rebuild even beat the careful one by half a second. On the weekly counts, where no old rows changed, comparing took about a quarter of the time. Whether an incremental build pays off depends on how many old rows change between versions, and you can go and count that.

## Say what the table is and leave out how

The definition we replaced the old one with ignores the tool. A table is [configuration](https://github.com/jtouley/covenant/blob/v0.6.0/docs/sql.md) if you can say what it is without saying how to work it out: what one row is, which tables it comes from, which rows stay, which row wins, and what each column holds. SQL by hand is for a real algorithm, and then only for that one step.

Here is one of coffee's 80. Claude judges whether each product a roaster sells is coffee, and this file picked the latest verdict per product:

```sql
{% raw %}
select input_hash, label, model
from {{ ref('base_verdicts') }}
where model = '{{ var("verdict_model") }}' and definition = '{{ var("verdict_definition") }}'
qualify row_number() over (partition by input_hash order by decided_at desc, label = 'coffee' desc, label) = 1
{% endraw %}
```

The `label = 'coffee' desc` looks like judgment: when two verdicts land in the same second, coffee wins, so a tie never removes a product. The labels are coffee, not_coffee and unsure, though, and coffee already sorts first alphabetically. The whole thing is a filter and a "which row wins," and that is how the contract says it now, shown here cut down:

```yaml
- {property: source, value: verdicts}
- property: filter
  value: model = $verdict_model and definition = $verdict_definition
- property: latest
  value:
    key: [input_hash]
    order: [decided_at desc, label, model, definition]
```

This did take a bigger DSL. covenant had to learn more, including the `$setting` in that filter, rules that call Python, and incremental builds that compare inputs and never trust a date. Coffee uses that last one on four tables, and a build can be told to rebuild everything and fail unless the tables come out the same.

## From eighty handwritten files to one

Coffee moved on December 30. On a copy of the real data, every published table kept its rows, and five market prices went up by a cent from rounding. The one model still written by hand decides which weeks of a roaster's history count, holding out a week where the catalog suddenly looks cut short. It judges each week against the weeks counted before it, which takes a recursive query. The configuration records why:

```yaml
exceptions:
  - {kind: by_hand, model: int_run_walk, what: recursive,
     reason: whether a week counts depends on the weeks counted before it}
```

The move also dealt with rules that had been written more than once. One handwritten copy of a rule can be fine, and the trouble starts with the second. Coffee had a file of shared rules that said the definitions were "written once," including which coffees are in the current catalog: a store lists the coffee, and it isn't in the store's archive of old products. The website wrote that condition out again, and so did the weekly health check, except that the health check's copy had lost the part about the archive. Each one looked fine by itself.

Now the condition is defined once, in that shared file, written onto each coffee as a column, and the others read the column. To test that, I put a second copy, by hand, into one report model in a scratch clone and ran covenant's SQL check, which said, in part:

```text
FAIL repeated_rule: `is_listed and catalog_status <> 'archived'` stands in macro is_current
(dbt/macros/catalog_rules.sql:11), rpt_current_coffees (dbt/models/reports/rpt_current_coffees.sql:4). …
WARN by_hand: dbt/models/reports/rpt_current_coffees.sql is written by hand: …
```

## What one file doesn't tell you

Look at the WARN line in that output. The copy fails, but writing a file by hand only warns, and coffee's settings still say `allow`. In a scratch copy, switching coffee's main project to `refuse` rejected two handwritten YAML files of unit tests and none of its SQL. The check can't see rules written in Python either, so it would have missed the health check's bad copy. My count also leaves out a few handwritten macros and seven tables that run coffee's own Python.

The new definition and the bigger DSL arrived together, so I can't tell you how much of the drop belongs to each. I haven't measured whether contracts produce fewer wrong numbers than careful SQL, so this is an opinion: I think a rule in one place is worth the trouble of forcing it there.

What I'd take to your own repository is one question about each handwritten file: is this here because it's an algorithm, or because the generator can't write it yet? The second answer is a feature request. Wine is still on an older covenant with its 51 files, and its setting still says `allow`.

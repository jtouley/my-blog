---
layout: post
title: "I Built a SQL Factory and the AI Kept Writing SQL by Hand"
date: 2027-02-18
description: "My data projects generate their SQL from contracts. The AI that works on them still left 146 models handwritten. Here's how I counted them, what I tested, and what to ask yours."
categories: data ai engineering
theme: data-contracts
image: https://jtouley.github.io/my-blog/assets/images/sql-factory-old-row.png
---

"Partly," said the AI. "The plumbing is generated and the business rules are handwritten."

Late on December 25, 2026, I had asked it whether the SQL in my data projects was driven by configuration, which was the whole idea. I set those projects up so that each table gets a contract, a file that says what the columns mean and what has to be true of them, and [a generator writes the SQL from that]({{ site.baseurl }}{% post_url 2027-01-12-contracts-that-write-the-pipeline %}). A rule goes in one place. When it changes, you change the contract and the queries that depend on it get rewritten for you.

I build all of this with Claude, so the AI knew about the factory. It had worked on the factory. "Partly" turned out to cover 146 tables' worth of handwritten SQL and some settings of mine that took the AI's side. Earlier that night it had also argued against building tables incrementally, without trying it, and it took that back once I asked for a test. If you have an AI working in a repository with rules, you probably have a version of this too, and it takes about a minute to look.

## Count the files the generator didn't write

My generators put a "do not edit" line at the top of every file they write. So the rule for counting is simple: a dbt model, meaning one SQL file that builds one table, is handwritten if it doesn't have that line.

| Project | Handwritten | All models |
| --- | --- | --- |
| [coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker) | 80 | 107 |
| [wine-registry](https://github.com/jtouley/wine-registry) | 51 | 64 |
| [health-data-registry](https://github.com/jtouley/health-data-registry) | 15 | 653 |
| [QuantFlux](https://github.com/jtouley/QuantFlux) | 0 | 55 |

That's 146 of 879 on December 26, or about 6,300 lines once you leave out blanks and comments. All 879 files first arrived in a commit that credits Claude as a co-author. The credit doesn't say who typed which line, but nobody can claim the AI wasn't in the room.

It does have an alibi for coffee. All 80 of those models are older than the coffee project's generator, which showed up on December 10 and only writes the first layers of tables. The wine project has no such excuse. Its generator was there first, and all 51 came later.

Then on December 25 I moved wine onto [covenant](https://github.com/jtouley/covenant), a library I'd started the night before to hold all my projects to the same rules. The move went in at 11:45 in the morning, with 47 handwritten models. By 9:14 that night the project had four new models, and all four were handwritten.

## My own settings let it through

Before blaming the AI for all of it, I should show you the door I left open. covenant has a setting for handwritten SQL, and [the default is `refuse`](https://github.com/jtouley/covenant/blob/d4897b5043159465d10fc558c8db0dd3312754fe/src/covenant/project.py#L243). QuantFlux keeps the default and has zero handwritten models. Here's [the line in wine's configuration](https://github.com/jtouley/wine-registry/blob/ea5851ad180e817bf0832cf7ddcbbb3ef808501e/covenant.yaml#L15):

```yaml
handwritten: allow
```

It went in with the move, since a project with that much handwritten SQL can't pass a check that refuses it. That's a reasonable way to get through a migration. It's also a pass with no expiration date.

I hadn't asked for it. I'd assumed we were building everything from configuration, because that's the design I'd described the whole way through the spec and the build. But I guess I was never explicit that I wanted as much of it in config as could exist.

Prompting is funny like that, because even when I argued for the custom DSL we're now building, a small language for describing tables so nobody has to write the SQL, the agent argued vehemently that it wasn't needed. On December 26 its plan for finishing sooner was to "stop growing the language" and leave whatever didn't fit in handwritten SQL, with a reason attached. No test settled that one. I asked whether finishing the language first would get us there quicker, and it told me that was "what I should have done."

Changing wine's `allow` to `refuse` would only do part of the job. I tried it in a scratch copy, and the check stopped 30 of the 51 models. The other 21 got through, two of December 25's four among them, because each has a contract describing the finished table. covenant accepts that even when the SQL underneath was written by hand.

The word I'd search for in your own repository is whatever yours uses for `allow`: an ignore list, a skipped check, a baseline file. An AI reads those as permission, which is what they are.

## "Written once" was written three times

Writing SQL by hand is perfectly fine. What goes wrong is the second copy. The coffee project has a file of shared rules whose opening comment says it holds the catalog's definitions, "written once". One of them says which coffees are in the current catalog: a store lists the coffee, and it isn't in the store's archive of old products. The website and the project's weekly health check add one more condition, to leave out wholesale. Here's the same idea in [the shared file](https://github.com/jtouley/coffee-data-tracker/blob/a1f43f1279800eb96a866638da31c4d4ef6e9ca3/dbt/macros/catalog_rules.sql), [the website](https://github.com/jtouley/coffee-data-tracker/blob/a1f43f1279800eb96a866638da31c4d4ef6e9ca3/src/coffeedata/site.py#L92) and [the health check](https://github.com/jtouley/coffee-data-tracker/blob/a1f43f1279800eb96a866638da31c4d4ef6e9ca3/src/coffeedata/prod_health.py#L164-L166):

```sql
-- shared file, "written once"
is_listed
and catalog_status <> 'archived'

-- website
is_listed
and catalog_status <> 'archived'
and not is_wholesale

-- health check, "as the site counts them"
is_listed
and not coalesce(is_wholesale, false)
```

The third one is missing the archive condition. (The `coalesce` makes no difference, since that column is never blank.) Its own comment says it counts coffees the way the site does, and the site had the condition on the day that comment was written. No published number came from it, only the project's opinion of its own health. But each copy looks fine by itself, which is why reading one file at a time won't find this.

Generated SQL repeats itself as well. In the health project, 86 generated models each carry their own copy of the code that matches a place name to a place. That's a smaller problem, because the code that writes them lives in one place, but nobody would call it tidy.

## The other argument was one I could test

The argument from earlier that night was about rebuilding, and there too the AI was defending what the project already did. My projects throw every table away and build it again from the raw files on each run. The alternative is an incremental build, which keeps the last table and works out only the rows that changed. The AI had looked up how long past builds took, hadn't tried the alternative, and told me "incremental models would gain little now."

Once again it had paperwork. The coffee project's [conventions page](https://github.com/jtouley/coffee-data-tracker/blob/a1f43f1279800eb96a866638da31c4d4ef6e9ca3/docs/dbt/CONVENTION.md#9-materializations) rules out incremental models, because the result would depend on whatever the last run left behind. That page also arrived in a commit co-authored by Claude. covenant's released versions know two ways to build a model, [`view` and `table`](https://github.com/jtouley/covenant/blob/d4897b5043159465d10fc558c8db0dd3312754fe/src/covenant/project.py#L21), so the option wasn't even on the menu. The same page has a rule for code that makes a judgment call, "Heuristics are measured, not argued." The ban on incremental builds had only been argued.

So I asked for a test on real data. About 14 minutes later I had the results, along with this: "My argument for full rebuilds was wrong."

That test ran on coffee data I don't publish, so I can't show it to you. For this post I ran the comparison again on tables anyone can download, my [public copies of CDC data](https://huggingface.co/datasets/jtouley/health-data-registry), which keep each version as it was on the day. The SQL is what the health project generates for those tables.

## The rule against incremental builds had a point

There are two common ways to find the rows that changed. The usual one looks at dates and takes whatever is newer than the newest row you have:

```sql
{% raw %}{% if is_incremental() %}
where week_end > (select max(week_end) from {{ this }})
{% endif %}{% endraw %}
```

The other compares the new file with the old one, matching rows on the columns that identify them, and works out only the ones that are new or different. I call that one "by key" below. I timed both against a full rebuild, nine runs each. The times are medians, and a row is wrong if it doesn't match the full rebuild:

| CDC table | Full rebuild | Newest rows only | By key |
| --- | --- | --- | --- |
| Weekly disease counts: 2,100,840 rows, no old ones changed | 2.41 s | 0.10 s, 0 wrong | 0.56 s, 0 wrong |
| Hospital stays: 128,148 rows, 2,968 old ones changed | 0.20 s | 0.03 s, 2,992 wrong | 0.16 s, 0 wrong |
| ER visits: 705,653 rows, 363,384 old ones changed | 0.64 s | 0.05 s, 363,384 wrong | 1.19 s, 0 wrong |

The date filter was the fastest every time, and on two of the three tables it was also wrong. The 2,992 includes 24 rows that CDC had removed and the filter kept. I left one column out of the count for emergency visits, because CDC stamps its publishing date there and that would make every row a changed one.

Even so, one new week of emergency-visit data changed more than half of the rows already there, going back to October 2022. This is one of them:

![Card titled "The usual shortcut loads the new week and keeps a flu number CDC has since changed". Real output for the United States, week ending December 17, 2022, flu's smoothed share of emergency visits. Full rebuild: 5.69. Newest rows only: 2.02. Compared on the key: 5.69. A solid bar says 363,384 of 702,460 old rows left wrong. Footer: run December 26, 2026, on DuckDB 2.0.1 with health-data-registry's generated SQL at commit e441c21; CDC data from the public dataset jtouley/health-data-registry, releases 2026-12-23 and 2026-12-24.](https://jtouley.github.io/my-blog/assets/images/sql-factory-old-row.png)

dbt's own guide knows about this. It calls the full rebuild ["the easiest and most accurate option"](https://docs.getdbt.com/best-practices/materializations/4-incremental-models) and suggests also reloading the last few days to catch late arrivals. On the ER table, reloading the last two years would still leave 183,223 rows wrong.

So the rule is right about incremental builds done the usual way. On that last table the AI was right too, because the full rebuild beat the careful method by half a second. Its argument fails on the first table, where no old rows changed and comparing took about a quarter of the time. The answer depends on how many old rows change between versions, which is a number you can go and get. For the coffee project, getting it is what changed the AI's mind.

All three tables build in under three seconds, so saving time here isn't worth the extra machinery. If yours takes twenty minutes, run the same test.

## Ask what would make it config

Back to the 146. The AI and I clearly had different ideas of which handwritten SQL a contract could have generated, so I asked it for a definition. Its answer was the most useful thing it said all night: "covenant's current limits decided what counted as config." If the generator could already write a model, the model was configuration. If it couldn't, the model was a business rule, and business rules get written by hand. By that logic the generator never needs to learn anything.

[The test we ended up with](https://github.com/jtouley/covenant/blob/2587291652132d3d2e86d689fa512a1aad1b3d8d/docs/sql.md) ignores the tool. A table is configuration if you can say what it is without saying how to compute it: what one row stands for, which tables it comes from, which rows stay, and whether each column is taken as is, renamed, mapped, counted or summed. Handwriting is for what's left, a real algorithm, and the file has to be listed with a reason:

```yaml
exceptions:
  - kind: by_hand
    model: int_order_tree
    what: recursive
    reason: an order can be split any number of times
```

None of that was merged by December 28. The check that reads the list is in a draft, along with incremental builds that compare rows, and so far a missing reason is only a warning there. Even with that code, covenant could take over only about ten of coffee's handwritten models and ten of wine's, so the generator has plenty of homework.

The same check looks for repeated rules, and covenant's own generated SQL didn't pass it at first. That SQL has been rewritten since, with one exception: the model that keeps a table's history may stack more queries than the check allows. The check also can't see rules written in Python, which is where the coffee project's health check is missing its condition.

I also can't tell you that contracts produce fewer wrong numbers than careful SQL does. I haven't measured it, so this is an opinion: I think a rule in one place is worth the trouble of forcing it there.

## Four questions for an AI that says it's fine

If your generator marks its files, this counts the ones it didn't write. Change the phrase to whatever yours leaves behind:

```bash
git ls-files '*models/*.sql' | xargs grep -Li 'do not edit' | wc -l
```

Then pick one of those files and ask:

1. **What did you measure, and on which data?** "Would gain little" is a prediction until there's a run behind it.
2. **How many old rows changed between the last two versions?** That settles most arguments about incremental builds, in either direction.
3. **Is this handwritten because it's an algorithm, or because the generator can't write it yet?** The second answer is a feature request.
4. **Where else is this rule written?** Ask for file names, then read the copies side by side.

On December 28 the command printed 51 in wine-registry, and the setting still said `allow`. Until the check can catch all of them, question 3 has to be asked one file at a time, and the four from December 25 are a good place to start.

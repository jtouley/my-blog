---
layout: post
title: "I'd Never Used DuckLake. I'd Already Built the Part I Needed."
date: 2027-02-16
description: "A month after I saved a CDC table, one hospitalization rate in it was more than 50 percent higher. What does it take for a table to remember what it used to say?"
categories: data ai engineering
theme: pipelines-and-storage
image: https://jtouley.github.io/my-blog/assets/images/ducklake-change-list.png
---

Say you're writing about flu season. You look up how many people COVID, flu and RSV put in the hospital in one week of mid-November, and the CDC's table says 3.5 out of every 100,000, counting all ages and all the areas it tracks. You publish that. A month later the same line of the same table says 5.4, so the week you described was more than 50 percent worse than you told people.

Nobody made a mistake. Hospitals report late, and the CDC [updates its earlier rates](https://www.cdc.gov/resp-net/dashboard/index.html) as the reports come in. But I [republish](https://github.com/jtouley/health-data-registry) that table, and if you got your number from my copy, quietly swapping in a newer file isn't good enough. You'd want to know that your number changed, and what else changed with it.

So I ran the November copy and the December copy through two quite different ways of giving a table a history. One is [covenant](https://github.com/jtouley/covenant), my own pre-alpha tool for building DuckDB tables out of files. The other is [DuckLake](https://ducklake.select/), the table format from the team behind DuckDB, which I had never used before. They produced the same list of changed rows, with the old and new hospitalization rate side by side, but they get there from opposite ends, and DuckLake only gets there if you write to it a particular way.

## Keep the old number when the new one arrives

The obvious thing to do with a new file is to overwrite the old one, which throws away the number you quoted and leaves a moment where somebody can open a table that's half written. So keep both. In covenant each build is a complete DuckDB file that never gets edited, in a folder named by a hash of everything that went into it, and one tiny text file says which build is current:

```text
lake/builds/
  LATEST                      build-118f034b
  build-118f034b/warehouse.duckdb   <- November's rates
  build-1a5259e1/warehouse.duckdb   <- December's rates
```

A reader opens `LATEST`, gets a name and opens that file. Publishing means [writing the new name to a temporary file and renaming it](https://github.com/jtouley/covenant/blob/v0.5.0/src/covenant/build/release.py#L678-L689) over the old one, in a single step, so you get the old build or the new one and nothing in between. That's a lot to get out of a file rename, and it works because only one build runs at a time, which leaves nothing to referee.

It also means the December file can sit there, finished, while everyone is still reading November's, and you can compare the two before anyone sees it. This update changed 2,968 existing rows, enough that covenant [held the build](https://github.com/jtouley/covenant/blob/v0.5.0/docs/builds.md#what-covenant-build-promises) for a person to look at first.

Looking means pairing rows up, and this table has no ID column to do it with. A row is whatever 11 of its columns say it is (network, season, week, age, state and so on), and some rows leave one of those blank, so a plain `=` join would silently skip them. covenant [matches on the key](https://github.com/jtouley/covenant/blob/v0.5.0/docs/builds.md#which-rows-moved) written in the table's data contract:

```sh
covenant diff build-118f034b build-1a5259e1 \
  --rows marts.fct_respnet --out moved.parquet
```

Out came 24 rows removed, 1,464 added and 2,968 changed, and among the changed ones was that mid-November week, with the rate you quoted next to the one that replaced it. The build itself never had to keep track of any of that. It can start from nothing every time, since the list is worked out from two finished files.

## Keeping only what changed takes a database

The catch is that December's changes arrived inside a whole new copy of everything, including all the rows that hadn't moved. At this size the cost hardly matters, but on a big table that changes a little at a time it would, and the natural answer is to keep the old files and add only what's different. Now a folder and a pointer aren't enough, because something has to remember which pieces of which files made up the table back in November.

DuckLake hands that job to a SQL database, which it calls the catalog. The data sits in Parquet files that are never modified, and the catalog records which tables exist, which files belong to them and for which snapshots each one counts. [Its authors' argument](https://ducklake.select/manifesto/) is that lakehouses ended up needing a database anyway to track the current version, so the database might as well do all the bookkeeping.

With that in place, publishing is an ordinary database transaction. [Asking for the table as it was](https://ducklake.select/docs/stable/duckdb/usage/time_travel) means asking the catalog which files counted then. Deleting a row leaves its file alone and records the deletion separately, so old and new versions go on sharing it. And because each commit knows what it added and removed, a function called [`table_changes`](https://ducklake.select/docs/stable/duckdb/advanced_features/data_change_feed) can list what moved between two snapshots without a second copy of the table to compare against.

## Then DuckLake called all 128,148 rows new

I loaded the November file into [DuckLake 1.1](https://ducklake.select/2026/10/21/ducklake-11/) and then did what a full rebuild does with the December one:

```sql
CREATE OR REPLACE TABLE lake.respnet AS FROM new_file;
```

Then I asked what had changed, and the answer was that every one of the 128,148 rows was new. The mid-November week was in there once, as a brand-new row with the higher rate, and nothing in the list said it had ever been lower. That's a fair answer, since I'd told it to replace the table and it wrote down that I did. The history is a record of how you wrote, so the second time I wrote only the differences, deleting the vanished rows and merging in the rest in one transaction:

```sql
BEGIN;
DELETE FROM lake.respnet t
  WHERE NOT EXISTS (SELECT 1 FROM new_file s WHERE ...);
MERGE INTO lake.respnet t USING new_file s ON (...)
  WHEN MATCHED AND t.estimate IS DISTINCT FROM s.estimate
    THEN UPDATE
  WHEN NOT MATCHED THEN INSERT;
COMMIT;
```

Each `...` is the same test, written out for the 11 columns, where a blank matches a blank.

It's the same two files and the same rows in the table at the end, and now a history you can use:

![Card titled "Replace a table, and DuckLake's change list calls every row new". After replacing the whole table, the list holds 128148 inserts and nothing else. After a MERGE of only what differs, it holds 24 deletes, 1464 inserts, 2968 update_postimage rows and 2968 update_preimage rows. Below, one row as each list shows it, hospitalizations per 100,000 for the week ending November 14: after replacing, a single insert of 5.4; after the MERGE, the value before, 3.5 (update_preimage), and after, 5.4 (update_postimage). Footer: real output, December 25, 2026, from table_changes('respnet', 2, 2) on DuckDB 2.0.1; CDC RESP-NET data from the public dataset jtouley/health-data-registry at commits 9a3e5d5 and a7f7b9e.](https://jtouley.github.io/my-blog/assets/images/ducklake-change-list.png)

This list matched the one from `covenant diff` row for row, and both show the mid-November rate before and after. The key didn't go away, though. DuckLake [doesn't support primary keys](https://ducklake.select/docs/stable/duckdb/advanced_features/constraints), so that test is where you tell it which December row is the same row you had in November. covenant asks for that once, in the contract, and uses it when you want the diff. DuckLake needs it when you write, and then the history is there as soon as you commit.

It saves space too, which is why you'd go to the trouble on a big table. I tried both ways on another CDC table, with about 2.1 million rows, and with the same compression on both, merging one day's changes left data files half the size of the ones I got by replacing the table.

## Which one I'd use for your table

If one job writes your table, whole copies are cheap and you'd rather rebuild than spell out every change, a folder and a pointer will do. That's my situation, and it's why I already had the part I needed: a list of what moved, before anyone reads the new version.

I'd reach for DuckLake if several processes write, if you're correcting a few rows at a time in a big table, or if people want to query it as of a date. With PostgreSQL as the catalog, [many clients can read and write](https://ducklake.select/docs/stable/duckdb/usage/choosing_a_catalog_database) at once, which is hard engineering that my rename doesn't attempt. Having one writer doesn't rule DuckLake out either: a guest post on the DuckLake blog describes [a "frozen" DuckLake](https://ducklake.select/2025/10/24/frozen-ducklake/), a read-only catalog file that one publisher replaces now and then, which is close kin to my `LATEST` file. Either way, work out which columns identify a row before you choose, because both of my lists depended on it.

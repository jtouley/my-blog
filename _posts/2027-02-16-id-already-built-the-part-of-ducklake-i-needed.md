---
layout: post
title: "I'd Never Used DuckLake. I'd Already Built the Part I Needed."
date: 2027-02-16
description: "What do you need from a lakehouse table format when one job writes and everyone else reads? I ran two versions of a public hospitalization table through my own build tool and through DuckLake to find out."
categories: data ai engineering
theme: pipelines-and-storage
image: https://jtouley.github.io/my-blog/assets/images/ducklake-change-list.png
---

COVID, flu and RSV put 3.5 of every 100,000 people in the hospital in the week ending November 14, in the areas the CDC tracks. That's what its table said on November 25, when I saved a copy to [republish](https://github.com/jtouley/health-data-registry). By December 22 the same row said 5.4. The data is supposed to do this: reports from hospitals arrive late, and the CDC [updates its earlier rates](https://www.cdc.gov/resp-net/dashboard/index.html) as they come in.

If other people read your copy, you owe them more than the new number. Anyone who quoted 3.5 would like to know that it moved, and what moved with it. Between those two copies of the table, 2,968 rows changed value, 1,464 appeared and 24 disappeared, out of about 128,000.

Keeping track of versions like these is a big part of what people want from a lakehouse table format. The data stays in ordinary files, and a layer on top knows which files make up the table today and which made it up last month. [DuckLake](https://ducklake.select/) is the one from the team behind DuckDB. I had never used it. When I finally set it next to my own code, I found I'd already built the part I needed, because the tables I publish have one job writing them and everyone else reading. DuckLake also does things my build tool doesn't, such as storing only what changed between versions and letting several clients write at once.

## With one writer, a version can be a whole file

[covenant](https://github.com/jtouley/covenant) is my tool for building DuckDB tables out of files, with dbt doing the transformations and data contracts saying what has to be true of the result. Every build ends up as a single DuckDB file, in a folder named by a hash of everything that went into it. This is the folder from the test further down, with the ids shortened:

```text
lake/builds/
  LATEST                      build-118f034b
  runs.jsonl                  a line for each dbt run
  serving_log.jsonl           serves, holds, rollbacks
  build-118f034b/warehouse.duckdb
  build-1a5259e1/warehouse.duckdb
```

A reader opens `LATEST`, gets a name and opens that file. Publishing means [replacing that one small text file](https://github.com/jtouley/covenant/blob/v0.5.0/src/covenant/build/release.py#L678-L689) in a single step, so a reader sees the old build or the new one and never a table that's half written. `covenant rollback` points the name back at an earlier build. Every move goes in the log with a reason, and the code refuses a move without one.

That covers a lot of ground for a text file and a folder, and it works because only one build runs at a time. With nobody else writing, there are no conflicts to resolve and no need for a database to referee them.

covenant is still pre-alpha, and its first release came out on December 25. The first of my projects to move its builds onto it is [QuantFlux](https://github.com/jtouley/QuantFlux), my stock research tool, which switched the same day, and the tables it builds stay private. [wine-registry](https://github.com/jtouley/wine-registry) uses covenant to write its dbt files from contracts and check them, then runs a build of its own. Both are still on v0.1.0. My coffee tracker, a catalog of what US specialty roasters sell, moved its code onto v0.5.0 on December 30. It was already keeping every weekly release and choosing which one to serve, and [The Contract Decides What Ships]({{ site.baseurl }}{% post_url 2027-02-11-the-contract-decides-what-ships %}) covers how a release earns its place there.

## My tool held the update and listed what moved

For this post I set up a small covenant project around the CDC table, known as RESP-NET, and gave it the November file, then the December one. The first build was published. Here's what the second one printed, trimmed, with the ids shortened:

```text
marts.fct_respnet: rows 126,708 -> 128,148, content differs
  of the rows it had: 24 gone, 2,968 changed
...
Held: build-1a5259e1 passed its tests, but LATEST stays on
build-118f034b: marts.fct_respnet changed 2,968 of 126,708
rows (2.3%). The limit is 1% of a table's rows, or what its
contract allows.
```

By default covenant [holds a build](https://github.com/jtouley/covenant/blob/v0.5.0/docs/builds.md#what-covenant-build-promises) when more than 1% of a published table's earlier rows are gone, or hold other values that no change to a contract explains. In this case it stopped a perfectly good update, which is the guard doing its job: when a source rewrites thousands of old rows, somebody should look before readers get them. Once somebody has, one command with a reason publishes the build.

Looking takes one more command. [`covenant diff` with `--rows`](https://github.com/jtouley/covenant/blob/v0.5.0/docs/builds.md#which-rows-moved), new in v0.5.0, matches the two builds on the key in the contract and lists every row that moved:

```sh
covenant diff build-118f034b build-1a5259e1 \
  --rows marts.fct_respnet --out moved.parquet
```

It reported 24 rows removed, 2,968 changed and 1,464 added, and the file holds each changed row twice, with the value before and the value after. My coffee tracker adds something this list doesn't have. It has [a dbt model called `release_changes`](https://github.com/jtouley/coffee-data-tracker/blob/89cd3a6bfdfc7328b6cbad9c7c43748e49186a28/dbt/models/marts/release_changes.sql) that lists every public row a release adds, removes or changes, along with a reason such as `roaster_left`.

## DuckLake lists the changes if you load only the changes

DuckLake keeps table data in Parquet files and everything else in a SQL database it calls the catalog: the tables, the versions, and which files belong to which version. I ran [DuckLake 1.1](https://ducklake.select/2026/10/21/ducklake-11/) on DuckDB 2.0.1. Each transaction that commits changes becomes a snapshot, old snapshots [can be queried](https://ducklake.select/docs/stable/duckdb/usage/time_travel), and a function called [`table_changes`](https://ducklake.select/docs/stable/duckdb/advanced_features/data_change_feed) returns the rows that changed between two of them.

I loaded the same two CDC files into it twice. The first time I did what a full rebuild does and replaced the table:

```sql
CREATE OR REPLACE TABLE lake.respnet AS FROM new_file;
```

The second time I deleted the rows that were missing from the new file, then merged in the rest and touched a row only if its value was different. Both statements went in one transaction:

```sql
MERGE INTO lake.respnet t USING new_file s
  ON (...)  -- 11 columns that identify a row; two blanks match
WHEN MATCHED AND t.estimate IS DISTINCT FROM s.estimate
  THEN UPDATE
WHEN NOT MATCHED THEN INSERT;
```

Both loads leave the same 128,148 rows in the table. Their change lists have very little in common:

![Card titled "Replace a table, and DuckLake's change list calls every row new". After replacing the whole table, the list holds 128148 inserts and nothing else. After a MERGE of only what differs, it holds 24 deletes, 1464 inserts, 2968 update_postimage rows and 2968 update_preimage rows. Below, one row as each list shows it, hospitalizations per 100,000 for the week ending November 14: after replacing, a single insert of 5.4; after the MERGE, the value before, 3.5 (update_preimage), and after, 5.4 (update_postimage). Footer: real output, December 25, 2026, from table_changes('respnet', 2, 2) on DuckDB 2.0.1; CDC RESP-NET data from the public dataset jtouley/health-data-registry at commits 9a3e5d5 and a7f7b9e.](https://jtouley.github.io/my-blog/assets/images/ducklake-change-list.png)

The list records how you wrote the table. Replace everything, and it says everything is new. After the merge it held exactly the rows I got by comparing the two files myself, each update with its value before and after, and it matched the list from `covenant diff` row for row. covenant works its list out from two finished builds, so it can rebuild the whole table every time and still give that answer, while DuckLake's feed needs the load written as a merge.

The merge did need two things from me. DuckLake [doesn't support primary keys](https://ducklake.select/docs/stable/duckdb/advanced_features/constraints), so I had to work out the 11 columns that identify a row and spell out the match. And a DuckLake `MERGE` currently takes only one update or delete action, which is why the vanished rows needed a statement of their own.

Replacing isn't a dead end, either. DuckLake still has both snapshots, and joining the old one to the new one on those 11 columns finds the same rows, as long as two blanks count as a match. Either way, the list depends on knowing the key. covenant reads the key from the contract, so `covenant diff` didn't need me to spell the match out.

## Whole copies get expensive as the table grows

The price of my approach is that every version is a full copy. For the hospitalization table that hardly matters: saved by itself in a DuckDB file, each version takes 1.3 MB, and covenant's build came to 4.5 MB because it carries the raw and staging tables too. In a copy of the lake, which keeps each published table as one Parquet file per build, a version is about 0.2 MB. DuckLake added only 58 KB of Parquet for the merged version, though its catalog, which I kept in a DuckDB file, came to 4.5 MB.

On a bigger table the math turns around. The CDC's weekly table of notifiable diseases has about 2.1 million rows, and it gained 8,400 between my copies of December 23 and December 24:

| Two versions of the 2.1-million-row table | Data | Catalog |
| --- | --- | --- |
| Two DuckDB files, this table alone | about 85 MB | none |
| covenant's copy, a Parquet file per build | 8.8 MB | none |
| DuckLake, table replaced | 30.3 MB | 4.5 MB |
| DuckLake, changes merged | 15.2 MB | 3.9 MB |
| DuckLake with zstd, table replaced | 8.3 MB | 4.5 MB |
| DuckLake with zstd, changes merged | 4.2 MB | 3.9 MB |

Much of the drop from 85 MB comes from the file format. covenant compresses the Parquet in its copy with zstd, and DuckLake wrote snappy until I told it otherwise, so it appears both ways. With zstd on both, replacing the table in DuckLake takes about what my two files take, and merging takes half, because the versions share everything that didn't change.

With its catalog, that merged DuckLake holds both in about 8 MB, close to my 8.8 MB. The gap opens with the versions after these: each one costs me another file of about 4.5 MB, while with zstd the second merge added less than 0.1 MB of data. The builds on my own disk are far bigger than the copy, about 120 MB each with the raw and staging tables in them.

## What I have, what I lack and what I can skip

| Feature | My code | DuckLake 1.1 | Do I need it? |
| --- | --- | --- | --- |
| Readers never see a half-written version | Yes | Yes | Yes |
| Go back to an earlier version | Yes, one command | Query or attach an old snapshot | Yes |
| A reason recorded for each move | Required | Optional commit message | Yes |
| Stop a load that changes too much | Yes, over 1% | I found no built-in check | Yes |
| List the rows that changed | Yes, between builds I still have | Yes, after a merge | Yes |
| Versions share storage | No | Yes, after a merge | Not at my sizes |
| Change a few rows without a rebuild | No, each build is a new file | Yes | No |
| Several writers at once | No | Yes | No |

The bottom three rows are the hard engineering, and DuckLake has done it. With PostgreSQL as the catalog, [many clients can read and write](https://ducklake.select/docs/stable/duckdb/usage/choosing_a_catalog_database) the same tables, and when two of them collide DuckLake [sorts out whether the later one can retry](https://ducklake.select/docs/stable/duckdb/advanced_features/conflict_resolution). Very small inserts can [sit in the catalog](https://ducklake.select/docs/stable/duckdb/advanced_features/data_inlining) instead of each producing a tiny Parquet file. I have none of that, and it isn't something you bolt onto a folder and a text file. covenant does have [`incremental` tables](https://github.com/jtouley/covenant/blob/v0.5.0/docs/builds.md#rows-that-are-not-worked-out-again), which keep the rows whose input didn't change. When I tried one on the CDC table it kept 123,716 rows and worked out 4,432, then wrote all 128,148 into a new file, so it can save computing but not storage.

So pick DuckLake if more than one process writes, if you correct a few rows at a time in a big table, if whole copies cost too much to keep, or if your analysts want to ask for a table as it stood on a given date. Having a single writer doesn't rule it out. A guest post on the DuckLake blog describes [a "frozen" DuckLake](https://ducklake.select/2025/10/24/frozen-ducklake/) for "a multi-reader, single-writer model": a read-only catalog file sits over Parquet files, and the publisher updates it by putting out a new one. It's close to my `LATEST` file, with shared storage included.

## Find your key first

Whichever way you go, take the last two versions of a table you publish and write the query that pairs up their rows. DuckDB can run mine straight from [the public dataset](https://huggingface.co/datasets/jtouley/health-data-registry):

```sql
SELECT count(*) AS changed FROM (
  SELECT * EXCLUDE (estimate)
  FROM read_parquet([
    'hf://datasets/jtouley/health-data-registry@release-2026-11-25/cdc_respnet/data/cdc_respnet.parquet',
    'hf://datasets/jtouley/health-data-registry@release-2026-12-22.2/cdc_respnet/data/cdc_respnet.parquet'])
  GROUP BY ALL
  HAVING count(DISTINCT coalesce(estimate, -1)) = 2
);
```

It prints 2968. The key here is every column except the value, and one of those columns is empty in 1,780 of the December rows. `GROUP BY` puts two blanks together, but a join written with a plain `=` would quietly drop all of those rows. If your table has a gap like that, find it before you pick where the versions will live.

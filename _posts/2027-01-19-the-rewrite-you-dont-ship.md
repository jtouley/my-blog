---
layout: post
title: "The Rewrite You Don't Ship"
date: 2027-01-19
description: "I had two Python projects ported to Rust and diffed every output against the originals. The speedups were real, but the bugs the comparison found were the payoff."
categories: data ai engineering
---

Every test suite has the same blind spot: it checks what its author thought to check. You can grow it for years and it will still only ask the questions you knew to ask. Two experiments in my sandbox in December came at the problem from a direction most teams never consider. I had the core of two Python projects rewritten in Rust, ran each original next to its port on thousands of identical inputs, and compared every output.

The rewrites were faster, and I'm not shipping either one. The comparison is what paid off. It turned up four bugs in the Python originals that their own test suites had passed, and it showed exactly where the time in each system goes, which turned out not to be where a faster language helps.

If you've ever wondered whether a hot path deserves a rewrite, the second implementation is worth building even if you throw it away, because a rewrite you don't ship makes an excellent test oracle.

## Two projects, two second opinions

The first project is [coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker). It reads the online catalogs of independent specialty coffee roasters, decides which products are actually coffee (as opposed to mugs, grinders and gift cards), pulls out the origin and bag size, and tracks prices week to week. Its core is a classifier, a set of extraction rules, a polite crawler for Shopify and WooCommerce stores, and an append-only data lake.

The second is [health-data-registry](https://github.com/jtouley/health-data-registry), a server that lets clinicians ask an AI assistant questions about infectious disease using public CDC and Census data. Every SQL query the assistant writes goes through a guard before it runs: one `SELECT`, only catalogued tables and columns, only allowlisted functions, a row limit. If the guard refuses, the clinician gets a plain-words reason and a hint, such as the column names closest to the one that was misspelled.

A coding agent did the porting, in my [sandbox repo](https://github.com/jtouley/sandbox): the classifier, extraction, crawler, parsers and lake for the coffee project, and the strict registry loading, the SQL guard, the statistics, the lake store, the fetch rules and the read path behind six of the server's tools for the health project. A small Go service sits on top of each: an API and an MCP server that read the coffee port's output, and an MCP server that calls the health port directly.

Both ports are development builds that live only in the sandbox, with local lakes; neither replaces anything the real projects run. The point was to measure where Rust actually beats Python in these two codebases, and the only fair way to measure that is to prove first that both sides compute the same thing.

## How the comparison works

The parity harness for each project is simple. The original runs from its own checkout, the port runs as a separate binary, and both get the same inputs. Each side runs in its own process, so timings and memory are per process, and every output is compared, not sampled.

For the coffee project, the inputs were 20,000 seeded synthetic products for each of five functions (classify, extract, bag weight, and the Shopify and WooCommerce parsers), plus the original repo's own labeled training and validation fixtures: 1,196 classifier cases and 688 bag-weight cases. It never read the sealed test sets. For the health project, the inputs were 5,193 SQL queries (the original's fuzz corpus, its 181 test cases and 5,000 generated queries, half valid shapes and half mutated), 6,975 seeded calls across every statistics function, and 5,886 URLs and IP addresses for the fetch rules.

Exact parity is harder than it sounds, and that's a feature. To match the coffee classifier and extractor output for output, the port needed a 327-line module that reproduces Python's own behavior: how `re` matches, what `str.title` does, banker's rounding and how Python prints a float. The statistics port uses an exact floating-point sum so its results agree with Python's to within 1e-12. Every one of those details is part of the behavior your users get, whether or not anyone wrote it down, and the harness won't pass until the second implementation knows all of it.

When I re-ran the coffee harness on December 20 against the latest commit of the original, every set came back clean:

```text
synthetic classify items= 20000 differ=   0
synthetic extract  items= 20000 differ=   0
synthetic shopify  items= 20000 differ=   0
fixtures  classify items=  1196 differ=   0
fixtures  bag      items=   688 differ=   0
```

The statistics and fetch rules matched the same way: 0 mismatches in 6,975 calls and 0 in 5,886 URLs.

Two small live checks ran the ports against real sites instead of fixtures. For the coffee port, I allowed one capped pass through its crawler. The three Shopify stores it read matched the real project's lake snapshot from six days earlier on 166 of 167 products, and on all 894 sizes they shared, every price and currency was the same. For the health port, one page of CDC data fetched by each side came back as identical raw bytes, five rows each.

## What the disagreements found

A clean diff tells you the two sides agree. A diff that isn't clean tells you one side is wrong, and you don't get to assume which. Reading each disagreement as a question, rather than as a port bug to patch, is where this paid off.

The SQL guard gave the most interesting answers. Across 5,193 queries, the port never ran a query the original refused. But it refused 18 that the original let through, and when I traced them, the original was the one in the wrong. Fifteen of the 18 had the same shape: a column that doesn't exist, hidden inside a `WITH` clause. Here is the original guard, run on its latest commit as of December 20, against a table with columns `stat`, `year` and `state`:

```text
SELECT * FROM vax WHERE bad_col < 1
  -> refused: unknown_column
WITH x AS (SELECT * FROM vax WHERE bad_col < 1)
SELECT * FROM x
  -> passes
SELECT * FRO
  -> passes, rewritten as: SELECT * AS FRO
```

The guard checks column names in the outer query but not inside a `WITH` clause or a subquery, even though the rest of its checks (unknown tables, undeclared joins, forbidden functions) do reach those scopes. And `SELECT * FRO`, a typo with the table name missing, passes because the SQL parser reads `FRO` as an alias for the star. In both cases DuckDB refuses the query when it runs, so no data that shouldn't be read gets read. The cost is the clinician's experience: they get a database engine's binder error instead of the guard's plain-words refusal and its spelling hint. Both are filed against the original as [#1075](https://github.com/jtouley/health-data-registry/issues/1075) and [#1076](https://github.com/jtouley/health-data-registry/issues/1076), and both were still open on December 20.

The coffee port surfaced two more. The lake's write function checks whether a file already exists and then renames the new file onto that path, so a file created between the check and the rename gets replaced, in a lake whose whole promise is that files are never overwritten. The Rust lake publishes with a hard link, which fails if the name is taken, and then makes the file read-only. The Shopify parser, meanwhile, builds a product link ending in `/products/None` when a product has no handle. The port reproduces that on purpose, so parity holds, and it's noted as a bug in the original. Both are filed as [#324](https://github.com/jtouley/coffee-data-tracker/issues/324) and [#325](https://github.com/jtouley/coffee-data-tracker/issues/325).

The comparison checked the port as hard as the original. The same runs found three bugs in the Rust port, all now fixed and tested: it accepted a `JOIN` with no `ON` clause, it accepted a field read from a struct literal, and it gave two malformed URLs different refusal codes than Python's URL parser does. All seven surfaced from the comparison, not from either side's own test suite.

## Where the time actually goes

The speed numbers are real, and they're worth reading closely, because they show the limits of a faster language as clearly as the gains.

| Measure | Python | Rust (or Go on Rust) |
|---|---|---|
| Classify 20,000 products | 0.70 s | 0.12 s |
| Extract origins from 20,000 products | 2.98 s | 0.50 s |
| Classify the 1,196 labeled fixtures | 0.066 s | 0.044 s |
| SQL guard, one GROUP BY query | 770 µs | 22 µs |
| 6,975 statistics calls, whole process | 12.1 s | 3.1 s |
| MCP server start to first answer | 3.78 s | 0.10 s |
| Clean release build | none | 3 to 4 minutes |

On the synthetic sets, the coffee functions ran 3 to 6 times faster in my re-run. On the smaller, real labeled fixtures the gap shrank to between 1.5 and 3 times, because Rust's time includes compiling its regular expressions, which weighs more on a short run. The SQL guard ran 30 to 40 times faster per query. Start-up is where Rust is most dramatic: the coffee CLI starts in a few milliseconds, where importing the Python modules alone takes 150 to 170, and the health server answers its first MCP request in a tenth of a second instead of nearly four.

None of that changes how long the real jobs take. The coffee crawler is built to be polite: at least one second between requests to any host, and no more than 1.5 requests a second across Shopify. The capped live pass tried five roasters in 12 requests and took 13.7 seconds. A faster parser can't shorten a pause put there on purpose, and on a run that short the pauses are much of the clock.

The health registry's heavy lifting happens in DuckDB and dbt. The port runs a single-table subset of SQL with a small evaluator over Parquet and refuses anything with a join, because rebuilding a SQL engine to drop one dependency is a poor trade. The transform layer is dbt, which generates staging models and tests from data contracts. The coffee project's enrichment job uses Anthropic's SDK from Python. Moving either repo to Rust would mean keeping Python anyway for the parts that do the real work, and paying a multi-minute build on every change to a classifier rule that has to be tuned against held-out data.

So I'm keeping both projects in Python. The one gain that would change how either system feels is the start-up time of an MCP server that a client launches on demand, and that number only means something because parity held first.

## How to get a second opinion on your own code

You don't need Rust for this. You need a second implementation of the part you care about and a harness that treats every disagreement as a finding.

1. Pick the pure, stable functions: parsers, classifiers, validators, guards. They're the easiest to port and the most expensive to get wrong.
2. Feed both sides the same inputs: seeded synthetic data for volume, plus your real labeled cases. Keep sealed test sets out of it.
3. Run each side in its own process and compare every output, not a sample.
4. When they disagree, find out which one is right before fixing anything. Sometimes it's the original.
5. Measure speed only after parity holds, and measure the whole job, not just the function.

A coding agent makes the second implementation cheap enough to build and throw away, and the harness is what turns it into a test.

## What this doesn't show

The samples are small where it matters most. The live coffee check read three Shopify stores and no WooCommerce stores: one answered its robots.txt with a challenge, which the crawler treats as a refusal, and the other hit a redirect bug in the port's HTTP stack, since fixed. The live CDC check was a single page of five rows. All the timings came from a shared four-core container with other builds running, so treat them as rough.

The ports cover only the cores. The coffee port leaves out the LLM extraction, dbt, DuckDB, the remote lake, the app and the admin tools. The health port leaves out 13 of the server's 19 tools, the semantic-layer metric compilation, every data adapter but one, and all of dbt. Agreement on what was ported says nothing about the rest.

And a port is a snapshot. When I loaded the health registry's catalog as of December 20 with the Rust loader, it rejected five of the 72 files, all for one field the original has added since the port was written, and the Rust-backed MCP server refused to start on that catalog. That's the strict loader doing its job, and it means the port only stays useful as a check for as long as someone keeps it in step with the original and re-runs the comparison.

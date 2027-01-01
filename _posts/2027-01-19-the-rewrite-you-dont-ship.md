---
layout: post
title: "The Rewrite You Don't Ship"
date: 2027-01-19
description: "I had two Python projects ported to Rust and diffed every output against the originals. The speedups were real, but the bugs the ports turned up were the payoff."
categories: data ai engineering
theme: ai-code-checks
---

Every test suite has the same blind spot: it checks what its author thought to check. You can grow it for years and it will still only ask the questions you knew to ask. In December I tried a different kind of check on two of my Python projects. I had the core of each rewritten in Rust, ran each original next to its port on thousands of identical inputs, and compared every output.

The rewrites were faster, and I'm not shipping either one. The second implementation is what paid off. Building it and diffing it against the first turned up four bugs in the Python originals that their own test suites had passed, plus three in the ports. It also showed where the time in each system really goes, and a faster language doesn't help much there.

Running two implementations of the same thing and diffing their outputs is an old idea called differential testing. Teams rarely use it for their own code because the second implementation costs as much as the first. The health project's port alone came to about 10,000 lines of Rust. A coding agent wrote both ports, and that changes the math: a second implementation you build to throw away is now cheap enough to be a routine check on any hot path you're tempted to rewrite.

## The two projects and their ports

[coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker) reads the online catalogs of independent specialty coffee roasters, decides which products are actually coffee (as opposed to mugs, grinders and gift cards), pulls out origin and bag size, and tracks prices week to week. The port covers its classifier, extraction rules, polite crawler for Shopify and WooCommerce stores, and append-only data lake.

[health-data-registry](https://github.com/jtouley/health-data-registry) lets clinicians ask an AI assistant about infectious disease using public CDC and Census data. Every SQL query the assistant writes goes through a guard first, and a refused query gets a plain-words reason and a hint, such as the column names closest to the one that was misspelled. The port covers the guard, the statistics, the strict loading of the data catalog, the fetch rules and the read path behind six of the server's tools.

Both ports live in my [sandbox repo](https://github.com/jtouley/sandbox) as development builds with local data, each with a small Go MCP server on top, the piece an AI assistant connects to. Neither replaces anything the real projects run.

## How the comparison works

The original runs from its own checkout, the port runs as a release binary, and both get the same inputs: seeded synthetic data for volume, plus the coffee repo's own labeled training and validation fixtures (never its sealed test sets). Each side runs in its own process, and every output is compared.

![The parity harness. Step 1, the same inputs go to both sides: for coffee, 20,000 seeded synthetic products for each of 5 functions, plus 1,196 labeled classifier fixtures and 688 bag-weight fixtures; for health, 5,193 SQL queries, 6,975 statistics calls and 5,886 URLs and addresses. Step 2, each side runs in its own process: the Python original from its own checkout with uv run, and the Rust port as a release binary. Step 3, every output is compared: coffee, 8 input sets, 103,080 inputs, 0 differ; statistics, 6,975 inputs, 0 differ; fetch rules, 5,886 inputs, 0 differ; SQL guard, 5,193 inputs, 18 run by Python and refused by Rust, 393 refused by both with different codes. Step 4, one of the 18 as the harness prints it: query 3832, WITH x AS (SELECT "*" FROM vax WHERE stat = 994) SELECT "*" FROM x; python accepted true, code null; rust accepted false, code unknown_column. Real output of the sandbox's parity benches, run on December 20, 2026.](https://jtouley.github.io/my-blog/assets/images/rewrite-harness.png)

Matching output for output forces the second implementation to learn everything the first one does by accident. The coffee port needed a 327-line module that reproduces Python's own quirks: how `re` matches, what `str.title` does, banker's rounding and how a float prints. The statistics port uses an exact floating-point sum so its results agree with Python's to about two parts in a trillion. Your users get every one of those details whether or not anyone wrote them down, and the harness won't pass until the port knows them all.

Two small live checks ran the ports against real sites instead of fixtures. For the coffee port, I allowed one capped pass through its crawler: the three Shopify stores it read matched the real project's lake snapshot from six days earlier on 166 of 167 products, and on all 894 sizes they shared, every price and currency was the same. The snapshot also held seven products the live pass didn't see. Six days of catalog changes could explain the gaps, but I didn't check. For the health port, one page of CDC data fetched by each side came back as identical raw bytes, five rows each.

## What the disagreements found

When two implementations disagree, either one can be wrong, so I treated each disagreement as a question before patching anything.

The SQL guard gave the most interesting answers. Across 5,193 queries, the port never ran a query the original refused, but it refused 18 that the original let through, and the original was the one in the wrong. Another 393 were refused by both sides with different reason codes, almost all of them queries mangled on purpose.

Fifteen of the 18 had a nonexistent column inside a `WITH` clause. The original guard checks column names in the outer query but not inside a `WITH` clause or a subquery, even though its other checks (unknown tables, undeclared joins, forbidden functions) do reach those scopes. The other three came down to a typo: `SELECT * FRO`, with the table name missing, passed because the SQL parser reads `FRO` as an alias for the star and rewrites the query as `SELECT * AS FRO`.

![One query, two guards, and what the clinician reads. The query has a misspelled column inside a WITH clause: WITH x AS (SELECT "*" FROM vax WHERE stat = 994) SELECT "*" FROM x, where table vax has state, year and rate. The Python original's guard passes it and sends it on with LIMIT 100; DuckDB answers: Binder Error: Referenced column "stat" not found in FROM clause! Candidate bindings: "state", "rate", "year". The Rust port's guard refuses it as unknown_column: There is no column named stat in the tables this query reads. Columns with a close name: state. Real output from December 20, 2026.](https://jtouley.github.io/my-blog/assets/images/rewrite-refusal.png)

Neither bug let a query read data it shouldn't, because DuckDB refused each one when it ran. The cost was what the clinician read: a database error instead of the guard's plain-words refusal and its spelling hint. Both were filed against the original as [#1075](https://github.com/jtouley/health-data-registry/issues/1075) and [#1076](https://github.com/jtouley/health-data-registry/issues/1076), and both were fixed on December 25.

The coffee comparison ended with no differences across 103,080 inputs. The two bugs in the original came out of the porting itself, since reproducing every line of the original means reading it closely:

- **The lake can overwrite a file.** Its write function checks whether a file exists and then renames the new one onto that path, so a file created between the check and the rename gets replaced, in a lake that promises files are never overwritten. The Rust lake publishes with a hard link, which fails if the name is taken, and then makes the file read-only. Filed as [#324](https://github.com/jtouley/coffee-data-tracker/issues/324).
- **A product with no handle gets a broken link.** The Shopify parser builds a URL ending in `/products/None`. The port reproduces it on purpose so the outputs match, and it's filed as [#325](https://github.com/jtouley/coffee-data-tracker/issues/325).

The comparison checked the port as hard as the original. Its runs found three bugs in the Rust code, all now fixed and tested: it accepted a `JOIN` with no `ON` clause, it accepted a field read from a struct literal, and it gave two malformed URLs different refusal codes than Python's URL parser does.

## Where the time actually goes

The speed numbers are real, and they show the limits of a faster language as clearly as the gains.

| Measure | Python | Rust (or Go on Rust) |
|---|---|---|
| Classify 20,000 products | 0.70 s | 0.12 s |
| Extract origins from 20,000 products | 2.98 s | 0.50 s |
| Classify the 1,196 labeled fixtures | 0.066 s | 0.044 s |
| SQL guard, one GROUP BY query | 770 µs | 22 µs |
| 6,975 statistics calls, whole process | 12.1 s | 3.1 s |
| MCP server start to first answer, same 4-dataset catalog | 1.73 s | 0.016 s |
| Clean release build | none | 3 to 4 minutes |

<video autoplay loop muted playsinline width="100%" style="display:block;max-width:760px;margin:0 auto;border-radius:10px" poster="https://jtouley.github.io/my-blog/assets/images/rewrite-mcp-startup.png" aria-label="Both MCP servers started at the same instant on the same four-dataset catalog. The Go server on the Rust port prints 0.017 s, first answer, 6 tools almost at once, while the Python original's line keeps counting up, starting, until it prints 1.745 s, first answer, 19 tools.">
  <source src="https://jtouley.github.io/my-blog/assets/images/rewrite-mcp-startup.mp4" type="video/mp4">
  <img src="https://jtouley.github.io/my-blog/assets/images/rewrite-mcp-startup.gif" alt="Both MCP servers started at the same instant on the same four-dataset catalog. The Go server on the Rust port answers in 0.017 s with 6 tools; the Python original answers in 1.745 s with 19 tools.">
</video>

*A local run on December 20, 2026: both servers started at once, each timed from launch to its answers to initialize and tools/list, on the sandbox lab's four-dataset fixture catalog. Python original at health-data-registry `925fbe2e` (19 tools); Go server on the Rust core at sandbox `0e23358` (6 tools). The table gives the median of 11 runs of each, one at a time.*

On the synthetic sets, the coffee functions ran 3 to 6 times faster. On the smaller, real labeled fixtures the gap shrank to between 1.5 and 3 times, because Rust's time includes compiling its regular expressions, which weighs more on a short run. The SQL guard ran 30 to 40 times faster per query. Start-up is where Rust is most dramatic: the coffee CLI starts in a few milliseconds, where importing the Python modules alone takes 150 to 170, and on the same four-dataset catalog the health server answers its first MCP requests in 16 milliseconds instead of 1.7 seconds.

None of that changes how long the real jobs take. The coffee crawler waits at least one second between requests to any host and sends no more than 1.5 requests a second across Shopify. The live pass tried five roasters in 12 requests and took 13.7 seconds. I didn't break that total down, so I measured one page locally instead: parsing a full 250-product Shopify page, next to the pause the crawler must take before asking that host again.

![Parsing a page is a sliver next to the pause before the next one. Two stacked bars for one Shopify page. Python original: a required 1,000 ms pause before the next request to the host plus 10.3 ms to parse a 250-product page. Rust port: the same 1,000 ms pause plus 3.1 ms to parse. Rust parses the page 3.4 times faster and the whole cycle about 0.7 percent faster; network time comes on top of both and isn't shown. The pause is the crawler's 1 s floor between requests to one host; the parse times are mean compute over 20 passes on 250 synthetic Shopify products, measured locally on December 20, 2026, not a breakdown of the live pass.](https://jtouley.github.io/my-blog/assets/images/rewrite-page-time.png)

The health registry's heavy lifting happens in DuckDB and dbt. The port runs a single-table subset of SQL with a small evaluator over Parquet and refuses anything with a join, because rebuilding a SQL engine to drop one dependency is a poor trade. The transform layer is dbt, which generates staging models and tests from data contracts, and the coffee project's enrichment job uses Anthropic's SDK from Python. Moving either repo to Rust would mean keeping Python for the parts that do the real work, and waiting 77 seconds for a rebuild after every change to a classifier rule that has to be tuned against held-out data.

So I'm keeping both projects in Python. The gain that would change how either system feels is the start-up time of an MCP server that a client launches on demand. The comparison isn't like for like, though: the Go server offers 6 tools and the Python original 19.

## How to get a second opinion on your own code

You don't need Rust for this. You need a second implementation of the part you care about and a harness that treats every disagreement as a finding.

1. Pick the pure, stable functions: parsers, classifiers, validators, guards. They're the easiest to port and the most expensive to get wrong.
2. Feed both sides the same inputs: seeded synthetic data for volume, plus your real labeled cases. Keep sealed test sets out of it.
3. Run each side in its own process and compare every output, not a sample.
4. When they disagree, find out which one is right before fixing anything. Sometimes it's the original.
5. Measure speed only after parity holds, and measure the whole job, not just the function.

## What this doesn't show

The live samples are small. The coffee check read three Shopify stores and neither of the two WooCommerce stores it tried: one answered its robots.txt with a challenge, which the crawler treats as a refusal, and the other hit a redirect bug in the port's HTTP stack, since fixed. The CDC check was a single page of five rows. All the timings came from a shared four-core container with other builds running, so treat them as rough.

The ports cover only the cores. The coffee port leaves out the LLM extraction, dbt, DuckDB, the remote lake, the app and the admin tools. The health port leaves out 13 of the server's 19 tools, the semantic-layer metric compilation, every data adapter but one, and all of dbt. Agreement on what was ported says nothing about the rest.

A port is also a snapshot. When I loaded the health registry's catalog as of December 20 with the Rust loader, it rejected five of the 72 files, all for one field the original has added since the port was written, and the Rust-backed MCP server refused to start on that catalog. The strict loader did its job, and the port stays useful as a check only while someone keeps it in step with the original and re-runs the comparison.

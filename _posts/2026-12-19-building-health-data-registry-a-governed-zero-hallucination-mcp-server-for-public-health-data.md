---
layout: post
title: "Building health-data-registry: A Governed, Zero-Hallucination MCP Server for Public Health Data"
date: 2026-12-19
description: "How to wire ODCS data contracts, dbt, DuckDB, and a locked-down SQL sandbox into a read-only Claude connector—without letting an LLM invent a single epidemiology stat."
categories: data ai engineering
theme: data-contracts
image: https://jtouley.github.io/my-blog/assets/images/hdr-printed-twice.png
---

If you ask a frontier LLM how many clinical *Candida auris* cases Michigan reported between 2022 and 2025, it will give you a very confident, nicely formatted table. There is a decent chance the numbers are wrong, pulled from a stale blog post, or quietly conflating clinical cases with screening detections.

Infectious-disease fellows and physicians are already using Claude to scope research questions, check local surveillance trends, and draft abstracts. The problem isn't that they're using an LLM; the problem is that public health data is scattered across dozens of federal, state, and international portals in every format imaginable—Socrata APIs, OData feeds, huge Excel workbooks with 58 rows of footnotes, Tableau dashboards, and PDFs.

I built health-data-registry to bridge that gap. It is an open-source, read-only Model Context Protocol (MCP) server that lets clinicians ask plain-English questions about official public health data (CDC, WHO, Census, and state/local health departments) and get back exact, provenance-backed numbers directly in Claude.

Here is how the architecture works, why I leaned heavily on boring data engineering primitives, and what it takes to stop an LLM from lying with statistics.

## The Core Design Constraint: No Patient Data, Ever

Before writing a line of ingestion code, I locked in a set of hard architectural rules. The most important one is simple: no patient data, no file uploads, and no local-file tools, ever.

Every tool in health-data-registry reads exclusively from catalogued, population-level public sources. Dropping private patient data from the scope completely changed the distribution model. Instead of asking a physician to install Python, Node, or a local LLM runtime, setup is a one-click custom connector in Claude pointing to a stateless Streamable HTTP endpoint.

## System Architecture: Moving to ELT

If you've ever scraped or ingested government data, you know the data is rarely clean and the caveats are usually buried in a footnote on row 400. A classic mistake in AI data tooling is cleaning and transforming data on the fly during ingestion, or worse, using an LLM to extract and normalize it.

health-data-registry stores each publisher's bytes exactly as they arrived, filed under their SHA-256 hash, and no language model ever writes a value into stored data: every change after that raw file happens in code, contracts and dbt models anyone can read. Claude sits at the very end of the line, and all it can touch is a set of governed, read-only views.

![Step card titled "One Michigan C. auris count, traced from CDC's server to the chat window". Step 1, CDC publishes the weekly table: data.cdc.gov/d/x9gk-5huc, NNDSS Weekly Data, retrieved 2026-11-25 01:12:34 UTC in 42 pages of up to 50,000 rows. Step 2, the registry keeps the bytes it received, by hash: snapshot 20261125T011234Z-37ea683a9a1f, with sha256 hashes beginning 76ee051d and 350a6a77 plus 40 more files, 2,058,840 rows in all. Step 3, the build ships as a versioned release: hub release release-2026-11-25, file cdc_nndss_weekly.parquet, sha256 beginning 0f8bb3c3. Step 4, the answer carries that trail with it: compare_publications("Candida auris, clinical", 2025, ["Michigan"], week=45) returns later_value 217 from 2026 table row 20264501067, with its provenance: data.cdc.gov/d/x9gk-5huc, the snapshot and the release. Footer: real output of get_provenance and compare_publications from the hosted health-data-registry server, run December 20, 2026; hashes are cut to fit.](https://jtouley.github.io/my-blog/assets/images/hdr-provenance.png)

The design is as open as the code: the project is Apache-2.0, keeps no data in its git repository, and ships its contracts and checks so anyone can run them (`make check`, `make check-contracts`). Every push to main runs OpenSSF Scorecard and CodeQL, ClusterFuzzLite fuzzes the adapters and the SQL guard on pull requests and every week, a weekly job checks each contract against the live publisher, and every release ships with Sigstore signatures, SLSA provenance and an SBOM.

Here is how the pipeline enforces integrity from raw bytes to the chat window:

* **Hash-Addressed Raw Storage:** Every fetch stores the exact bytes the publisher sent under `raw/<sha256>`, alongside parsed NDJSON records (`raw_records/`) and a snapshot manifest. Snapshots are never rewritten.
* **The Adapter Factory:** Rather than writing bespoke brittle scripts for every dataset, sources are declared in YAML under `catalog/` and routed through generic, capability-declared adapters (Socrata, OData, HTTPS CSV/XLSX/ZIP, HTML tables, PDF tables, Tableau, and declared POST endpoints for portals like CDC's FluView and AtlasPlus).
* **Contract-Driven Code Generation:** Every dataset has an Open Data Contract Standard (ODCS v3.2.0) YAML file defining its schema, units, missing/suppression codes, and quality rules. Running `make contracts` deterministically generates the dbt raw sources, staging models, intermediate models, and named dbt tests.
* **Reproducible, Gated Builds:** Before `dbt build` runs on DuckDB, `pin-build` locks every input—snapshot IDs, raw SHA-256 hashes, contracts, and `uv.lock`—into a build manifest. The release gate only publishes to the project's public dataset on Hugging Face if every model built, every check ran and the checks on my own SQL passed. If a check on a publisher's values fails, the data still ships, with a caveat on the answers that use it.

## "Show Everything; Qualify, Don't Decide"

One of the hardest lessons in building analytics for clinicians is resisting the urge to "clean up" messy reality.

In public health surveillance, a dash (`-`) or an empty cell does not mean zero—it might mean suppressed due to small counts, incomplete lab reporting, or not notifiable in that state. Similarly, CDC's weekly notifiable disease tables are provisional. Its 2025 weekly table put Michigan's clinical *C. auris* count through week 45 at 147; the 2026 table, printing the same weeks again, says 217.

![Bar chart titled "Michigan's 2025 C. auris cases through week 45, as CDC printed them a year apart". CDC's 2025 weekly table at week 45 gives 147; CDC's 2026 weekly table at week 45 gives 217. A "+70" label reads "same state, same weeks 1–45, both confirmed clinical cases". Below it, the call compare_publications("Candida auris, clinical", 2025, ["Michigan"], week=45) returns original_value 147, later_value 217, difference 70, direction up, with the note "Both are provisional weekly figures and neither is final. A change is a difference between two printings, not a correction." Footer: real output of compare_publications from the hosted health-data-registry server, run December 20, 2026, source cdc_nndss_weekly, snapshot 20261125T011234Z-37ea683a9a1f, hub release release-2026-11-25, CDC rows 20254500997 and 20264501067; the 2025 table's whole-year figure (week 53) is 178.](https://jtouley.github.io/my-blog/assets/images/hdr-printed-twice.png)

The registry's rule is "show everything; qualify, don't decide," so it refuses to hide or silently fix publisher quirks:

* Every row the publisher sent is returned with its original flag and meaning (`-` is never cast to `0`).
* Review queues (`flag_*` models in dbt) surface anomalies—like unmapped labels or clinical/screening swaps—without silently dropping rows.
* Every answer carries provenance (exact source, fetch date, case definition) and relevant caveats.
* When a dataset is compared alongside modelled burden estimates (like IHME's Global Burden of Disease connector), `get_aligned_with_gbd` maps the observed numbers to GBD place and cause names and hands Claude the exact GBD query to run next—without ever declaring which number is "right".

## Designing an MCP Server That Won't Let an LLM Do Math

When building an MCP server, the temptation is to expose a single `run_sql` tool and let the LLM figure out the rest. That is a great way to get an LLM to sum percentages, average rates across unequally sized states, or join two tables on incompatible grains.

In health-data-registry, the LLM handles routing and synthesis; deterministic code handles every calculation.

The server exposes purpose-built, read-only clinical tools:

* **Discovery & Context:** `list_sources`, `search_datasets`, `describe_dataset`, `suggest_datasets`, and `list_caveats`.
* **Observed Data & Revisions:** `get_series`, `get_aligned_with_gbd`, `compare_publications` (tracking how a provisional year's count changed when the next year's table printed it again), and `get_provenance`.
* **Deterministic Epidemiology (`stats.py`):** `get_rate` (crude rates per 100,000 with exact Poisson 95% intervals), `compare_rates` (rate ratios and differences), `get_trend` (Poisson regression or least-squares), `age_adjust` (directly standardized to the 2000 US standard population with Fay-Feuer gamma intervals), and `check_signal` (CDC-style historical limits over MMWR weeks).
* **The Escape Hatch (`query_sql`):** There is a SQL tool for ad-hoc questions, but it runs through `sql_guard.py`. Every query is parsed with sqlglot and restricted to a single read-only `SELECT`, allowlisted functions, and declared joins over catalogued views—no file reads, no `COPY`, no extensions, and no network access.

If a tool can't answer a question—say, a clinician asks for county-level data from a state-only source—the server doesn't throw a Python traceback or an HTTP 500. It returns a plain-language refusal explaining what is missing and where to look next.

## Testing and Evals for a Solo-Maintained Repo

Running a data platform with 60+ public sources as a solo maintainer means you can't rely on manual QA. To keep regressions from slipping in, the repo has three layers of checks:

* **The Trusted Gate (`ratchet.py`):** A GitHub Actions workflow that runs main's copy of the ratchet script against every PR. It flags any change that lowers the 85% test coverage floor, adds an unapproved `noqa` or `type: ignore`, or touches the sealed evaluation sets.
* **Fuzzing & Property Tests:** ClusterFuzzLite harnesses fuzz the SQL guard (`fuzz_sql_guard.py`), CSV/JSON adapters, and sitemap parsers, alongside Hypothesis property tests and dbt unit tests verifying that totals and rates are never summed.
* **Go-Live Evals, by Hand:** Human review of every dataset contract doesn't scale, so I also built an evaluation that I start by hand, with three new question sets for each contract: a Claude Sonnet writer generates fresh clinical questions from a metadata context pack, a Sonnet answerer queries the real MCP server, an Opus judge grades the responses against a fixed rubric, and a deterministic Python script (`eval/score.py`) computes the final score. It's optional, and no dataset waits on it to go live.

## Try It Out

The whole project is Apache-2.0 licensed, contains zero data in git, and is free to use.

If you want to connect it to Claude, you don't need a terminal—just use the one-click connector link in the [README](https://github.com/jtouley/health-data-registry). If you're a data engineer who wants to poke at the ODCS contracts, the dbt-duckdb code generator, or the sqlglot sandbox, clone the repo and run `make check`.

You don't need a massive AI orchestration framework to make LLMs useful for healthcare research. You just need solid data contracts, deterministic math, and the discipline to tell the model when to stay in its lane.

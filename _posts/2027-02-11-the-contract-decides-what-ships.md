---
layout: post
title: "The Contract Decides What Ships: A Lake With No Warehouse"
date: 2027-02-11
description: "A lake with no warehouse: DuckDB and dbt over Parquet on a Hugging Face dataset, quality rules written in the ODCS contract, and a build that can only publish if it passes them."
categories: data ai engineering
theme: data-contracts
series: Data contracts
image: https://jtouley.github.io/my-blog/assets/images/dq-refused.png
---

The worst failure a weekly data pipeline can have is the quiet one. Nothing crashes. Two stores redesign their product pages, the classifier stops reading their titles as coffee, and forty listings out of a hundred disappear. Every dbt model succeeds, every row is valid, and a pipeline that only checks whether its SQL ran publishes the smaller catalog as a normal week.

[coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker), my weekly catalog of US specialty coffee roasters, works in three steps. A run is the weekly crawl of every store, and it lands raw files. A build is dbt rebuilding every table from those raw files and then running the contract's tests. A release is the set of tables a build writes for readers and tools, and only a passing build's release is served. Here is that quiet week as a demonstration, on a scratch copy of the code with five fixture stores. The build refused to ship it, and the served release stayed the previous week's:

![Card titled "A collapsed week, refused at the build", labeled as a demonstration on a scratch fixture lake. Step 1, the input: week one has five stores with 20 coffees each; in week two, two of the stores return 20 products each whose titles no longer read as coffee. Step 2, catalog_volume_vs_last_build compares the build with the last one that passed, with a tolerance of 20 percent: listed coffees go from 100 to 60, in-stock coffees from 100 to 60, and roasters with coffee from 5 to 3, each a 40 percent drop, shown in red. Step 3, the build's own output: release notes say public_coffee removed 40 and public_roaster removed 2; then "build 20261222T042700-681897 failed its checks: its release is recorded, the served release is unchanged". The served release is still build 20261222T042623-f64b12 for the run of 2026-10-19, and asking to serve the failed build returns "failed its checks; only a passing release can be served". Footer: coffee-data-tracker at eaa0b6d, December 22, 2026, a scratch pytest built from the repository's own test helpers, not committed.](https://jtouley.github.io/my-blog/assets/images/dq-refused.png)

That is a demonstration, not an incident: every weekly build from early November through December 22, 2026 passed and was served. The design is small enough to copy: DuckDB and dbt over Parquet files, a contract that says what passing means, a build that writes everything down and serves only what passed, and a Hugging Face dataset underneath that keeps every version.

On Tuesday I wrote about [putting a contract on every table]({{ site.baseurl }}{% post_url 2027-02-09-contracts-for-every-table %}) and failing a test when one falls behind. This is the next step: the contract decides whether the build ships.

*This is the last of five posts on data contracts. The first was [Contracts That Write the Pipeline]({{ site.baseurl }}{% post_url 2027-01-12-contracts-that-write-the-pipeline %}) (Tuesday, January 12).*

## A lake with no warehouse

The lake is ELT in the plain sense. Every step adds Parquet files and never rewrites another run's. Every product a store showed gets a row, and so does every fetch attempt, under partition paths like `snapshots/run_date=2026-10-26/batch=<id>.parquet`. Price history, delistings, new arrivals and whether a roaster is still reachable are all computed by dbt on DuckDB from those records each week, so re-running a week is safe: duplicates collapse on their natural keys.

The raw tables have contracts too. Each internal contract under `contracts/internal/`, written in the Open Data Contract Standard (ODCS), lists its table's columns and quality rules, and a test fails if a rule's enforcer (a dbt test, or a named pytest) doesn't exist. The public tables have their own contract, and that one does the gating.

The files don't live on a server. The lake's URL is `hf://datasets/<owner>/<name>`, and a dbt macro turns each lake table into a `read_parquet` over globs on that URL, so DuckDB reads the dataset in place. A fresh runner needs a token and the code; it doesn't need a copy of anything.

![Four-step card titled "From raw files to a served release, on one Hugging Face dataset". Step 1, raw lands untouched: every ingest adds Parquet files under snapshots/, fetches/ and run_manifests/, partitioned by run date and batch, never rewritten. Step 2, dbt on DuckDB builds every model, then runs every test; the public contract's quality block names the tests, 21 rules, 18 of them errors. Step 3, every build is written down, passing or not: a build record under builds/run_date=/build=/ with each node's checksum and test status, and a release under releases/run_date=/build=/ with the nine tables readers and tools use, four of them public. Step 4 splits in two. Pass, in teal: serve copies the release to marts/, records it in marts/release.parquet and appends a serving_log row. Fail, in red: nothing moves, the last good release stays served, and build-diff shows what the held-back build would have changed. Footer: coffee-data-tracker at eaa0b6d (December 21, 2026), src/coffeedata/lake.py, src/coffeedata/quality.py and contracts/public-catalog.odcs.yaml.](https://jtouley.github.io/my-blog/assets/images/dq-flow.png)

## Passing is written in the contract and enforced by dbt

Each release holds nine tables, and four of them are public. The contract for those four defines passing in its `quality:` blocks. There are 21 rules, each with the dbt test that enforces it, the dimension it measures and its severity. This is the first one, on `public_coffee`:

```yaml
quality:
- type: custom
  engine: dbt
  implementation: tests/catalog_volume_vs_last_build.sql
  dimension: consistency
  severity: error
  description: Listed coffees, in-stock coffees and roasters move at most volume_tolerance from the last passing
    release.
```

Eighteen of the 21 rules are errors, and any failing error test fails the build. The other three warn. The thresholds those tests use live in the contract as well, as custom properties: `volume_tolerance` is 0.2, `max_run_age_days` is 8. A unit test in `tests/test_contracts.py` ties the contract to dbt in two ways: every rule's `implementation` must be a dbt test file that exists, and every threshold in the contract must equal the dbt variable of the same name. Here is the second test, reformatted, without its last lines, which hold the contract's service level to the same `max_run_age_days`:

```python
def test_thresholds_are_the_ones_dbt_uses():
    custom = {
        p["property"]: p["value"]
        for p in ODCS["customProperties"]
    }
    for var in (
        "volume_tolerance",
        "min_attempted_share",
        "min_ok_share",
        "max_run_age_days",
        "min_adapter_ok_share",
        "min_adapter_roasters",
        "band_k",
        "band_min_builds",
        "min_verdict_share",
    ):
        assert custom[var] == DBT_VARS[var], var
```

The practical effect is that neither I nor a coding agent can loosen one of these thresholds in `dbt_project.yml` alone. The pull request that changes a tolerance has to change the published contract too, where anyone reading the contract can see it.

## Compared with the last build that passed

The rules that do the most work compare this build with history rather than with fixed numbers. The volume check counts listed coffees, in-stock coffees and roasters with coffee, and fails if any of them moves more than 20% from the release being served now, or, before anything has been served, from the newest build whose tests all passed. A failed build is never the baseline. After a rollback, the comparison is with the release that's actually served, so a rollback isn't undone by measuring against the build it rolled back from. This is the test, without its comments:

{% raw %}

```sql
with last_build as (
    {% if var('baseline_build') %}
    select '{{ var("baseline_build") }}' as build_id
    {% else %}
    select build_id from {{ ref('stg_builds') }} where passed order by built_at desc, build_id desc limit 1
    {% endif %}
),
previous as (
    select unique_id as metric, value
    from {{ ref('base_builds') }} join last_build using (build_id)
    where kind = 'metric'
)
select p.metric, previous.value as previous_value, p.value as current_value
from {{ ref('mart_build_profile') }} p
join previous using (metric)
where p.metric in ('listed_coffees', 'in_stock_coffees', 'roasters_with_coffee')
  and previous.value > 0
  and abs(p.value - previous.value) / previous.value > {{ var('volume_tolerance') }}
```

{% endraw %}

Any row it returns fails the build.

Freshness gets two error rules: the newest counted run must be at most 8 days older than the day of the build, so a stopped crawl can't keep publishing an old catalog as current, and the public catalog's newest `last_seen` must be the run the build checked.

Another rule watches how complete the listings are: the shares of listed coffees with an origin, a process, a roast level and a price per 100 g. It compares each share with the median of the recent passing builds and warns when the share falls too far below it: `band_k` times 1.4826 times the median absolute deviation, with `band_k` set to 1.5 in the contract, or five points if that's more. It only ever warns, because a language model reads a capped number of coffees a week to fill in what the rules couldn't, and that backlog and partial fetches move the shares legitimately from week to week.

A real change gets through on purpose. `coffeedata build --accept-volume-change` lets one reviewed build past the volume check and the bands, and that build becomes the new baseline, so the next week compares with the new level and passes.

There's a second guard below this one, at the level of a single store. A store whose product count falls below half its four-week median is held out of history until someone accepts it. In a smaller version of the demonstration, the only store returned 12 of its 40 coffees. This guard held it out, so no coffees were marked as delisted and the volume check never saw the drop. That build still failed, on a freshness rule, because its only store had nothing current. In the card above, the two broken stores still returned 20 products each, so their product counts didn't fall and the collapse reached the volume check.

## Every build is kept, and only a passing one is served

Whether it passes or fails, every build appends one file to `builds/` and writes an immutable release of the nine tables readers and tools use under `releases/run_date=.../build=.../`. The build record holds a row per dbt node with its checksum, test status and failure count, a row per catalog metric (which the next build's volume check reads), the dbt manifest and run results, the commit and the dbt version. Each release table gets a row count and a content hash, so two builds of the same lake and code can be shown to have produced the same release. These are the first files of the release that stayed served in the demonstration, listed from the scratch lake:

```text
releases/run_date=2026-10-19/build=20261222T042623-f64b12/dim_coffee.parquet
releases/run_date=2026-10-19/build=20261222T042623-f64b12/dim_roaster.parquet
releases/run_date=2026-10-19/build=20261222T042623-f64b12/fct_price_event.parquet
releases/run_date=2026-10-19/build=20261222T042623-f64b12/mart_market.parquet
releases/run_date=2026-10-19/build=20261222T042623-f64b12/mart_new_arrivals.parquet
```

`serve` copies a passing release into `marts/`, which the app, the MCP server and dataset readers use. It records which release that is in `marts/release.parquet` and appends a row to `serving_log` with the reason, the actor and the release it replaced. A failed build never gets that far, so the previous release stays served without anyone doing anything, and `coffeedata rollback --to <build>` serves an earlier passing release by hand.

`coffeedata build-diff` compares any two builds down to the coffee. For the refused build in the card, the diff named the failing test, the two stores that went from 20 coffees to 0, and the 40 coffees that would have left. Here is part of that diff, trimmed and with short entries joined onto one line:

```json
{
 "old": "20261222T042623-f64b12",
 "new": "20261222T042700-681897",
 "new_passed": false,
 "failing": ["test.coffeedata.catalog_volume_vs_last_build"],
 "tests": {"test.coffeedata.catalog_volume_vs_last_build": "pass -> fail"},
 "coffees": {"coffees_new": 0, "coffees_gone": 40, "delisted": 0, "relisted": 0}
}
```

## A Hugging Face dataset as the floor

Underneath all of this is a Hugging Face dataset, used as storage rather than as a place to share a model. I chose it because Claude recommended it and it was free, and it's far less to deal with than the Terraform on GCP that a few of my projects need. It behaves like a git repository for files: every write is a commit, commits can be tagged, a repository can be private, and DuckDB reads `hf://` paths directly. coffee-data-tracker's main lake is a private dataset. Each weekly step stages its files and publishes them in one commit, and a publish retries with backoff so a dropped connection doesn't lose a step's work. Bag photos, accounts, importers' offer lists and anonymous usage events each go to a private dataset of their own, and dbt never reads the accounts.

[health-data-registry](https://github.com/jtouley/health-data-registry), the MCP server for public infectious disease data I wrote about in [December]({{ site.baseurl }}{% post_url 2026-12-19-building-health-data-registry-a-governed-zero-hallucination-mcp-server-for-public-health-data %}), publishes its open data release to a public dataset. Here is its root and its tags, read with the Hugging Face API on December 22, 2026:

```python
>>> from huggingface_hub import HfApi
>>> api = HfApi()
>>> [f.path for f in api.list_repo_tree("jtouley/health-data-registry", repo_type="dataset")]
['cdc_haicviz_cdi', 'cdc_nhsn_ar_hai', 'cdc_nndss_weekly', 'cdc_respnet', 'census_county_pop',
 'who_gho_tb_incidence', '.gitattributes', 'CHANGELOG.md', 'README.md', 'manifest.json']
>>> [t.name for t in api.list_repo_refs("jtouley/health-data-registry", repo_type="dataset").tags]
['release-2026-11-24', 'release-2026-11-25']
```

Each release is one commit with a `manifest.json` that lists every file's sha256 and row count, tagged `release-<run date>`. A tag is never moved or deleted; a correction for the same run date is a new release under `release-<run date>.2`, so a study can pin the week it used and trust that the pin still means what it meant. Sources whose terms forbid redistribution get one private dataset each, so each can be deleted on its own. Before any upload to one, a guard checks that Hugging Face reports the repository private and refuses otherwise, because `hf upload --private` is ignored for a repository that already exists.

content-engine, a private MCP server of mine that turns the work in my repositories into drafts for this blog and LinkedIn, backs up its own state the same way. Its repository snapshots and the history of how my LinkedIn posts performed go to a private dataset. LinkedIn's numbers come back as today's totals, so the dataset is the one place their history survives. A backup only ever adds a file, so no earlier one can be overwritten or removed. The publish step refuses a dataset that isn't private and scans every file for anything that looks like a secret before it sends it. A new session starts empty and restores from the dataset.

## What this doesn't give you

DuckDB is a library writing one file in one process, so there is one writer at a time. coffee-data-tracker's scheduled enrichment and build each wait until the job before them is done. The fallback, a GitHub Actions workflow I start by hand, runs in a concurrency group named `lake` with `cancel-in-progress` off, so two copies of it never write to the lake at once:

```yaml
concurrency:
  group: lake
  cancel-in-progress: false
```

That's the right size for one person's weekly batch and the wrong size for a team writing all day.

A Hugging Face dataset isn't a database. There are no transactions across datasets, so deleting one person's data on request is one commit per dataset, and the main and photo datasets' version history still holds the old commits. The privacy policy says so. DuckDB fails on a glob over a folder the dataset doesn't have yet, so the dbt macro reads only the folders the remote has. Every read and write crosses the network and can be rate limited, which is why publishes retry. A private dataset is still on someone else's infrastructure, and access to it comes down to a token.

The contract check also runs in one direction. Every rule must name a test that exists, but the contract test doesn't flag a dbt test that no rule names, and nothing compares a rule's severity with its test's configured severity, even though the two agree today.

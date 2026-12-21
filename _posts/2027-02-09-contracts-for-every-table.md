---
layout: post
title: "Contracts for Every Table, Enforced by Tests (ODCS + ODPS Inside an AI Tool)"
date: 2027-02-09
description: "Treating an AI tool's internal state as a data product: an ODCS contract on every table, an ODPS file for what it serves, and a test that fails when either falls behind."
categories: data ai engineering
image: https://jtouley.github.io/my-blog/assets/images/every-table-gate.png
---

Most data contracts guard a border. A team writes one for the table another team consumes, the one that feeds a dashboard or goes out in an export, and the tables behind it stay undocumented because nobody outside ever reads them.

AI tools quietly move that border. An agent connected to a tool through MCP reads whatever the tool hands it, and a lot of that comes from the tool's own bookkeeping: queued drafts, approvals, snapshots of how a post performed, the evidence behind a claim. None of it was written for a consumer, so nothing says what a column means. An agent that meets an empty `impressions` count has to guess whether it means zero or "the provider didn't say."

I build a private MCP server called content-engine, which turns the work in my repositories into drafts for this blog and for LinkedIn. It keeps a SQLite store for its own state and a DuckDB lake, built with dbt, for analysis. Every one of those tables has an ODCS data contract with every column described, one ODPS file says which tables the tool serves and which are internal, and a test fails when any of that falls behind the code. content-engine has no hosted CI yet, so that test runs with its unit suite; my two public projects run the same kind of checks in CI on every pull request, and they come later in this post.

The idea underneath all of it is to treat an AI tool's internal state as a data product, with the same contracts, ports and gates I'd put on a table I publish.

## A contract for every table, including the boring ones

The store is the part nobody would think to contract. Its tables record who is calling the engine, which revision was approved for which destination, each observation of a post's results, and the full-text index over the evidence. As of December 2026 there are 38 of them, and each has a contract in `contracts/store/` with its columns, types, keys and relationships taken from the migrations. Every one of those files opens with the same instruction: change the migration first, then the contract. Here is one of them, the table that holds each observation of a post's results, beside the two other files that describe it.

![Three-step card titled "The measurement table, as three files describe it". Step 1, its ODCS contract in contracts/store/measurement.odcs.yaml: the table's id, a one-line purpose saying each row is one observation of a post's results with missing counts left null, and the impressions column, an optional integer whose description says it is the provider's count of views and stays null when the provider gave none. Step 2, its ODPS port in contracts/content-engine.odps.yaml: the port store-measurement, of type internal, at version 1.0.0, pointing at that contract by its id. Step 3, its semantic model in semantic/post_metrics.yaml: the four store tables it reads, measurement first; impressions declared as a count measure; and a completeness rule that leaves out any snapshot carrying engagement counts without impressions. Footer: excerpts from content-engine at 05ad96a, December 21, 2026, long lines wrapped and keys between them cut; tests/test_contract_coverage.py checks that the three agree with each other and with the migrations.](https://jtouley.github.io/my-blog/assets/images/every-table-three-files.png)

The lake was contracted before the store. Every raw file it reads has a contract in `contracts/raw/`, every dbt model has one in `contracts/models/`, and the dbt SQL is generated from those contracts. I wrote about that generator in [Contracts That Write the Pipeline]({% post_url 2027-01-12-contracts-that-write-the-pipeline %}), so I won't repeat it here.

I used [ODCS](https://bitol-io.github.io/open-data-contract-standard/latest/), the Open Data Contract Standard, because I've hand-rolled contract formats before and there's no reason to reinvent the wheel when a shared standard goes further. The v3.2.0 release also added a context section, which puts much of what I'd want from a semantic layer inside the contract itself.

## ODPS says what the tool serves

ODCS describes a table. Its sibling from the same Bitol project, the [Open Data Product Standard](https://bitol-io.github.io/open-data-product-standard/latest/), describes the product a set of tables makes up: what comes in, what goes out, and under which contract.

content-engine's product file, `contracts/content-engine.odps.yaml`, has an input port for each source the engine reads, from AI-tool transcripts to Buffer's metrics API, and an output port for each mart, each naming its contract by `contractId`. The store's tables are in the same file as ports of type `internal`, served through the engine's tools only and never read around them. One file now lists every table the engine keeps, and one word on each port tells a reader whether it's meant to be consumed.

The port is the only link between product and contract, and it runs one way. ODCS used to carry a `dataProduct` field pointing back at the product, and v3.1.0 deprecated it, so the port's `contractId` and `version` carry the whole relationship.

## A test that fails when a contract falls behind

A contract nobody checks falls behind the first time someone adds a column. `tests/test_contract_coverage.py` is what keeps these current. It builds the store by running every migration against an empty in-memory database, then compares what it finds with the contracts. It fails when:

* a store table has no contract, or a contract describes a table that doesn't exist;
* a contract's columns, required flags or primary key differ from the migrated schema;
* a dbt model has no contract;
* any table or column in any contract has an empty description, or one still holding a placeholder;
* a mart has no ODPS output port or no semantic model;
* a semantic model points at a column that isn't in its table.

It runs in about a second, so there's no reason to skip it. Here is what happens when one sentence goes missing.

![Three-step card titled "Blank one column's description, and the suite goes red". Step 1, in contracts/store/measurement.odcs.yaml, a table of the MCP server's own store, the one-sentence description of the impressions column is replaced with an empty string. Step 2, run the coverage test: "uv run python -m unittest tests.test_contract_coverage" prints "..F....", then "FAIL: test_every_property_says_what_it_means", "AssertionError: Lists differ: ['measurement.odcs.yaml: impressions'] != []", "Ran 7 tests in 0.955s" and "FAILED (failures=1)". Step 3, put the sentence back with "git checkout contracts/store/measurement.odcs.yaml" and run the test again: "Ran 7 tests in 0.879s", "OK". Footer: real output, December 21, 2026, in a scratch clone of content-engine at 05ad96a; one edit to the contract, the test, then the edit reverted and the test run again; nothing was committed.](https://jtouley.github.io/my-blog/assets/images/every-table-gate.png)

The failure names the file and the column, which is all I need to fix it. Adding a table works the same way: a new migration fails the suite until its contract exists, and a new mart fails it until it has a port and a semantic model.

## Why an agent needs the boring tables described

The tools are what an agent actually talks to, and they build their answers from these definitions. The metrics come from Buffer, which reports zero reactions and zero comments, and no impressions at all, for a post it has nothing on. Those zeros stand for missing data, and the store's contract and semantic model treat them that way: a missing count stays null, and a snapshot carrying engagement counts without impressions is left out of everything counted as measured. A tool reading `measurement` applies both rules before a number reaches the model, so the agent never has to decide what an empty cell means. A column without a description is a column the agent would have to interpret on its own, and the coverage test makes sure there aren't any.

## The same pattern in two public projects

[health-data-registry](https://github.com/jtouley/health-data-registry) is an open-source MCP server that answers clinicians' questions from CDC, WHO and other public data. It's moving to ELT, and its proposed architecture, ADR 0020, puts a contract at every layer between the publisher's bytes and the answer.

![Card titled "A contract at every layer, from the publisher's bytes to the data product", from health-data-registry's ADR 0020, status Proposed. Four layers, top to bottom. Raw, the publisher's bytes and records exactly as sent: contract, the loose raw contract, _raw_sources.yml; checks, each sha256 matches its object. Silver, typed, keyed, total rows flagged, labels mapped: contract, each stg_* and int_* model's ODCS contract; checks, ODCS quality rules, key uniqueness, fill rates, reconciliation with raw. Marts, conformed dims and one fact per published dataset: contract, each dim_* and fct_* model's ODCS contract; checks, everything silver has, plus product tests. Data products, curated views over the facts, one per ODPS output port: contract, the port's ODPS entry and the view's ODCS contract; checks, the mart's checks, plus the port's own product tests. Footer: from docs/adr/0020-contracted-layers-ontology-router.md in health-data-registry at 925fbe2, shortened; topic products already in contracts/products/, checked by tests/test_product_views.py.](https://jtouley.github.io/my-blog/assets/images/every-table-layers.png)

The top layer is already partly built. Each clinical topic has its own ODPS file in `contracts/products/`, such as `sti.odps.yaml`, whose output ports are views generated over the marts. `product.py` reads those files, and `tests/test_product_views.py` checks that every port is a view at its contract's version. The registry's hub has a product file of its own, and `test_real_product_file_matches_catalog_and_contracts` checks that every output port names the version of the contract it serves. When a pull request bumped five contracts to 0.1.1, the same pull request moved their five ports. When a later one bumped six ArboNET contracts and left the ports at 0.1.0, the test failed in CI and the fix went into that pull request before it merged.

The next step is accepted in ADR 0022 but not built yet. Each output port will carry its frequency and latency as ODPS `sla` items generated from the contract, the release manifest will carry the observed values, and the data product will never state a date of its own.

[coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker), my weekly record of US specialty coffee roasters' catalogs, checks its files against the standards themselves. Its `tests/test_contracts.py` validates the ODCS contract and the ODPS file against Bitol's published JSON schemas, copied into the repository byte for byte with the upstream commit and sha256 recorded, so the test runs offline. It also feeds the validator a document with a bogus `apiVersion` to prove it catches one. And it pins the link between product and contract in three lines:

```python
def test_the_product_serves_this_contract():
    # The ODPS output port is the only link between product and contract: ODCS deprecated dataProduct in v3.1.0.
    assert [p["contractId"] for p in ODPS["outputPorts"]] == [ODCS["id"]]
    assert [p["version"] for p in ODPS["outputPorts"]] == [ODCS["version"]]  # a breaking change bumps both
    assert "dataProduct" not in ODCS
```

CI runs it on every pull request. content-engine's schemas are copies of coffee-data-tracker's, and its lake tests check its contracts and product file against them the same way.

## What it doesn't prove

The coverage test proves a description exists, and says nothing about whether it's any good. "The row's opaque id" passes, and so would a vague sentence on a column that deserves a paragraph. Reviewing what each description says is still my job.

The ODPS file in content-engine describes ports that only my own tools and tests read. Nobody discovers the product through it, because the repository is private. In health-data-registry, ADR 0020 is still a proposal, and the topic products cover a handful of clinical topics, with more sources joining as they merge.

For now, the next table I add to content-engine's store fails the suite until it has a contract, a port and a sentence for every column, and the checks in my two public projects already fail a pull request in CI when a port and its contract disagree.

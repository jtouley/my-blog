---
layout: post
title: "Contracts for Every Table, Enforced in CI (ODCS + ODPS Inside an AI Tool)"
date: 2027-02-09
description: "Treating an AI tool's internal state as a data product: an ODCS contract on every table, an ODPS file for what it serves, and a test that fails when either falls behind."
categories: data ai engineering
theme: data-contracts
series: Data contracts
image: https://jtouley.github.io/my-blog/assets/images/every-table-gate.png
---

Most data contracts guard a border. A team writes one for the table another team consumes, the one that feeds a dashboard or goes out in an export, and the tables behind it stay undocumented because nobody outside ever reads them.

AI tools quietly move that border. An agent connected to a tool through MCP reads whatever the tool hands it, and a lot of that comes from the tool's own bookkeeping: queued drafts, approvals, snapshots of how a post performed, the evidence behind a claim. None of it was written for a consumer, so nothing says what a column means. An agent that meets an empty `impressions` count has to guess whether it means zero or "the provider didn't say."

I build a private MCP server called content-engine, which turns the work in my repositories into drafts for this blog and for LinkedIn. It keeps a SQLite store for its own state and a DuckDB lake, built with dbt, for analysis. Every one of those tables has a data contract in [ODCS](https://bitol-io.github.io/open-data-contract-standard/latest/), the Open Data Contract Standard, with every column described. One file in ODPS, the Open Data Product Standard, says which tables the tool serves and which are internal. A test fails when any of that falls behind the code, and a CI workflow runs it with the rest of the unit suite on every push and pull request. My two public projects run the same kind of checks in their CI.

I treat an AI tool's internal state as a data product, with the same contracts, ports and gates I'd put on a table I publish.

*This is the fourth of five posts on data contracts, after [One Metric, One Definition]({{ site.baseurl }}{% post_url 2027-02-02-one-metric-one-definition %}) (Tuesday, February 2). In the last one, "The Contract Decides What Ships" (Thursday, February 11), the contract holds back a bad build.*

## A contract for every table, including the boring ones

The store is the part nobody would think to contract. Its tables record who is calling the engine, which revision was approved for which destination, each observation of a post's results, and the full-text index over the evidence. As of December 28, 2026 there are 40 of them, and each has a contract in `contracts/store/` with its columns, types, keys and relationships taken from the migrations. Every one of those files opens with the same instruction: change the migration first, then the contract. Here is one of them, the table that holds each observation of a post's results, beside its port in the product file and its semantic model, the file that says how a tool reads it.

![Three-step card titled "The measurement table, as three files describe it". Step 1, its ODCS contract in contracts/store/measurement.odcs.yaml: the table's id, a one-line purpose saying each row is one observation of a post's results with missing counts left null, and the impressions column, an optional integer whose description says it is the times the post was shown, as the provider reported, and null when missing. Step 2, its ODPS port in contracts/content-engine.odps.yaml: the port store-measurement, of type internal, at version 1.0.0, pointing at that contract by its id. Step 3, its semantic model in semantic/post_metrics.yaml: the four store tables it reads, measurement first; impressions declared as a count measure; and a completeness rule that leaves out any snapshot carrying engagement counts without impressions. Footer: excerpts from content-engine at 05ad96a, December 21, 2026, long lines wrapped and keys between them cut; tests/test_contract_coverage.py checks the contract against the migrations and that the model's source tables exist; tests/test_lake.py checks that every store contract has an internal port.](https://jtouley.github.io/my-blog/assets/images/every-table-three-files.png)

The lake was contracted before the store. Every raw file it reads has a contract in `contracts/raw/`, the intermediate models and marts have theirs in `contracts/models/`, and the routine dbt SQL is generated from those contracts. I wrote about the same kind of generator in health-data-registry in [Contracts That Write the Pipeline]({{ site.baseurl }}{% post_url 2027-01-12-contracts-that-write-the-pipeline %}), so I won't repeat it here.

## ODPS says what the tool serves

ODCS describes a table. Its sibling, the [Open Data Product Standard](https://bitol-io.github.io/open-data-product-standard/latest/), comes from the same open-source project, Bitol. It describes the product a set of tables makes up: what comes in, what goes out, and under which contract.

content-engine's product file, `contracts/content-engine.odps.yaml`, has an input port for each source the engine reads, from AI-tool transcripts to Buffer's metrics API, and an output port for each mart, each naming its contract by `contractId`. The store's tables are in the same file as ports of type `internal`, served only through the engine's tools. One file now lists every mart and every store table, and one word on each port tells a reader whether it's meant to be consumed. For now those readers are my own tools and tests, because the repository is private.

The port is the only link between product and contract, and it runs one way. ODCS used to carry a `dataProduct` field pointing back at the product, and v3.1.0 deprecated it, so the port's `contractId` and `version` carry the whole relationship.

## A test that fails when a contract falls behind

A contract nobody checks falls behind the first time someone adds a column. `tests/test_contract_coverage.py` is what keeps these current. It builds the store by running every migration against an empty in-memory database, then compares what it finds with the contracts. It fails when:

* a store table has no contract, or a contract describes a table that doesn't exist;
* a contract's columns, required flags or primary key differ from the migrated schema;
* a dbt model has no contract;
* any table or column in any contract has an empty description, or one still holding a placeholder;
* a mart has no ODPS output port or no semantic model;
* a semantic model points at a column that isn't in its table.

It runs in a few seconds, so there's no reason to skip it. Here is what happens when one sentence goes missing.

![Three-step card titled "Blank one column's description, and the suite goes red". Step 1, in contracts/store/measurement.odcs.yaml, a table of the MCP server's own store, the one-sentence description of the impressions column is replaced with an empty string. Step 2, run the coverage test: "uv run python -m unittest tests.test_contract_coverage" prints "..F....", then "FAIL: test_every_property_says_what_it_means", "AssertionError: Lists differ: ['measurement.odcs.yaml: impressions'] != []", "Ran 7 tests in 0.955s" and "FAILED (failures=1)". Step 3, put the sentence back with "git checkout contracts/store/measurement.odcs.yaml" and run the test again: "Ran 7 tests in 0.879s", "OK". Footer: real output, December 21, 2026, in a scratch clone of content-engine at 05ad96a; one edit to the contract, the test, then the edit reverted and the test run again; nothing was committed. On main, the ci workflow in .github/workflows/ci.yml runs this test with the unit suite on every push and pull request, green at 74d0eeb.](https://jtouley.github.io/my-blog/assets/images/every-table-gate.png)

The failure names the file and the column, which is all I need to fix it. Adding a table works the same way: a new migration fails the suite until its contract and its internal port exist, and a new mart fails it until it has a port and a semantic model.

## Why an agent needs the boring tables described

The tools are what an agent actually talks to, and they build their answers from these definitions. Buffer, where my metrics come from, reports zero reactions and comments, and no impressions at all, for a post it has no data on. The engine stores every count in a snapshot like that as null, and the description of each count in `measurement` says null means missing, so the agent never has to decide what an empty cell means. A column without a description is a column the agent would have to interpret on its own, and the coverage test makes sure there aren't any.

## The same pattern in two public projects

The idea holds outside a private store. [health-data-registry](https://github.com/jtouley/health-data-registry), an open-source MCP server that answers clinicians' questions from CDC, WHO and other public data, runs the same kind of checks. Its topic products are already ODPS files whose ports are views over the marts, and a test checks that every port in the registry's product file names the version of the contract it serves. When a pull request bumped six contracts for ArboNET, CDC's surveillance system for viruses spread by mosquitoes and ticks, and left their ports at 0.1.0, that test failed in CI and the fix went in before the merge. The project is also moving to ELT under a proposed architecture, ADR 0020, that puts a contract at every layer from the publisher's bytes to the answer. As of December 28, 2026, that ADR is still a proposal and there are nine topic products, with more sources joining as they merge.

[coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker), my weekly record of US specialty coffee roasters' catalogs, validates its contract and product file against Bitol's published JSON schemas, copied into the repository so the test runs offline. A second test pins the link between product and contract, and CI runs both on every pull request:

```python
def test_the_product_serves_this_contract():
    # The ODPS output port is the only link between product and contract: ODCS deprecated dataProduct in v3.1.0.
    assert [p["contractId"] for p in ODPS["outputPorts"]] == [ODCS["id"]]
    assert [p["version"] for p in ODPS["outputPorts"]] == [ODCS["version"]]  # a breaking change bumps both
    assert "dataProduct" not in ODCS
```

content-engine's schemas are copies of coffee-data-tracker's, and its lake tests check its contracts and product file against them the same way.

## A test can't tell a good description from a bad one

The coverage test proves a description exists, and says nothing about whether it's any good. "The row's opaque id" passes, and so would a vague sentence on a column that deserves a paragraph. Reviewing what each description says is still my job.

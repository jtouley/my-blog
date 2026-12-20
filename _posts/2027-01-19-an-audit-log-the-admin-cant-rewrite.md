---
layout: post
title: "An audit log the admin can't rewrite: the control plane behind coffee-data-tracker"
date: 2027-01-19
description: "How an append-only Postgres trigger, a same-route rule for scripts and people, fail-closed writes and one shared Terraform guard keep an owner's switches auditable and reversible."
categories: data ai engineering
---

Every week, coffee-data-tracker reads the online stores of US specialty roasters and turns what it finds into a published catalog. A classifier decides what counts as coffee, and sometimes it is wrong. So the project has an admin site where one person, the owner, can overrule it: keep a product the classifier dropped, drop one it kept, flag a store as not a roaster, switch a crawl off, publish a release, roll one back.

That list is a set of switches that change what the public sees. I hate things that can be edited directly, and I love a good CLI or a wrapper, so I wanted every one of those switches to leave a record I could not quietly rewrite later. This post is about the control plane that does that, and about the rule in the repo that keeps even my own scripts honest. The code is at [coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker).

## The audit trail refuses to be edited

The control plane is a Postgres database. It holds the audit log, the owner's decisions, the job runs the admin started, the snapshots and drafts a release is built from, and the idempotency keys. Every one of those tables is append-only, and the enforcement lives in the database rather than in application code. The first migration creates one trigger function and attaches it to all eight tables:

```sql
create function control.append_only() returns trigger language plpgsql as $$
begin
    raise exception 'control.% is append-only', tg_table_name;
end $$;
```

A loop in the same migration attaches it with `before update or delete or truncate on control.%I for each statement`, so a `TRUNCATE` is refused too, which a row-level trigger would have missed. A test in `tests/test_admin_actions.py` runs an `UPDATE`, a `DELETE` and a `TRUNCATE` against the audit table, plus deletes against several of the later tables, and expects each to fail with a message matching `append-only`. I would rather find a table without its trigger from a test than from a gap in the log.

Append-only changes how you build everything else. A decision cannot be edited, so a decision is a stream of events: one row for `approved`, and later a row for `reverted` if I change my mind. The latest event per product is the effective one. Undo is a new row, not a deletion, which means the history of a mistake is as complete as the history of a success. Keyword filters work the same way.

## One route, whoever calls it

The rule I care most about is a short one in `CLAUDE.md`, the file the coding agents working in this repo read first. Crawl on/off, chain and not-a-roaster flags, decisions, rule settings, approvals, publishes and rollbacks are the owner's switches, and the rule says to change them only through the admin's API routes, "whether by hand or by script. A script calls the same authenticated route a person would." It forbids editing a CSV, a dbt seed, the control-plane database or the lake, and it says a pull request that removes or reclassifies a roaster or coffee that way is wrong whatever its evidence.

If no route does what a change needs, the rule says to build one, and it spells out what a route is: a service function with its guards, one audit row per change, a way to reverse it, and the API route on top. That is the whole contract. A one-off cleanup script gets no side door. The audit log is complete because there is nowhere else to make the change. The rule is written for agents too: one that finds a mislabeled roaster is told to record what should change and hand it to the owner rather than work around a missing API.

The admin's own interface follows the same idea. The design doc has a section titled "Five pages, one way to do each task": a job starts only from the Jobs page, a decision is made only in the Catalog, and a release changes only on the Release page. Other pages link into those, prefilled, and never grow a second button. I think a team or a person should pick one way to do a thing and commit to it, even when many ways exist.

## A write that can't be recorded doesn't happen

Each write in `admin/writes.py` is checked first and refused with every reason it fails, not just the first. It is then recorded in the control plane in the same transaction as its effect. If the database can't record it, the transaction rolls back, and the route answers 503 with a plain sentence:

```text
The control plane couldn't record this, so nothing was done. Try again shortly.
```

The mechanism is small. `ControlPlane.tx()` wraps a block in a transaction and converts any database or connection error into a `ControlPlaneError`; anything else the block raises, such as a refusal, passes through after the rollback. The exception's docstring states the policy: nothing is started, decided or published without its audit row.

Each write also carries an idempotency key. The write takes an advisory lock on the key, looks the key up in `control.idempotency`, and if it finds a first answer it returns that instead of acting twice. The route namespaces the key with the request path, so one write's key can never replay another write's answer. A double-clicked button or a retried request acts once.

Concurrency is handled with a stale-view check. The Catalog page records which decision it showed for each product, and `decide()` compares that against the latest event while holding a lock. If another tab decided in between, the whole write raises `Conflict` and the route returns 409 with "reload and decide again". The test submits a second decision from a view that predates the first and asserts the 409.

Connecting uses no password at all. In production the control plane is Cloud SQL for PostgreSQL reached through the Cloud SQL Python Connector with IAM database authentication: the admin's service account is the database user, and the connector fetches a short-lived certificate and token. The docs say it plainly, "there is no password anywhere", so there is nothing to rotate.

## Confirm screens that count

Publishing is the write with the largest blast radius, so it has the most guards. A draft is built from an immutable snapshot of the effective decisions, and Publish is refused until, among other checks, the draft build passed and the served release is still the one the draft was built against. When more than 50 public rows would leave, the owner has to type the number. In the code it is a constant, `TYPE_OVER = 50`, and the refusal is a sentence:

```python
if ready.needs_count and str(typed or "").strip() != str(ready.removed):
    refusals.append(f"{ready.removed} public rows leave: type that number to publish")
```

A refusal is itself written to the audit log with the outcome `refused`, so the log shows what was blocked as well as what went through. The test lowers the threshold with `monkeypatch`, types the wrong count and gets a 409, then types the right one and gets a 200. The design doc says the confirm step states exactly what happens, with the Cloud Run job and its arguments as they will run and each refusal in words, and the confirm button stays off while anything refuses.

Rollback has its own guard. Only a passing release that was served before can be served again, and the release being served right now is refused.

## The same guard in CI and in my shell

The infrastructure side uses the same philosophy. `scripts/tf_plan_guard.py` reads the JSON from `terraform show -json` and runs seven named guards: nothing is destroyed or replaced, Shopify's network path and the jobs that use it are unchanged, the ingest and app images are pinned by digest, no workload identity pool or grant on one changes, and the deploy, plan and apply accounts keep their trust. Its docstring says that CI (`terraform-plan.yml` and the apply workflow) and the owner's shell run the same file. It uses only the standard library and runs as `python3 -I`, so there is no install step to drift.

Because the repository is public and a Terraform plan can contain variables in clear, the script prints only fixed text, guard names, file and line, and resource addresses. A value that looks like a variable, an egress IP or a `TF_VAR_*` environment value is refused, and if the plan can't be scrubbed, `render` prints nothing and exits with 2.

The apply workflow saves the plan and shows its SHA-256 before the approval. The apply job waits at the `terraform-apply` environment, then downloads the saved plan and stops with "Nothing was applied" if the hash differs from the one shown, or if the state changed after the plan was made. A weekly drift workflow starts a plan-only run and fails if the plan differs; it alerts and never applies. The test file for the guard has 61 test functions.

## What it doesn't do

The control plane is built for one owner. The admin is described as the owner's command center behind passkey sign-in, and the docs and code describe no second approver or review step between the owner and a publish. The typed count is a speed bump for that one person, not a second pair of eyes.

It is also off right now. The admin README says "For now the control plane is off" (`admin_control_plane = false`): a break-glass apply on 2026-12-11 created the Cloud SQL instance and its buckets outside the pipeline's reach, every plan failed afterward, and Terraform now forgets them with `removed` blocks until the bootstrap grants and import blocks exist. The tests run against a local Postgres. Turning the hosted control plane back on needs those grants and imports first.

Atomicity has one honest gap. Starting a Cloud Run job happens outside the database, so the audit row can't share a transaction with it. The code records the start in a new transaction if the first commit fails, and if that fails too it raises `StartedUnrecorded`, which names the executions and logs an ERROR for the alert to catch. That is a detectable gap, not a closed one.

Last, the admin never writes the lake. Only the pipeline's Cloud Run jobs do, so every change takes a draft, a build and a publish before anyone sees it.

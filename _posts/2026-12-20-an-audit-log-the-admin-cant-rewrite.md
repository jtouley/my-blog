---
layout: post
title: "An audit log the admin can't rewrite: the control plane behind coffee-data-tracker"
date: 2026-12-20
description: "How an append-only Postgres trigger, a same-route rule for scripts and people, fail-closed writes and one shared Terraform guard keep my switches auditable and reversible."
categories: data ai engineering
theme: pipelines-and-storage
---

Every week, coffee-data-tracker reads the online stores of US specialty roasters and turns what it finds into a published catalog. A classifier decides what counts as coffee, and sometimes it's wrong. So I built an admin site where I can overrule it: keep a product the classifier dropped, drop one it kept, flag a store as not a roaster, switch a crawl off, publish a release, or roll one back.

Every one of those switches changes what the public sees. I don't trust direct edits to production state, and I'd much rather put a CLI or API wrapper in front of a mutation than touch a table by hand—so I wanted every switch to leave a record I couldn't quietly rewrite later. This post is about the control plane that enforces that, and the rule in the repo that keeps my own scripts and coding agents honest. The code is at [coffee-data-tracker](https://github.com/jtouley/coffee-data-tracker).

## The audit trail refuses to be edited

The control plane is a Postgres database. When hosted, it runs on Cloud SQL with IAM database auth via the Python Connector, so there's no password to rotate. It holds the audit log, my decisions, the job runs I've kicked off, the snapshots and drafts a release is built from, and the idempotency keys. Every one of those tables is append-only, enforced in the database rather than in application code. The first migration creates one trigger function and attaches it to all eight tables:

```sql
create function control.append_only() returns trigger language plpgsql as $$
begin
    raise exception 'control.% is append-only', tg_table_name;
end $$;
```

A loop in the same migration attaches it with `before update or delete or truncate on control.%I for each statement`, so a `TRUNCATE` is refused too, which a row-level trigger would have missed. A test in `tests/test_admin_actions.py` runs an `UPDATE`, a `DELETE` and a `TRUNCATE` against the audit table, plus an `UPDATE` or a `DELETE` against six of the other tables, and expects each to fail with a message matching `append-only`.

Append-only changes how you build everything else. A decision cannot be edited, so a decision is a stream of events: one row for `approved`, and later a row for `reverted` if I change my mind. The latest event per product is the effective one. Undo is a new row, not a deletion, which means the history of a mistake is as complete as the history of a success. Keyword filters work the same way.

![A psql session against the control plane. An UPDATE and a DELETE on control.decisions for decision d-20261220210854-7ab5ab each fail with "ERROR: control.decisions is append-only" (context: PL/pgSQL function control.append_only() line 3 at RAISE), and TRUNCATE control.audit fails with "ERROR: control.audit is append-only". Then POST /api/decisions/d-20261220210854-7ab5ab/undo with the reason "changed my mind". Afterwards control.decisions holds two rows for that decision: seq 1, approved, product c1, exclude, "a drink mix"; and seq 2, reverted, c1, exclude, "changed my mind".](https://jtouley.github.io/my-blog/assets/images/control-plane-append-only.png)

## One route, whoever calls it

The rule I care most about is a short one in `CLAUDE.md`, the file coding agents read first when working in this repo. Crawl on/off, chain and not-a-roaster flags, decisions, rule settings, approvals, publishes, and rollbacks are all state switches, and they only change through the admin's API routes—"whether by hand or by script. A script calls the same authenticated route a person would."

Editing a CSV, a dbt seed, the control-plane database, or the lake directly is off limits. A pull request that removes or reclassifies a roaster or coffee that way is wrong, regardless of the evidence behind it. If no route exists for a change I need, the contract is to build one: a service function with its guards, one audit row per change, a way to reverse it, and the API route on top. One-off cleanup scripts get no side door. The audit log stays complete as long as every change goes through a route. That applies to agents too: if an agent spots a mislabeled roaster, it records what should change and hands it to me instead of working around a missing route.

The admin UI follows the same constraint across all eight pages: one write path per task. Decisions from the Catalog or Queue hit the same write, jobs go through the same route and confirm step, and releases only change on the Release page. Other pages link into those, prefilled, instead of growing duplicate buttons.

## A write that can't be recorded doesn't happen

Every write in `admin/writes.py` is validated up front and refused with every reason it fails, not just the first. Once it passes, the mutation and its audit row run inside the same Postgres transaction via `ControlPlane.tx()`. If the database can't record the write, the transaction rolls back and the route returns a 503 that says nothing was done.

That handles a database failure, but two other things can still corrupt an append-only log in flight: retries and stale tabs. Both are handled inside the same write path:

- **Retries (idempotency):** Each write carries an idempotency key namespaced to the request path. The write takes an advisory lock on the key, checks `control.idempotency`, and returns the stored response if it's already there. A double-clicked button or retried request acts once, and one endpoint's key can never replay another's answer.
- **Stale tabs (optimistic concurrency):** The Catalog page tracks which decision it rendered for each product, and `decide()` compares that against the latest event while holding a lock. If another tab decided in between, the write raises `Conflict` and returns a 409 ("reload and decide again")—covered by a test that submits a decision from a stale view.

![One decision through the admin's write path. The Catalog sends POST /api/decisions with key k1, action exclude, kind coffee_id, reason "a drink mix", product c1 and seen c1: null. Inside ControlPlane.tx(), one Postgres transaction inserts the decision into control.decisions, the audit row (decide, coffee_id:c1, ok) into control.audit and the key /api/decisions:k1 into control.idempotency. Four answers can come back: 200 with the new decision id when all three rows commit; 200 with the same stored answer when the same key is sent again, with nothing written twice; 409 "1 of these changed since the page was loaded: reload and decide again" from a second tab loaded before the first decision; and 503 "The control plane couldn't record this, so nothing was done. Try again shortly." when the database can't be reached.](https://jtouley.github.io/my-blog/assets/images/control-plane-write-path.png)

## Confirm screens that count

Publishing has the largest blast radius, so it gets the most guards. A draft is built from an immutable snapshot of the effective decisions, and Publish is refused until, among other checks, the draft build passed and the served release is still the one the draft was built against.

When more than 50 public rows would leave (`TYPE_OVER = 50`), I have to type the exact count to confirm:

```python
if ready.needs_count and str(typed or "").strip() != str(ready.removed):
    refusals.append(
        f"{ready.removed} public rows leave: type that number to publish"
    )
```

A refusal is written to the audit log with the outcome `refused`, so the log captures what got blocked alongside what went through. The test lowers the threshold with `monkeypatch`, submits the wrong count to verify the 409, then submits the right one for a 200. The confirm screen spells out what is about to happen—the Cloud Run job, its exact arguments, and every refusal in plain text—and keeps the confirm button disabled while any of those refusals is active. A wrong count is caught when I click: the button stays red, and all I get is the hint in the picture below.

![The admin's Publish confirm sheet, as the admin's own markup and CSS draw it: "Publish build 20261105T120000-cccccc? The publish job serves it: marts, the release pointer and serving_log, then the lake upload. The site follows from the served release." A reason field reads "publish draft-20261220210854-31ee9e", the field labeled "Type 1 to confirm" holds 2, and a red hint says "Type 1 to confirm." above the Publish and Cancel buttons. Below it, a script posts the same route, POST /api/drafts/draft-20261220210854-31ee9e/publish with typed "2", and gets a 409: detail "Refused.", reasons "1 public rows leave: type that number to publish", overridable false. The audit log records it as publish, draft-20261220210854-31ee9e, refused. From the repo's test, which lowers TYPE_OVER from 50 to 0 so that one leaving row asks for the count.](https://jtouley.github.io/my-blog/assets/images/control-plane-publish-confirm.png)

Rollback has its own guard: only a passing release that was served before can be served again, and rolling back to the release currently being served is refused.

## The same guard in CI and in my shell

The same rule—one path, same guards whether a human or automation runs it—applies to the infrastructure. `scripts/tf_plan_guard.py` inspects `terraform show -json` and enforces seven named guards (nothing destroyed or replaced, images pinned by digest, workload identity and deploy-account trust untouched, Shopify's network path unchanged). Both GitHub Actions and my local shell run the exact same file using only the standard library under `python3 -I`, so there's no install step to drift, backed by 61 unit tests.

![A terminal run of python3 -I scripts/tf_plan_guard.py check on the repo's test plan fail_delete_replace.json. The first line is "FAIL no-delete-or-replace: google_storage_bucket.ingest_staging", then six PASS lines for the other guards: shopify-network-path, shopify-jobs-network, ingest-image-pinned, app-image-pinned, workload-identity and guarded-accounts. The guard exits 1.](https://jtouley.github.io/my-blog/assets/images/control-plane-plan-guard.png)

Because the repo is public and Terraform plans can leak clear-text variables, the guard only prints fixed text, guard names, file/line, resource addresses and the names of attributes that change. If an address contains a variable's value, it prints none of the plan and exits 2. From there, the apply workflow saves the plan, prints its SHA-256 before manual approval, and aborts with "Nothing was applied" if the hash or state drifted in between. A weekly plan-only workflow alerts on drift and never applies.

## What it doesn't do

This control plane is built for a single operator. The admin sits behind passkey sign-in with no second approver or review step between me and a publish. Typing the row count is a speed bump for one person, not a second pair of eyes.

The trigger has a limit too. It refuses `UPDATE`, `DELETE` and `TRUNCATE`, but a table's owner can drop it, and the hosted admin's own database user owns these tables.

When I published this, the hosted control plane was turned off (`admin_control_plane = false`). A break-glass apply on 2026-12-11 had created the Cloud SQL instance and its buckets outside the pipeline's reach, which broke every plan afterward, so `removed` blocks took them out of Terraform's state without deleting them. The grants and import blocks are in place now, and the hosted admin has been running since December 25, 2026. The tests still run against local Postgres.

Atomicity has one honest gap. Starting a Cloud Run job happens outside Postgres, so the audit row can't share a transaction with it. If the first commit fails, I record the start in a new transaction—and if that fails too, it raises `StartedUnrecorded`, which names the executions and logs an ERROR for the alert to catch. That is a detectable gap, not a closed one.

Last, the admin never writes the lake. Only the pipeline's Cloud Run jobs do, so every change takes a draft, a build and a publish before anyone sees it.

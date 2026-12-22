---
layout: post
title: "One Metric, One Definition: A Semantic Layer for an MCP Server"
date: 2027-02-02
description: "Two tools in my MCP server read the same posts from the same database and reported 0 and 35. The fix was a semantic layer with one reader, one default and a test that holds the definitions to the code."
categories: data ai engineering
---

Every team that has more than one dashboard has had the meeting where two of them disagree. Marketing's count of active users is higher than product's, and the next hour goes to discovering that one counts a login and the other counts a session. Both numbers were right, because each dashboard carried its own definition and nobody could see it from the number.

AI agents make that problem easier to miss. When an assistant answers a question by calling tools, every tool can carry its own definition in a default argument nobody reads, and the model has no way to notice that two answers were computed two ways. It reports both with the same confidence. The fix data teams found for dashboards, a semantic layer that defines each metric once, applies to an agent's tools too, and it only works if the code is forced to read it.

My own tooling had exactly this split. content-engine is a system I built that drafts my LinkedIn and blog posts from my notes and the public work behind them. It runs as an MCP server, the protocol that lets an assistant like Claude call a program's tools, and some of those tools read how my past LinkedIn posts performed. On one database, over the same posts, two of them disagreed: `get_theme_review` reported 0 measured posts and `get_context` reported 35.

![Same 50 posts, same database, two answers. The question: how did my LinkedIn posts do? Before, each tool brought its own default. get_theme_review used basis at_age, 168 hours, with a window from 168 to 204 hours, and found 0 measured posts, warning that no post had a snapshot at that age and suggesting the settled basis instead. get_context used basis settled, the latest snapshot at least 720 hours old, and found 35 measured posts. After, one definition every tool reads: the post metrics file declares bases with default settled, at_age at 168 hours with a window ratio of 1.214, and settled at 720 hours. get_theme_review with no basis given reads the default, basis settled at 720 hours, and finds 35. Real output from December 21, 2026, at content-engine commit 05ad96a.](https://jtouley.github.io/my-blog/assets/images/semantic-layer-split.png)

## How two correct queries disagree

Neither tool had a bug in its arithmetic. They disagreed about what "how did a post do" means, and that question has more than one honest answer.

A LinkedIn post's numbers keep moving for weeks, so comparing a three-day-old post with a three-month-old one is unfair to the new one. My engine offers two ways to line posts up, which it calls bases. Basis `at_age` reads every post at the same age, from the snapshot taken between day 7 and day 8.5 after it went out (168 hours, with a window to 204). Basis `settled` takes the latest snapshot of any post at least 30 days old (720 hours), when the counts have mostly stopped moving.

`get_theme_review` defaulted to `at_age`, while the performance section of `get_context` asked for `settled`. My history came in through Buffer, the scheduling service I post with, long after the posts went out, so no snapshot of an old post fell inside the day-7 window. One tool found nothing to measure and the other found 35 posts. Each was correct on its own terms, and an agent reading both had no way to tell that they had answered two different questions. When I asked the same tool for each basis in turn on the live database on December 21, 2026, it gave the same split.

## Where the definition lives now

The definitions now live in a folder of YAML files called `semantic/`, in the shape dbt's MetricFlow uses: entities (the things being measured), dimensions (what you slice by), measures (the raw columns) and metrics, each metric with its aggregation spelled out. As of December 2026 there are 16 models in 8 files, covering my repositories, the engineering practices the engine finds in them, decisions, measurements, controls, post metrics and themes.

The post-metric model holds both bases as data, the age each one reads and which one is the default, written down once. It also states the rules a careless tool would get wrong:

| What the model declares | What no tool may do |
| --- | --- |
| The default basis is `settled` | Pick its own default |
| Engagement rate is the provider's figure, kept with its unit | Recompute it from the counts, or compare rates in different units |
| A post whose snapshot lacks impressions is incomplete | Put it in a cohort, a median or an example |
| A theme's lift is its median reactions minus the median for all posts, on the default basis | Measure a theme on another basis than the posts it is compared with |

This picks up where the previous post in this series left off. The newest version of ODCS, the open standard for data contracts, added a context section for telling AI systems how to use your data, and I think it brings the best parts of a semantic layer into the contract itself. A contract describes one table, though. A metric that two tools compute from that table needs one home above both of them, and in my engine that home is `semantic/`.

## One reader, so there is one answer

The YAML only matters if the code has to read it. The rule that makes the layer hold is that one module, `engine/application/semantic.py`, is the only path from those definitions to the tools. `get_theme_review`, `get_performance`, the performance section of `get_context` and `choose_format` all take their basis and age from it, and `find_story_leads` and `choose_format` take their theme comparisons from it.

![Saying nothing gets you the default, and a test pins the default. Step 1, every post-metric read goes through one function, post_basis in engine/application/semantic.py: it takes the basis asked for or the declared default, refuses a basis that isn't declared with INVALID_ARGUMENT, and returns the basis with its declared age in hours. Step 2, the YAML has to agree with the code's constants: test_one_definition_of_the_bases asserts that the at_age age and window ratio and the settled age in the semantic layer equal the domain module's DEFAULT_AGE_HOURS, WINDOW_RATIO and SETTLED_AGE_HOURS, and that the default is one of the known bases. The test run shows test_one_definition_of_the_bases, test_semantic_models_name_real_tables_and_columns and test_the_ontology_links_what_the_models_hold all ok. Code at content-engine commit 05ad96a; tests run December 21, 2026.](https://jtouley.github.io/my-blog/assets/images/semantic-layer-reader.png)

A caller can still ask for `at_age` by name, which is the right comparison for posts measured as they age. What a caller can no longer do is get a different answer by saying nothing. The performance section of `get_context` goes further: it calls the theme review itself with no arguments, so the two tools share one code path as well as one default. The same module aggregates by each metric's declared rule, and a metric declared as never aggregated, such as a median computed upstream, refuses to combine more than one value.

## Held by a test

The test is what keeps the layer from drifting away from the code again. The domain module still holds the constants the analytics were built on, and one test requires the semantic layer's ages and window to equal them and its default to be a basis the code knows. If someone changes the settled age in the YAML and not in the code, or the other way around, the test fails.

A second test checks that every dimension and measure in a semantic model names a column that really exists in its table's contract, and that every aggregation is one the reader knows how to compute. Every table in the engine also has a contract, checked by its own test, and that is the subject of the next post.

## The ontology is the agent's map

Defining metrics once settles what a number means. An agent also has to know how things connect, or it will guess a join. `semantic/_ontology.yaml` declares the entities every model is about and how they relate, and each relationship is a join the models' keys actually support.

![The map an agent reads before it joins anything, from semantic/_ontology.yaml. Eight entities: repo, a public repository at its newest snapshot; practice, an engineering practice in the reviewed catalog; evidence, one row showing a repo applies a practice; decision, a decision record; measurement, a stated measured result; control, enforcement in CI or code; post, a published LinkedIn post; theme, a label given to a post. Four of the eleven relationships: practice to evidence, one to many, by practice id; repo to evidence, one to many, by repo; post to evidence, many to many, through the excerpts a post's claims cite; post to theme, many to many, through theme assignments. The question which posts used which practice follows the path post to evidence to practice. From the ontology file at content-engine commit 05ad96a, December 21, 2026.](https://jtouley.github.io/my-blog/assets/images/semantic-layer-ontology.png)

That is enough for a question like "which posts used which practice" to have one route, post to evidence to practice, instead of whatever join a model improvises. A test requires the five core entities (repo, practice, evidence, post and theme) and refuses a relationship that names an entity the file doesn't declare.

The same idea scales up. For my [health-data-registry](https://github.com/jtouley/health-data-registry), an MCP server for public infectious disease data, a decision record that is still marked proposed, [ADR 0020](https://github.com/jtouley/health-data-registry/blob/main/docs/adr/0020-contracted-layers-ontology-router.md), sets out one ontology for conditions, places and measures. A question's words resolve through that ontology, so "Valley fever" finds coccidioidomycosis, and one router then picks which layer answers.

## What it doesn't do

A semantic layer stops definitions from drifting apart, but it can't make one right. Choosing `settled` as the default is a judgment about my data, where the history arrived long after posting. The test proves the YAML and the code agree on 720 hours, and it has nothing to say about whether 720 is the right age.

It's also small. This is one person's engine with a handful of YAML files and a single Python reader, nothing like a warehouse-scale semantic layer with its own query service. The part I'd carry to a bigger system is the rule that every tool an agent can call reads its definitions from one place.

Today, when an assistant asks my engine how my posts did, the theme review and the context both read `default: settled` from the same file, and both count the same 35 posts.

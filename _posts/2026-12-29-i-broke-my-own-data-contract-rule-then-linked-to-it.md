---
layout: post
title: "I Broke My Own Data Contract Rule, Then Linked to It"
date: 2026-12-29
description: "I built two agent skills for writing data contracts the standard way. My own health data contract ignored both, and I realized it the moment I sent the chair of the standard's steering committee a link."
categories: data ai engineering
theme: data-contracts
image: https://jtouley.github.io/my-blog/assets/images/hdr-own-rule.png
---

On December 23 I [posted on LinkedIn](https://www.linkedin.com/posts/jasontouleyrou_when-a-in-a-public-health-table-turns-activity-7541488774812401664-wxXV) about a small, nasty data bug. A public health table prints a dash where nobody reported anything, a load step turns that into a zero, and now your data says nobody got sick. The next day Jean-Georges Perrin, who [chairs Bitol's technical steering committee](https://bitol.io/tsc/), left a comment, and I replied.

![Screenshot of a LinkedIn thread. Jean-Georges Perrin comments: "You know my solution :)". Jason Touleyrou, marked as the post's author, replies: "Jean-Georges Perrin And I used that solution! The downstream model is generated from the ODCS here:" followed by a link to lines 210 to 229 of contracts/cdc_nndss_weekly.odcs.yaml in health-data-registry at commit c1c41c8. Taken December 24, 2026.](https://jtouley.github.io/my-blog/assets/images/linkedin-know-my-solution.png)

I do know his solution. Bitol runs the [Open Data Contract Standard](https://github.com/bitol-io/open-data-contract-standard), or ODCS, a shared format for writing down what a table's columns mean and which values they allow, in a file that both people and tools can read. I use it for every dataset in my public health project. In November I even built [two add-ons that teach a coding agent to write it properly](https://github.com/jtouley/coffee-data-tracker/pull/71), because I wanted to offer them to Bitol.

My reply links to [20 lines](https://github.com/jtouley/health-data-registry/blob/c1c41c86e3343caffcb8b64be5cc37d2693fa0eb/contracts/cdc_nndss_weekly.odcs.yaml#L210-L229) of one of those contracts. Posting it was the moment I realized I'd f\*cked up. ODCS has a section for telling AI agents how to use your data, I'd built a whole add-on to write that section, and the contract I was showing off didn't have one.

## What I'd sent him

[health-data-registry](https://github.com/jtouley/health-data-registry) is my free tool that lets Claude answer questions from official infectious-disease data ([here's how it works]({{ site.baseurl }}{% post_url 2026-12-19-building-health-data-registry-a-governed-zero-hallucination-mcp-server-for-public-health-data %})). One of its sources is CDC's weekly table of notifiable diseases, where a column I store as `m1_flag` says why a count is blank. A dash is labeled "no reported cases," which sounds like a zero. It means the jurisdiction didn't submit any cases to CDC, so there's no number to count. U means unavailable, and there are four more. Here's how my contract records that, trimmed and reflowed:

```yaml
- name: m1_flag
  customProperties:
    - property: flagCodes
      value: {"-": "no reported cases", ...}
    - property: noCasesCode
      value: "-"
  quality:
    - metric: invalidValues
      arguments:
        validValues: ["-", "U", "N", ...]
```

ODCS allows all of this. But `flagCodes` and `noCasesCode` are names I made up. My own code understands them because I wrote both ends. The column's description spells the codes out in English, which helps a person. A tool that reads ODCS can tell there's a property called `flagCodes`, and that's where its knowledge stops.

The standard had a place for each of these facts. [`enum`](https://github.com/bitol-io/open-data-contract-standard/blob/main/docs/schema.md#enumerations) is a list of allowed values, and every value can carry a label and a description. [`context`](https://bitol-io.github.io/open-data-contract-standard/latest/context/) sits on the contract or a table and tells an AI agent how to use the data, including what it must never do. "Never count a dash as zero" is a pretty good candidate. Both arrived in ODCS 3.2.0, the version my contract has declared since its first line.

## I had already written this down

The add-ons are skills, folders of instructions a coding agent loads when a task calls for them. One interviews the person who owns the data and writes the `context` section from the answers. The other writes and checks contracts, and [line 82 of its instructions](https://github.com/jtouley/coffee-data-tracker/blob/2a4954582c666efcde5d55b4229fcbfece8dd101/skills/odcs-data-contracts/SKILL.md?plain=1#L82) covers lists like CDC's flag codes: "Use `enum` (v3.2.0) for a closed set of values; it's checked by the schema and tools read it." Its [upgrade notes](https://github.com/jtouley/coffee-data-tracker/blob/2a4954582c666efcde5d55b4229fcbfece8dd101/skills/odcs-data-contracts/references/authoring.md?plain=1#L255-L256) are even more pointed: consider `enum` "instead of an `invalidValues` list."

![Card titled "I wrote the rule on November 1. My contract broke it on November 24." Three dark code blocks. First, my rule for agents writing contracts: "Use enum (v3.2.0) for a closed set of values; it's checked by the schema and tools read it." Second, my contract for CDC's six flag codes: customProperties with a property named flagCodes, whose value starts "-": "no reported cases", then a quality rule with metric invalidValues and validValues "-", "U", "N", "NN", "NP", "NC". Third, my validator on that contract: "cdc_nndss_weekly.odcs.yaml: VALID". Below, a solid red bar: 22 of 117 contracts use flagCodes. Footer: SKILL.md line 82 at coffee-data-tracker 2a49545; contract at health-data-registry c1c41c8, column m1_flag, other lines cut; validate_contract.py run December 24, 2026, its schema details cut; contracts counted at the same commit.](https://jtouley.github.io/my-blog/assets/images/hdr-own-rule.png)

I'd even graded this. Alongside the proposal I ran [a small test](https://github.com/jtouley/odcs-skills/tree/982d99b/evals), three cases with one run each, scored on checks I wrote myself. The agent with the skills passed 16 of 16 and the agent without them passed 12. One of the points it lost was for writing a list of allowed values as a quality rule instead of an `enum`.

Then I ran the skill's validator on my contract, and it said VALID. That's the correct answer, since the file follows the standard's schema. A schema check can catch a field in the wrong place. It can't tell that I invented a field when a standard one was available.

This wasn't one file, either. At [the commit I linked](https://github.com/jtouley/health-data-registry/tree/c1c41c86e3343caffcb8b64be5cc37d2693fa0eb/contracts), the project has 117 dataset contracts. None has a `context` section, and 22 use `flagCodes`. Another 33 use `enum` and no `flagCodes`, so the project was already doing it both ways.

## What it should have looked like

The numbers people get from the server aren't affected. It [reads the dash as not reported and never as zero](https://github.com/jtouley/health-data-registry/blob/c1c41c86e3343caffcb8b64be5cc37d2693fa0eb/tests/test_release_blockers.py#L115-L130), and [the dbt model that labels the flags](https://github.com/jtouley/health-data-registry/blob/c1c41c86e3343caffcb8b64be5cc37d2693fa0eb/transform/models/intermediate/int_cdc_nndss_weekly.sql) really is generated from this contract. Other tools are the ones that lose out. I opened [a pull request with the fix](https://github.com/jtouley/health-data-registry/pull/1153) the same day. Here's that contract in it, trimmed and reflowed:

```yaml
schema:
  - name: cdc_nndss_weekly
    context:
      constraints:
        - id: dash-is-not-zero
          constraint: >-
            Do not count an empty value
            flagged '-' as 0. The
            jurisdiction did not submit
            any cases to CDC, so it
            means not reported.
    properties:
      - name: m1_flag
        enum:
          - value: "-"
            label: no reported cases
          - value: "U"
            label: unavailable
          # ...and the other four
```

My generator used to look for `flagCodes` by name, so it had to learn to read `enum` first. After that, 28 of the 59 flag columns could move. The other 31 keep `flagCodes`, mostly because an `enum` tells a reader the list is complete, and for those columns I only know the codes I've seen. The pull request also gives 20 of the 22 contracts a `context` section.

## Check your own made-up names

The skills couldn't have saved me. I'd closed my own pull request for them on November 7 without merging it, so they sat on a branch of my coffee project, and health-data-registry had neither one. An agent working there had no way to load them. If you've written a guide like this, check that it's installed in the repository where the work happens. The fix installs both skills in health-data-registry.

The same day I posted that reply, I also [offered both skills to Bitol](https://github.com/bitol-io/open-data-contract-standard/pull/390), with my own contract as the example of the problem. Bitol sticks to standards and leaves the software to the community around them, so the skills now have a repository of their own, [odcs-skills](https://github.com/jtouley/odcs-skills). On December 28, Bitol merged [my first contribution to ODCS](https://github.com/bitol-io/open-data-contract-standard/pull/391). It adds the skills to [the list of tools for the standard](https://github.com/bitol-io/open-data-contract-standard/blob/dev/vendors.md#software-vendors--package).

This adds both skills to a project:

```bash
npx skills add jtouley/odcs-skills
```

If you keep ODCS contracts, this lists the custom property names in them, most used first:

```bash
grep -ohE 'property: *[A-Za-z]+' contracts/*.odcs.yaml | sort | uniq -c | sort -rn
```

At the commit I linked, mine prints 61 lines, with 59 uses of `flagCodes`. Plenty of those names should stay, because the standard has nothing for them. Start with any that describe something every data team has, like a list of codes, and search the ODCS docs for it.

The link in my reply is pinned to a commit, so it will keep showing the old version.

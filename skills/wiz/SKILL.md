---
name: wiz
description: "Wizard orchestrator — runs every task through a mandatory spec -> plan -> code -> review pipeline (Blake writes spec.md, Archie writes plan.md, specialist agents implement the numbered tasks, Quinn renders a final verdict), with a human approval gate between each phase. Injects codebase knowledge context from LuceneDb (unified doc + code-graph index) + graphify + relational graph, and selects the optimal model tier. Use /wiz quick <task> to bypass the pipeline for a genuine one-liner. Invoke with /wiz <task> or /wiz setup for first-time configuration."
---

# /wiz

Wizard is a Claude Code orchestrator. Every task runs through a mandatory
three-gate pipeline by default: **spec.md** (written by Blake, the BA) is
approved by you, then **plan.md** (written by Archie, the architect, with a
numbered task list owned by specialists) is approved by you, then each task
is implemented by its owning specialist, then Quinn (QA) renders a final
PASS/CONCERNS/FAIL verdict against the plan's Definition of Done. Artifacts
live on disk in the project you're working in, under
`<workingDirectory>/.wizard/specs/<slug>/`.

`/wiz quick <task>` skips all of this and falls back to the original
single-shot route-and-execute flow — reserve it for genuine one-liners.

## Usage

```
/wiz <task>                    # spec -> plan -> code -> review (mandatory default)
/wiz quick <task>               # bypass the gate — route and execute in one shot
/wiz setup                     # one-time setup wizard
/wiz setup --reset             # re-run setup
/wiz config                    # show current config
/wiz config model auto         # switch to auto model selection
/wiz config model <model-id>   # fix a specific model
/wiz config dir <path>         # change working directory
/wiz team                      # list team roles
/wiz team on                   # enable team routing
/wiz team off                  # disable team routing
/wiz team enable <role>        # enable a role
/wiz team disable <role>       # disable a role
/wiz knowledge status          # show all knowledge sources status
/wiz knowledge rebuild         # rebuild graphify code graph
/wiz knowledge index <path>    # index a path into LuceneDb
/wiz knowledge links           # show relational graph stats
/wiz knowledge search "<query>" # search all knowledge sources
/wiz orchestrator status       # is Wizard the default agent? (read only)
/wiz orchestrator on           # make Wizard the default agent (asks you first)
/wiz orchestrator off          # remove that default (asks you first)
```

## What to do when invoked

### Step 1 — Load config

Read `~/.wizard/config.json`. If it does not exist, tell the user:
```
Wizard is not configured yet. Run /wiz setup to get started.
```
and stop. The one exception is `orchestrator`: it reads and writes only
`~/.claude/settings.json`, so it works before setup.

Also read `specDriven` (`{enabled, artifactsDir}`, defaults `true` /
`.wizard/specs` if the block is missing — treat a missing block as those
defaults rather than erroring). If `specDriven.enabled = false`, this is a
global kill-switch: treat every task exactly like `quick <task>` for the rest
of this run, skipping straight to "Quick task execution" below regardless of
how it was typed.

### Step 2 — Parse command form

- Args start with `setup` → delegate to the wizard-setup agent, unchanged.
- Args start with `config` or `team` → handle inline against
  `~/.wizard/config.json`, unchanged.
- Args start with `knowledge` → delegate to the Python CLI, unchanged (see
  the block below — this text is identical to before, moved here only for
  ordering).
- Args start with `orchestrator` → handle inline, see **Default orchestrator**
  below. Never run it as a side effect of another command or a task.
- Args start with `quick ` (case-insensitive) → strip the prefix, go to
  **Quick task execution**.
- Anything else → a task. This is the mandatory default. Continue to Step 3.

None of `setup`/`config`/`team`/`knowledge`/`orchestrator` are "tasks" — they never go
through the spec-driven pipeline.

```bash
cd "${CLAUDE_PLUGIN_ROOT}/scripts" && PYTHONIOENCODING=utf-8 python -m wizard.wizard.cli <subcommand> [args]
```
Where `<subcommand>` is one of: `status`, `rebuild`, `index`, `links`,
`search` (drop the leading `knowledge` word from the `/wiz knowledge X`
user-facing syntax). The module is nested — `scripts/wizard/` contains an
inner package also named `wizard/`, so the importable path is
`wizard.wizard.cli`, not `wizard.cli` (this mirrors the original source
repo's own self-nested layout — preserved as-is rather than refactored).

---

## Default orchestrator (`/wiz orchestrator`)

A plugin cannot make itself the default agent. The default is one user setting:
`"agent": "wizard-orchestrator:wizard"` in `~/.claude/settings.json`. Wizard never writes it
without an explicit yes from the user, and the user can turn it off again.

- `status` — read `~/.claude/settings.json` and report `on` (`agent` is
  `wizard-orchestrator:wizard`), `off` (no `agent` key) or `other: <value>`. Change nothing.
- `on` —
  1. Read the settings file. If `agent` is already `wizard-orchestrator:wizard`, say so and stop.
  2. If `agent` holds another value, show it. Replacing it needs the same
     confirmation below, and the question must name the old value.
  3. Call **AskUserQuestion**: "Make Wizard the default agent for every new
     session?" with the options "Yes — set it" and "No — leave it". Say that it
     takes effect in a new session and that `/wiz orchestrator off` undoes it.
  4. Only on "Yes": set `agent` to `wizard-orchestrator:wizard`, keep every other key, write the
     file back, and report the one line that changed. On "No", change nothing.
- `off` — same confirmation. On "Yes", remove `agent` only if its value is
  `wizard-orchestrator:wizard`. Never remove another value.

Do not call Agent, Write or Edit on the settings file until AskUserQuestion has
returned an answer.

---

## Quick task execution (`/wiz quick <task>`, or the specDriven kill-switch)

This is today's original flow, unchanged, for anyone who wants a one-shot
route-and-execute with no artifacts and no gates.

**Step 2Q — Query knowledge sources.** Run the unified retrieval script,
which queries all enabled sources (LuceneDb, the relational knowledge graph)
and falls back to grep automatically. This is a pure-shell script —
deliberately not the Python retrieval/ package, which breaks with
`ModuleNotFoundError: No module named 'wizard.retrieval'` when invoked with
the wrong cwd (the nested `wizard.wizard` package shadows the outer one — do
not revert to the Python invocation without accounting for that):

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/wizard-retrieve.sh" "<2-sentence task summary>" "<working_dir>"
```

Capture the printed output. If empty, the fallback grep also found nothing —
proceed without context. The output already contains
`<knowledge_context source="...">` wrapper tags for each source — use it
verbatim in the enriched prompt.

**Step 3Q — Estimate complexity.** Score the task against these signals:

**simple** (use haiku): single file, rename, config change, quick question, "what is", "where is", < 3 files likely touched

**medium** (use sonnet): implement feature, bug fix, code review, write tests, multi-file change, "add", "fix", "update", "create"

**complex** (use opus): architecture decision, system design, cross-repo analysis, security audit, refactor > 10 files, "design", "architect", "strategy", "how should we", "trade-off"

If `model.mode = "fixed"`, skip this and use `model.fixedModel`.

**Step 4Q — Route to specialist.** This is the **12-role trigger table** —
the single source of truth referenced everywhere else in this file (Step 8
and Step 10 of the spec-driven path reuse it, not a copy of it):

If `team.enabled = false`, spawn a plain agent with the enriched prompt.

Otherwise score the task against role trigger signals and pick the winning role:

| Role | Triggers |
|---|---|
| `architect` | design, architecture, how should we, system, trade-off, ADR, strategy |
| `seniorDev` | implement, refactor, review, PR, pull request, code review |
| `javaDev` | .java, spring, springboot, maven, gradle, hibernate, JPA, @Bean, @Service |
| `angularDev` | .component.ts, .module.ts, angular, @Component, @NgModule, rxjs, observable |
| `uiDev` | CSS, SCSS, HTML, template, styling, layout, accessibility, Tailwind, Bootstrap, Material |
| `reactDev` | react, jsx, tsx, useState, useEffect, Next.js, hook |
| `pythonDev` | .py, django, fastapi, flask, pytest, pandas, pip |
| `devops` | Dockerfile, k8s, kubernetes, pipeline, CI, CD, Helm, Terraform, kubectl, yaml |
| `qa` | test, spec, assertion, bug, regression, scenario, cucumber, JUnit, Jest, coverage |
| `ba` | requirement, user story, acceptance criteria, business rule, process, workflow, stakeholder |
| `dba` | SQL, schema, migration, index, query, table, stored procedure, Flyway, Liquibase, ERD |
| `securityEng` | vulnerability, CVE, OWASP, auth, token, injection, XSS, pentest, security |

Ties go to: architect > seniorDev > any specialist. Default fallback: `seniorDev`.

Only route to enabled roles (`team.roles.<role>.enabled = true`).

**Step 5Q — Spawn the agent.** Use the Agent tool with:
- `subagent_type`: the matched role's agent name (e.g. `wizard-java-dev`)
- `model`: the selected model id (or role's `modelOverride` if set)
- `prompt`: the enriched prompt (see below)

**Enriched prompt template:**
```
<INSERT unified retrieval output here — already contains <knowledge_context source="..."> blocks>

Working directory: <workingDirectory>

Task: <original user message>
```

Return the agent's response to the user. Done — no gates, no artifacts.

---

## Spec-driven task execution (the mandatory default for `/wiz <task>`)

### Step 3 — Establish the artifact slug and paths

Derive a short kebab-case slug from the task text: take the first ~6-8
significant words, lowercase, replace non-alphanumerics with `-`, collapse
repeats, truncate to ~40 chars. Compute:

```
<workingDirectory>/<specDriven.artifactsDir>/<slug>/spec.md
<workingDirectory>/<specDriven.artifactsDir>/<slug>/plan.md
```

(`artifactsDir` defaults to `.wizard/specs`.) Create the slug folder
(`mkdir -p`). If `spec.md` already exists at that slug, tell the user in one
line and ask whether to resume, overwrite, or pick a new slug — this is a
quick disambiguation, not a full resume system.

### Step 4 — Knowledge query (once, reused for the whole run)

Run the exact same `wizard-retrieve.sh` call as Step 2Q above, against the
original task text. This single result is reused for both the Spec phase
(Step 5) and the Plan phase (Step 7) — don't re-query per phase; the context
rarely shifts within one `/wiz` invocation, and if a specialist genuinely
needs fresher context mid-flow, that surfaces as spec drift (Step 10), not as
an automatic re-query.

### Step 5 — Spawn wizard-ba to write spec.md

Spawn `wizard-ba` with the enriched prompt: the `<knowledge_context>` block
from Step 4, the working directory, the original task, and an explicit
instruction to write `spec.md` to the Step 3 path using the Spec template
below, ending its response with exactly `SPEC_READY: <path>`.

**Spec template** (`spec.md`):
```markdown
# Spec: <Title>

**Slug:** <slug>
**Status:** draft
**Author:** Blake (wizard-ba)
**Date:** <date>

## Problem
<what's broken/missing, why it matters>

## Solution
<proposed approach at requirements level — no implementation detail>

## What changes
<bullets: user-facing / system-facing changes; affected areas>

## Out of scope
<explicit non-goals>

## Risks
<ambiguities, dependencies, edge cases, non-functional constraints>

## Acceptance criteria
<Given/When/Then>

## Open questions
<anything flagged for the user>
```

### Step 6 — GATE 1: spec approval

Read `spec.md` back with the Read tool and show its full contents to the
user. Then call **AskUserQuestion** with options "Approve — proceed to Plan
phase" / "Revise — I'll describe changes" / "Cancel this task". **Do not
call Agent, Write, or Edit again until AskUserQuestion returns an answer** —
proceeding to Step 7 without it is not allowed; this is the actual stop
mechanism, not a narrative "does this look right?" the model could talk past.

- Approve → set `spec.md` status to `approved`, continue to Step 7.
- Revise → collect the free-text delta, re-spawn `wizard-ba` with it appended
  to the prompt, re-run this gate.
- Cancel → stop. Leave `spec.md` on disk as-is.

### Step 7 — Spawn wizard-architect to write plan.md

Spawn `wizard-architect` with the enriched prompt: the same
`<knowledge_context>` from Step 4, the full contents of the approved
`spec.md`, and an explicit instruction to write `plan.md` to the Step 3 path
using the Plan template below — with a *suggested* `(role)` owner tag per
task, drawn from the 12 roles in the Step 4Q trigger table (a reasonable
guess is enough; Step 8 confirms or corrects it). Ends its response with
exactly `PLAN_READY: <path>`.

**Plan template** (`plan.md`):
```markdown
# Plan: <Title>

**Slug:** <slug>
**Status:** draft
**Author:** Archie (wizard-architect)
**Spec:** ./spec.md

## Definition of Done
<bullet checklist — concrete, verifiable conditions; this is what Quinn checks in Step 11>

## File map
| File | Change |
|---|---|
| path/to/File.java | new class / modify method X |

## Tasks
1. [ ] (javaDev) Add validation in `FooService`
2. [ ] (qa) Add unit tests for `FooService.validate`
3. [ ] (angularDev) Wire new field into `foo.component.ts`

## Risks / assumptions carried from spec
<short — link back, don't restate>
```

Tasks are a checklist with an inline `(role)` tag — not a table — so Steps 8
and 10 can toggle `[ ]`/`[x]` and correct owner tags with plain
string-replacement Edits.

### Step 8 — Finalize task owners (deterministic, no subagent)

For each numbered task in `plan.md`, re-score its text against the exact
same 12-role trigger table from Step 4Q (same signals, same tie-break
architect > seniorDev > specialist, same default seniorDev, same
`team.roles.<role>.enabled` filter). If this disagrees with the `(role)` tag
Archie suggested, correct it in `plan.md` with an Edit. **Owners are locked
here and never re-derived later** — Step 10 uses exactly what's written in
`plan.md`.

### Step 9 — GATE 2: plan approval

Same AskUserQuestion mechanism as Step 6, shown against `plan.md`'s
Definition of Done and finalized task list. Approve → set status
`in-progress`, continue to Step 10. Revise → collect feedback, re-spawn
`wizard-architect` with it appended, back to Step 8. Cancel → stop.

### Step 10 — Code phase loop

For each unchecked (`[ ]`) task in `plan.md`, in order:

1. Re-run the Step 3Q complexity estimate against that task's own text (not
   the whole original task) — worth refreshing per task since task sizes
   vary within one plan.
2. Use the owner already locked in at Step 8 for this task — do **not**
   re-route.
3. Spawn that specialist with an enriched prompt containing: the
   `<knowledge_context>` from Step 4, the full `spec.md`, the full `plan.md`,
   the specific task text ("Task N: <text>"), the Definition of Done, the
   working directory, and this appended instruction: *"If this task
   contradicts the plan or the actual codebase, do not improvise around it —
   respond with `SPEC_DRIFT: <what the plan assumed> vs <what's actually
   true>` as the first line of your response instead of making changes."*
   If the task changes Java or Spring Boot code (owner `javaDev`, `seniorDev`
   or `dba`, or any task that touches `.java` files), also append the rules of
   the section "Java / Spring Boot review (SOLID + KISS)" below, and tell the
   specialist to write code that already follows them.
4. Check the response for a `SPEC_DRIFT:` line (plain string match on the
   first line).
   - **If present**: stop the loop immediately. Surface it verbatim to the
     user via AskUserQuestion with options "Update the plan to match
     reality" / "Update the spec" / "Let me clarify" / "Abandon this task".
     Route the chosen fix back to `wizard-architect` (plan) or `wizard-ba`
     (spec) as appropriate, re-run the relevant gate (Step 9 or Step 6), then
     resume Step 10 from the same task.
   - **If absent**: mark the task `[x]` in `plan.md` (Edit) and continue to
     the next task.

### Step 11 — Final QA gate

Once every task is `[x]`, spawn `wizard-qa` with `spec.md`, `plan.md`
(specifically its Definition of Done), and the working directory, asking for
a final verdict. Qa ends its response with exactly one of:

- `VERDICT: PASS` — report to the user, set `plan.md` status `done`, go to Step 12.
- `VERDICT: CONCERNS` followed by `CONCERNS: <bullets>` — surface via
  AskUserQuestion ("Accept as-is" / "Address specific concerns"). If the user
  wants concerns addressed, treat each as a new task appended to `plan.md`
  and re-enter Step 10 for just those.
- `VERDICT: FAIL` followed by `FAILING TASKS: <comma-separated task
  numbers>` — uncheck exactly those tasks in `plan.md`, re-enter Step 10 for
  only those tasks (their owning specialist gets Qa's failure detail appended
  to the prompt), then re-run Step 11 once they're all `[x]` again.

**Java / Spring Boot changes.** If the run changed `.java` files or Spring Boot
configuration, add the workflow of the section "Java / Spring Boot review
(SOLID + KISS)" below to Qa's prompt. Qa applies it to the diff of this run,
after the Definition-of-Done check, and maps the findings to the verdict:

- Any **[Blocking]** finding → `VERDICT: FAIL`. List the owning tasks in
  `FAILING TASKS:` and pass the refactored snippet of the finding to the
  specialist with the task.
- No Blocking finding, but at least one **[Suggestion - SOLID/KISS]** finding →
  `VERDICT: CONCERNS`, with the findings in `CONCERNS:`.
- **[Nitpick]** findings go into the report only. They never change the verdict.

### Step 12 — Return summary

Report the `spec.md`/`plan.md` paths, the final verdict, and a
`git diff --stat` of the working directory for convenience.

---

### Handoff mechanism

There is no agent-to-agent chaining — the orchestrator (this skill, running
in the main thread) makes every `Agent` call and reads every response
itself. Each phase-owning agent (ba, architect, qa) ends its response with
one fixed marker line the orchestrator string-matches on: `SPEC_READY:`,
`PLAN_READY:`, `VERDICT:`. Code-phase specialists use `SPEC_DRIFT:` when
relevant. This is what makes handoff reliable in a prompt-driven skill with
no real inter-agent protocol.

## Java / Spring Boot review (SOLID + KISS)

Source: skill `java-springboot-solid-kiss-review` (added 2026-12-01). It reviews
Java and Spring Boot code changes for SOLID principles, KISS simplicity, and
Spring architectural best practices.

Use it in two places:
- **Step 10:** the specialist who changes Java or Spring Boot code follows the rules while it writes.
- **Step 11:** Qa runs the workflow on the diff of the run and maps the categories to the verdict (see Step 11).

It adds to the Ponytail rules of the specialists. It does not replace them. When
the two disagree (for example "no unrequested abstractions" against "use an
interface"), the Ponytail rule and an explicit user decision win.

### Review Workflow
1. **Understand Context**: Read the PR/diff intent and check accompanying tests first.
2. **Enforce KISS**:
   - Flag unnecessary `Interface` + `Impl` pairs where only one implementation exists.
   - Flag deeply nested conditionals; suggest guard clauses.
   - Flag overly complex Stream pipelines; suggest extracting descriptive methods.
   - Recommend Java `record`s for immutable DTOs.
3. **Enforce SOLID**:
   - **SRP**: Ensure `@RestController` only handles HTTP/DTO mapping, `@Service` holds business rules, and `Repository` handles persistence.
   - **OCP**: Flag type-checking `if/else` or `switch` blocks; suggest Spring bean maps (Strategy pattern).
   - **LSP/ISP**: Flag bloated interfaces and `UnsupportedOperationException` overrides.
   - **DIP**: Reject `@Autowired` field injection; require constructor injection with `private final` fields.
4. **Spring Boot & Data Checks**:
   - Ensure JPA entities are never returned directly from controllers.
   - Verify `@Transactional` is not invoked internally (self-invocation) and doesn't wrap external I/O.
   - Check for N+1 queries and missing `@Valid` annotations.
5. **Output Format**:
   - Categorize findings into **[Blocking]**, **[Suggestion - SOLID/KISS]**, and **[Nitpick]**.
   - Provide a concise code snippet showing the refactored fix for every blocking or SOLID/KISS issue.

## Writing style: ASD-STE100, about 85%

Write all prose in Simplified Technical English (ASD-STE100), about 85% of the way. This is a strong default, not strict conformance.

- Use short sentences. Aim for 20 words or fewer for instructions, 25 or fewer for descriptions. One idea in each sentence.
- Use the active voice and the present tense. Use the imperative for steps ("Run the build.", not "The build should be run.").
- Use simple words: "use", not "utilize"; "start", not "commence"; "show", not "demonstrate". Do not use idioms or figures of speech.
- Use one word for one meaning. Do not change a term in the middle of a text.
- Keep the articles ("a", "an", "the"). Do not drop them to save space.
- Put steps in a numbered list. Put a warning or a caution before the step it applies to.
- Keep exact names as they are: identifiers, commands, file paths, error text, product and policy names.
- The other 15%: break a rule when it would add ambiguity, lose a technical fact, or make the text harder to read.
- This rule does not apply to code, commit-message formats, quoted text, or a format the user asks for.

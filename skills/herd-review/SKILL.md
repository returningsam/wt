---
name: herd-review
description: >
  Run independent subagent reviews over a set of changes (the current branch's diff or a PR
  you name), sized to the change's risk, mixing top-tier model families on 3+ and risk-flag
  reviews, then triage the merged findings against the code and offer to apply them. Use when
  the user invokes /wt:herd-review or /herd-review, or asks for multiple independent reviews of
  a change before it ships.
---

One to five reviewers, one lens each, one triage pass. Read-only until you say otherwise.

**Authorization.** The reviews and the triage are read-only. Applying findings edits files in
the working tree, and only happens after the user approves them in triage. Never commit, push,
or comment on a PR unless the caller's own skill authorizes it.

**Routing and metrics reference.** Before picking reviewer models or logging outcomes, read
`<skill-dir>/../../references/model-routing.md` (where `<skill-dir>` is this skill's directory).

## 1. Resolve the target

- **No argument.** Review the current branch's diff against its base. The base is the
  integration branch the repo's agent rules files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`) name
  (e.g. a `staging` release gate), else
  `gh repo view --json defaultBranchRef -q .defaultBranchRef.name`. Run `git fetch origin <base>`
  and diff with `git diff origin/<base>...HEAD`, so a stale local base doesn't pull in other
  people's commits.
- **A PR** (`#123`, a number, or a PR URL). Read `gh pr view <n>` for the title and body,
  `gh pr diff <n>` for the change, and `gh pr view <n> --comments` for context. Reviewers need
  the surrounding files, so check the PR out if it isn't already. Run `gh pr checkout <n>`
  only on a clean tree. If `git status` shows uncommitted changes, stop and ask. Note the
  branch you left so the report can say how to get back.
- **A path** (a worktree, when a caller passes one). `cd` there first, then treat it as the
  branch case.
- **A number alone** (`/wt:herd-review 4`) pins the reviewer count and skips sizing the herd.
  Combine it with a PR as `/wt:herd-review #123 4`.

Confirm with `pwd && git status -sb` and make sure the diff is non-empty before spawning
anything. Record the diff line count (`git diff ... | wc -l`) for sizing `pi-local` and metrics.
If the target is ambiguous or the diff is empty, stop and say so.

## 2. Understand the change first

Read the change yourself before writing any reviewer prompt. Gather whatever context exists:
the issue or PR body and its comments, the commit messages, the repo's agent rules files
(`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`) and any nested convention files, and the files the diff
touches and their immediate neighbors.

Write a one-paragraph brief covering what the change is trying to do, where it lives, and what
would make it wrong. Every reviewer gets this brief. A vague brief produces vague reviews.

## 3. Size the herd

Count the independent risk areas in the change, not its lines. A 400-line rename is one area.
A 20-line auth change can be three. Look at:

- `git diff --stat` and how many separate subsystems or top-level directories it touches.
- How many callers each changed export, route, schema, or shared component has. Grep for them.
- Risk flags: data migrations, auth or permissions, security-sensitive input, concurrency or
  caching, public API or schema changes, money.

Then pick a count:

| Reviewers | When |
|---|---|
| 1 | Docs, copy, config values, or a small single-file change with no logic |
| 2 | A logic change in one area with few consumers |
| 3 | Several files, or shared code with real consumers. The default when unsure |
| 4-5 | Several subsystems, or any risk flag. Five is the cap |

A pinned count (`/wt:herd-review 4`) or a minimum set by a calling skill overrides this. Record
the count and the one-line reason for the report.

## 4. Reviews

Launch all reviewers **in parallel in one turn**. Interpolate this shared framing into every
reviewer prompt:

> Review the changes in `<path>`. `cd` there first and confirm with `pwd`.
> Context: `<your one-paragraph brief, plus the issue/PR URL if there is one>`.
> Diff under review: `<the exact diff command>`. Read surrounding files; the diff alone misleads.
> Your lens: `<this reviewer's lens>`. Other reviewers cover the rest, so stay on it.
>
> **Read-only.** No edits, no `git add/commit/checkout/switch/stash/push`, nothing that mutates
> the tree or repo. No dev server, no Storybook. Don't post anything to GitHub.
>
> Return findings, most severe first: `file:line`, a one-sentence claim, the concrete failure
> or cost, the specific fix, and a label (**blocking** if it's wrong or breaks something,
> **worth fixing**, or **nit**). If your lens turns up nothing, say so. Don't manufacture
> findings.

**Write one lens per reviewer for this change.** Split the review where the real risk lives,
so lenses don't overlap and nothing important goes unassigned. Name each lens concretely: the
files, call sites, invariants, or consumers that reviewer owns. A generic checklist is not a
lens.

Usual building blocks:

1. **Does it do what it claims?** Trace the path through the changed code. Look for what it
   misses: other call sites with the same defect, boundaries, null, empty, and error paths.
2. **Does it break anything else?** Check every consumer of what changed for regressions,
   behavior changes, broken assumptions, and state, caching, or concurrency side effects.
3. **Does it fit the codebase?** Check naming, structure, reuse over a new parallel mechanism,
   over-engineering, comment noise, and companion files the repo requires (co-located story,
   type update, registry entry).

How they map to the count:

- **1 reviewer** covers lenses 1 and 3 together.
- **2 reviewers** get lens 1 (with 3 folded in) and lens 2.
- **3 reviewers** get the three lenses above.
- **4-5 reviewers** get one lens per risk area or risk flag (a migration lens, a security lens,
  a perf lens on a hot path, one per subsystem). Always keep lens 2 as its own reviewer, since
  cross-area breakage is what per-area reviewers miss.

**Pick each reviewer's provider, model, and effort** using `<skill-dir>/../../references/model-routing.md`:

- Call `orchestrator_capabilities` once per thread (when in T3 Code). If a target model is missing
  and `omittedModels` is non-zero, call `orchestrator_capabilities` again with `search` (for
  example `search: "opus"` or `search: "ollama"`).
- **1 or 2 reviewers (non-risk-flag):** Stay on the current provider. Use `reviewer-conventions`
  for a lone reviewer (or `pi-local` if diff < ~300 lines), and `reviewer-core` (`high`) for
  2-reviewer runs.
- **3+ reviewers or any risk-flag PR:** Mix top-tier model families per Section 5 of
  `references/model-routing.md`. Assign Lens 1 to **Family B** (the highest-headroom
  non-implementer top-tier family, using the implementer family passed by `/wt:pr` or this
  session's family as Family A), assign Lens 2 to **Family A** (the implementer's top-tier
  family), and alternate top-tier families across risk-flag (`xhigh`) and subsystem lenses. Use
  Section 3 quota headroom and the short-window tie-breaker when choosing between pools (for
  example `claudeAgent` vs `antigravityCli`'s `Third-Party Models` pool for Anthropic slots). If
  only one top-tier family is enabled or available, run all cloud lenses on that family, note
  single-family fallback in the report, and log `mixed: false`.
- **Execution tool per slot:**
  - Use the native subagent (`wt:herd-reviewer-<tier>` / `herd-reviewer-<tier>`) only when the
    native wrapper's model and effort already match the slot (for example `wt:herd-reviewer-high`
    for 2-reviewer Sonnet runs on Claude Code, or `wt:herd-reviewer-xhigh` for Claude Opus
    risk-flag lenses).
  - Use `delegate_task` (`role: "review"`, `isolation: "shared"`, `mode: "async"`) with resolved
    `target: {providerInstanceId, model, options}` (where `options` is an object such as
    `{"effort": "high"}`, omitted when unsupported) for every cross-provider slot, `pi-local`,
    every 3+ mixed top-tier `high` slot on Claude Code (since native `wt:herd-reviewer-high` is
    Sonnet), and every Antigravity slot needing a specific model (`hydrogen-l-tf`, `fable-5.2`,
    `auto`) or explicit `effort` (`medium`, `high`, `xhigh`).
  - Outside T3 Code (no `delegate_task`), run all lenses on native subagents (falling back to
    `self` or `general-purpose` with the canonical reviewer prompt if custom agents are missing)
    and note the fallback in the report and metrics.

**Local Lens 3 (`pi-local`, default for small diffs).** When Lens 3 runs on its own (count >= 3,
or a lone docs/copy/config reviewer), the diff is under ~300 lines, free memory (`memory_pressure -Q`)
is at least 25% with no `wt heavy` job running, and `pi-local` is available:

- Write the diff to a temp file (`mktemp /tmp/herd-diff-XXXXXX.patch`) and pass its absolute
  path along with `<path>`'s absolute path, since `pi-local` has no bash tool.
- Keep local context under ~8K tokens: inline the 5 to 10 most relevant repo convention bullets
  in the prompt instead of telling it to read whole rules files, and instruct it to use `grep`
  or bounded `read` line ranges on files over ~200 lines.
- Launch at most one local task in the same turn as the cloud reviewers:
  - **In T3 Code:** `delegate_task` (`role: "review"`, `isolation: "shared"`, `mode: "async"`,
    `target: {providerInstanceId: "pi-local", model: "ollama/qwen3.5:9b"}`).
  - **Outside T3 Code (CLI fallback):** `~/.local/bin/pi-local -p --model ollama/qwen3.5:9b`
    with a 90-second timeout.
- If `pi-local` fails, times out, or returns malformed output, fall back to a mid-tier cloud
  reviewer (`medium`), note it in the report, and record `fallback: "pi_local_timeout"` (or
  error kind) in metrics. Keep Lenses 1, 2, and all risk-flag lenses on cloud reviewers.

## 5. Triage

Merge the lists and drop duplicates, keeping track of which reviewer(s) and model family
proposed each finding. For each finding:

- **Verify it against the code before acting.** Reviewers assert plausible things that are
  wrong. Confirm the failure is real.
- Skip findings about pre-existing behavior outside the change's scope, unless the change makes
  them reachable.
- Settle disagreement on the code, not by vote. If a finding shows the change targets the wrong
  cause, that's a rework, not a patch.

Present the triaged list: confirmed blocking, confirmed worth fixing, and rejected with a
one-line reason each. **Ask whether to apply it** before editing anything. Offer to apply all
confirmed findings, a subset, or nothing.

**On Open Artifact.** When `command -v open-artifact` finds the command and no calling skill
applies the findings for you, put the triaged list in a Sheets artifact instead of the chat.
Load the `open-artifact` skill first, then:

1. Create one workbook per review run: `publish` with `type_url: "open-artifact://type/sheets"`,
   `title: "Herd review: <target>"` and `location: "home"`.
2. Rename `Sheet1` to `Findings` and write one row per finding under the header `Decision`,
   `Verdict`, `Where`, `Finding`, `Fix`, `Lens`, `Model`. `Verdict` is Blocking, Worth fixing,
   or Rejected. `Where` is `file:line`. For a rejected finding, `Fix` holds the rejection reason.
3. Put Apply in `Decision` for confirmed findings and Skip for rejected ones. Make that column a
   dropdown of Apply (green), Skip (gray), and Discuss (yellow), running ten rows past the last
   finding. Declare the table with header row 1, freeze row 1, and widen `Finding` and `Fix`.
4. In the chat, give the counts by verdict and the workbook's `view_url`. Ask the user to set
   the decisions, then say "apply" or send it from the page.
5. Read the sheet again once edited. Apply Apply rows, answer Discuss rows, leave Skip rows
   alone, and report what was applied.

**Exception for a calling skill.** When another skill invokes this one and says to apply
findings without a prompt (e.g. `/wt:pr`), skip the ask and apply all confirmed blocking and
worth-fixing findings directly.

## 6. Apply

Apply only what was approved. Then re-run the repo's verification command (`yarn validate`,
`npm test`, `make check`, ...) through `wt heavy --` and report the actual output. Commit only
if the caller or the user authorized it, and then as one new commit. Never amend, rebase, or
reset: on a `wt/` branch the main checkout may already have pulled earlier commits.

## 7. Report and log metrics

Log the review outcome best-effort via `wt metrics log review --json '<payload>'` following
Section 6 of `references/model-routing.md` (using canonical lens slugs `correctness`,
`regressions`, `conventions`, `risk`, `subsystem`, deduplicated `total_confirmed`, and per-reviewer
`proposed`, `blocking`, `worth_fixing`, `rejected`, optional `nits`, `unique_confirmed`, and any
`fallback`). Never fail the review if `wt metrics` is unavailable.

Report:

- What the change does, in a sentence or two.
- The reviewer count and why, and each lens with its `provider / model / effort`.
- Findings applied, and findings rejected with the reason.
- The verification result, with the real output if it failed.
- Anything adjacent left alone on purpose.
- For a PR target, the branch you left when checking out the PR.

## Stops

- An empty or unresolvable diff. Stop before spawning reviewers.
- A dirty tree when a PR needs checking out. Stop and ask.
- Verification fails for a reason unrelated to the applied findings. Stop with the actual
  output rather than papering over it.

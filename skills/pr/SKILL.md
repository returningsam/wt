---
name: pr
description: >
  Implement a GitHub issue or a described change (a bug fix, a feature, anything a PR can
  resolve) in an isolated git worktree, get independent subagent reviews before anything is
  pushed, fold them in, then open an assigned PR with before/after screenshots when it makes
  a visible change. Use when the user invokes /wt:pr, or asks to fix a bug or implement an
  issue in a worktree and PR it.
---

Implement an issue or change in a worktree, harden it against independent reviews, then open
the PR. Nothing leaves the machine until the findings are triaged and applied.

**Authorization:** invoking this skill authorizes one local commit sequence on the worktree
branch, one `git push` of it, one `gh pr create`, and the two status moves on the issue's
project-board item described in Resolve the issue and Open the PR. When the PR touches
rendered code, it also authorizes sending the repo's screenshot generator a request, normal or
check-only, and starting that generator's thread when none exists (see Screenshots and Open
the PR). Nothing else. No other branch, no force-push after the PR exists, no merge, no
writes to the original checkout, no other edit to the issue.

**Heavy jobs.** Every repo's sessions share one Mac, so run heavy work through `wt heavy --`.
It waits on `/tmp/heavy-jobs.lock` until the jobs ahead finish, then runs the command at low
priority. That covers the verification command, any full test, check, lint, or build, and the
push, whose hook often runs the tests. A targeted run of one or two spec files can skip it.
Keep any test-worker limit the repo asks for inside the command, as in
`wt heavy -- env VITEST_MAX_WORKERS=2 yarn test`. Wrap a command with `&&` or `;` whole, as
`wt heavy -- zsh -c '<command>'`, or only its first part waits. Never wrap a dev server, since
it would hold the lock until it stops.

The wait can outlast a foreground command timeout, so let it run in the background and wait for
it to finish. If one times out while waiting, run it again through `wt heavy`, never without it.

**Routing and metrics reference.** Read `<skill-dir>/../../references/model-routing.md` (where
`<skill-dir>` is this skill's directory) before picking an implementer or logging outcomes.

## Coordinated runs

When the task says `"Coordinated run for the <name> coordinator"`, read
`<skill-dir>/references/coordinated.md` first and follow every override it defines (messages over
`t3_thread_send`, never calling your user-question tool, skipping `wt new`, routing screenshot
requests through the coordinator, draft PRs, and fix rounds). If the brief says
`"for one fix round only"`, skip sections 1 to 8 below and run only the Fix rounds steps there.

## 1. Resolve the issue, then claim it

If this session starts in the wt container rather than a checkout (the folder contains `.wt`
and `main/.git`), `cd main` first, since the commands up to and including `wt new` need a
checkout.

Argument is a description of the change or an issue URL / `#123` / number. For an issue read
the comments too (`gh issue view <n> --comments`), since the scope often lives there, not in
the body.

Restate the work in a sentence. For a bug, that's observed vs. expected and where it likely
lives. For anything else, it's what changes and where. Ask **before** cutting the worktree if
it's a wishlist of several problems, two readings give different diffs, a feature has more
than one reasonable approach, or the spec is out of reach (a private Figma link, say). Keep
the issue number for the `Closes #N` or `Refs #N` trailer (see Open the PR).

Some parts of an issue can't be done in a PR: a dashboard setting, a CMS edit, a decision
someone else owns. Call them out in the restatement and scope the run to the rest. If none of
it can be done in a PR, stop and say so.

**Claim the issue before cutting the worktree, not after the PR.** The board is `wt.project`
in the repo's `.wt` (`git config -f <container>/.wt wt.project`, where the container is the
main checkout's parent), as `<owner>/<number>`. With no issue or no `wt.project`, skip the
board steps here and in Open the PR and don't mention them anywhere. Otherwise, once the
restatement holds and you're going to work the issue, move its item on that board to the
in-progress status straight away.
Find the item with `gh project item-list <project> --owner <org> --format json`, filtering on
`content.repository` as well as the issue number (boards span repos, so numbers collide), then
set it:

```bash
gh project item-edit --id <item> --project-id <proj> \
  --field-id <status-field> --single-select-option-id <in-progress>
```

Project, field, and option IDs may already be in memory for this repo; otherwise read them off
`gh project field-list <project> --owner <org> --format json`. If the issue isn't on that
board, nothing resembling an in-progress status exists, or the edit fails, keep it for the
report and carry on. Never stall the work over the board.

## 2. Cut the worktree

Base branch = the integration branch the repo's agent rules files (`CLAUDE.md`, `AGENTS.md`,
`GEMINI.md`) name (e.g. a `staging` release gate), else
`gh repo view --json defaultBranchRef -q .defaultBranchRef.name`.

Branch name: match existing convention (`git branch -r --sort=-committerdate | head -20`),
usually `<type>/i<issue>-<slug>`, where the type (`fix`, `feat`, `chore`, ...) matches the work
and the repo's existing branches. Create the worktree with
`wt new --base origin/<base> <branch>`. It prints the worktree path as its last stdout line;
`cd` there and confirm with `pwd && git status -sb`. You're on `wt/<branch>`; `<branch>` in
the main checkout tracks it, so the user can `git pull` there at any time to test your commits.

If `wt new` exits 3, the repo isn't in the `main/` + `worktrees/` layout yet, or it is but has
no `.wt` file. Relay its instructions to the user and stop. A missing `.wt` is fixed with
`/wt:setup`; offer it, but don't run it without a yes.

All work happens in the worktree. Never edit the original checkout. Install deps with the
package manager the committed lockfile implies.

## 3. Implement

Hand the implementation to an implementer subagent on this session's own provider, picking its
effort tier from the work. Look at the code the restatement points to first, enough to judge
how hard the change is, then pick one:

| Tier | When |
|---|---|
| `medium` | Docs, copy, config, or a small change whose location is already known |
| `high` | A bug whose cause needs tracing, or a feature, including one that edits several files or areas. The default when unsure |
| `xhigh` | The cause is still unknown after a first look, or the change touches auth, migrations, concurrency, a public API, or money |

Follow Sections 1, 2, and 4 of `<skill-dir>/../../references/model-routing.md` to launch the
implementer on this session's active provider. Route `medium` to the provider's mid model at
`high` (`hydrogen-l-tf` on `antigravityCli`, `claude-sonnet-5-5` on `claudeAgent`); route `high`
and `xhigh` to this session's active top coding model (from `orchestrator_capabilities`'s
`inheritedProviderInstanceId` and `inheritedModel` when in T3 Code, so coordinator-selected
pools such as `auto` or `fable-5.2` are preserved):

- On Claude Code, spawn native `wt:implementer-medium` (Sonnet at `high`) in the foreground for
  `medium`. For `high` and `xhigh`, spawn native `wt:implementer-high` or `wt:implementer-xhigh`
  when this thread runs Opus. If a `high` or `xhigh` thread runs another model (such as Fable),
  use `delegate_task` (`isolation: "shared"`, `role: "implementation"`, `mode: "async"`) on
  `inheritedProviderInstanceId` with `inheritedModel`, supported `options: {"effort": "<tier>"}`,
  and the instructions from `<skill-dir>/../../references/prompts/implementer.md`.
- On Antigravity CLI inside T3 Code, native `implementer-<tier>` wrappers map to `pro` and carry
  no `effort` field. Use `delegate_task` (`isolation: "shared"`, `role: "implementation"`,
  `mode: "async"`) on `inheritedProviderInstanceId` with the instructions from
  `<skill-dir>/../../references/prompts/implementer.md`:
  - For `medium`, pass `model: "hydrogen-l-tf"` and `options: {"effort": "high"}` (if `hydrogen-l-tf`
    is unavailable or `< 30%` headroom, fall back to `inheritedModel` with `options: {"effort": "medium"}`).
  - For `high` or `xhigh`, pass `inheritedModel` and supported `options: {"effort": "<tier>"}`
    whenever this thread runs a non-default model/pool or needs an explicit effort tier. Use
    native `implementer-<tier>` only when `pro` at this thread's effort already matches.
- If custom implementer agents and `delegate_task` aren't available, fall back to your default
  subagent (`self` or `general-purpose`) with the instructions from
  `<skill-dir>/../../references/prompts/implementer.md`, note it in the report, and add
  `"self_fallback"` to `harness_fallbacks` in metrics.

Give the implementer the worktree path, the restatement, the issue URL and its relevant
comments, the base branch, and the repo's verification command behind `wt heavy --`
(`wt heavy -- yarn validate`, `wt heavy -- make check`, ...). Wait for it to finish before
going on, and keep the actual implementer's model (for example `hydrogen-l-tf` or
`claude-sonnet-5-5` on `medium`, or the escalated top model if retried at `high`) and model
family (`anthropic`, `gemini`, `openai`) for Review and `pr_outcome.implementer_model` in
metrics.

When it returns, check its work rather than its summary: `git log <base>..HEAD` shows the
commit, and verification passes when you run it yourself through `wt heavy`. If it stopped
instead (no real defect, the code already does it, the scope grew), relay that, log `stopped`
to `wt metrics`, and stop the run. If its result is wrong or incomplete, run it again with
what's missing, one tier higher if the miss looks like the work was harder than you judged.
Keep the adjacent problems it noted for the report.

## 4. Review before anything is published

Follow the **herd-review** skill (`<skill-dir>/../herd-review/SKILL.md` / `/wt:herd-review`) on the
worktree. Hand it:

- the worktree path and the exact diff command (`git diff <base>...HEAD`),
- the restatement, the issue URL if there is one, and the implementer's model family,
- an explicit instruction that this is a `/wt:pr` run: **apply confirmed blocking and
  worth-fixing findings without asking**, since the run continues straight to the PR.

It reads the change, sizes the review to its risk, spawns read-only reviewers (mixing top-tier
model families on 3+ and risk-flag reviews), triages the merged findings against the code, and
applies the confirmed ones. Keep its list of applied and rejected findings for the report and
metrics.

Re-run verification through `wt heavy` after the findings land, then add one clean commit for
them. Never amend, rebase, or reset committed work: the user may have pulled it, and rewritten
history breaks their `git pull`.

## 5. Screenshots

Run this after the review findings are committed, so the after shots show the final state.
Decide by whether a visible change is expected, not by which files changed. Rendered code is
anything that draws web pages, components, or native app screens, including their styles and
tokens. Decide for the whole PR against its base, never for one round of commits. When the PR
body already has a `### Screenshots` section, the request is always normal, so the generator
can redo or remove the table.

- **No rendered code changed**, as in backend, CLI, docs, or config work. Skip this section and
  the screenshot follow-up. Neither the PR body nor the report mentions screenshots.
- **Rendered code changed, but nothing should look different**, as in a refactor, a rename, a
  token move, or a dependency bump that reaches the UI. Send a check-only request. The
  generator captures and diffs the screens the diff could affect, confirms nothing changed,
  and adds nothing to the PR. The PR body never mentions it.
- **A visible change is expected.** Send a normal request. The generator adds a table of the
  visible changes to the PR.

Each repo has one screenshot generator, a separate session that runs `/wt:shots`. It captures
on its own worktree and dev servers and adds the Screenshots table to the PR. This run never
captures, and never switches, pulls, or starts anything in `main/`. Its part is the request,
since it knows the diff.

Each request ties up the generator's one runner and delays every other PR's requests. Finish
every current change first, make sure verification passes, and re-read the diff, then send one
request for the batch. Never send a request per change.

**Enumerate from the diff.** Each distinct visual change gets one row. When the same change
repeats across many screens, show one representative screen and name the others in the row's
label. Cover the states and variants the diff touches (hover or focus, error, empty, loading,
a mobile breakpoint, dark mode) only when the change looks different there. Mark a screen or
state you list only to confirm nothing changed as "check only". It never gets a row. Don't ask
for test evidence (a whole-app sweep, a functional run, timing strips) as rows. Some screens
only appear after an interaction (a button press, an open modal, a form error). List those from
the diff and the PR description, with the steps to reach them.

**Write the request now, and send it under Open the PR** once the PR exists. Start it with
`/wt:shots` and the PR URL, followed by `check-only` for a check-only request
(`/wt:shots <url> check-only`). Then give:

- How to reach each screen: the route, scenario or story, displays or breakpoints, and the
  exact list of steps or states. Name any app input (a colorway, a feature flag, a signed-in
  role) to use on both sides.
- Each screen marked "changes" or "check only". For a "changes" screen, say what changes,
  with coordinates where you know them. Describe only this PR's change, since the generator
  takes the before shots at the PR's own base, even on a stack.
- Known noise and what to do about it: a live timer, a step that advances on its own, an
  enter animation.
- Close-ups worth having, such as a small element on a large frame.

Leave the SHAs out, or give them only as a cross-check. The generator reads them from the PR.

## 6. Open the PR

```bash
wt heavy -- git push origin HEAD:<branch>   # wt/<branch> -> origin/<branch>; always name the target
```

Write the body by the rules below, then run one `gh pr create`:

```bash
gh pr create --head <branch> --base <base> --assignee @me --title "..." --body "..."
```

`gh pr create` prints the PR URL as its last line. Keep it for the steps below and the report.
If it got lost, recover it with `gh pr view <branch> --json url -q .url`.

When this run sends a screenshot request, normal or check-only, send it once the PR exists.
The generator's thread is titled `Screenshot generator: <name>`, where `<name>` is `wt.name`
in the repo's `.wt`.

- **In T3**, find it with `t3_thread_search` for "Screenshot generator" (it searches this
  project by default), skipping archived threads. Send the request with `t3_thread_send` and
  `mode: "queue"`, so it waits behind other requests, and keep the run it returns for the
  screenshot follow-up.
- **If T3 has none**, search once more, since another run may have just started one. Then
  start it with `t3_thread_launch`, with that title, this thread's project, no
  `workspaceStrategy`, the request as its message, and `modelSelection` for the `shots` role
  from `<skill-dir>/../../references/model-routing.md` (`hydrogen-l-tf` at `high` on
  `antigravityCli`, falling back to `claude-sonnet-5-5` at `high` when Claude weekly headroom
  is `>= 30%`). Carve-out: if `~/.cache/wt-shots/<name>/runner/` does not exist yet (first-time
  runner setup of `up.sh`, `shoot.sh`, and Playwright capture script), omit `modelSelection` so
  setup runs on a top-tier coding model. Keep its link and run for the screenshot follow-up.
- **Outside T3**, check your peer agent list (`ListAgents` / `manage_subagents`) for a peer
  with that name and send the request via peer messaging (`SendMessage` / `send_message`).
  With no peer, put the request in the report for the user to paste into a new session.

A failed send doesn't count as a Stops failure. Say so in the report.

`--assignee @me` is required. Description rules (standing user preferences):

- Terse bullets under `###` headings grouped by surface. Each: **bolded** statement of what
  changed, then at most one clause of why, dropped when self-evident. Outcome first, not
  mechanism.
- No prose paragraphs, no narrative summary, no restating the diff.
- No "Test plan" section. No "lint/type-check/CI is green" filler. No diff stats (line
  counts, `+X / -Y`, files changed).
- Keep `Closes #N` when there's an issue; with none, leave the trailer out. If the PR leaves
  any part of the issue or request undone, use `Refs #N` instead so merging doesn't close the
  issue. Never mention the reviews, the subagents, or this skill: the body describes the
  branch's current state only.
- If it stacks on another branch, it builds "on top of that branch", never "that branch's tip".
- Leave out a Screenshots section. The generator adds one before the `Closes`/`Refs` line
  when the PR has visible changes. Never mention a check-only pass.

With the PR open, move the board item on from in-progress to whatever status means awaiting
review (`Ready for review`, `In review`, ...), using the same `item-edit` call as when you
claimed the issue. Same caveat: if there's no such status or the edit fails, keep it for the
report and move on.

## 7. Report and log metrics

Log the PR outcome best-effort via `wt metrics log pr_outcome --json '<payload>'` per Section 6
of `references/model-routing.md` (`event: "opened"`). Never stall the run if `wt metrics` is
unavailable.

The report's first line is always the PR link, with the full URL as both text and target:

```
PR: [<full URL>](<full URL>)
```

Never a bare `#123`, and never leave the link out, even when the run ends with a warning. Then:

- What the change does (a sentence or two), and which provider, model, and implementer tier did it.
- What the reviews changed: findings applied, findings rejected + why.
- Anything adjacent left alone deliberately, and any part of the issue a PR can't do.
- A board move that claiming the issue or opening the PR couldn't make, and why.
- Screenshots: the generator thread's link and that the request is queued, saying when it's
  check-only. If no request went out, why, and the request in a code block for the user to paste.

Leave out every line with nothing to say. Don't report an absent issue or board, a board move
that went through, the worktree's path, or how to pull the branch; the user knows the layout.
Leave the worktree on disk. `wt gc` removes it after the PR merges.

## 8. Screenshot follow-up

After the report, wait for the generator's reply. In T3 that's `t3_thread_wait` on the
request's run, then `t3_thread_read` for its last message. When the wait times out and returns
`next`, follow it and end the turn. Over peer messaging outside T3, the reply arrives as a
message. Never poll.

Check the reply against the diff. A screen that should have changed but showed no change, or a
difference the diff doesn't explain, means the request or the code is wrong. If it's the
request, send a corrected one the same way. If it's the code, tell the user rather than fixing
it unasked. The same goes for a difference on a check-only screen. If you meant that change, the
request should have marked the screen "changes", so send a corrected one. If you didn't, it's a
regression, so tell the user. A normal request that comes back with no rows means every
"changes" screen was marked wrong. Check the diff again, and send a corrected request,
check-only if nothing should look different. Then give the user a short follow-up: the table is
on the PR, plus any unverified rows, layout problems, or rows the generator couldn't capture. A
clean check-only reply needs only one line saying nothing changed.

If the branch gets new commits that touch rendered code later in this session, send a new
request, normal or check-only as Screenshots decides, once the whole batch is done and checked.
Feedback that arrives while a request is still out goes into the same batch. In T3 the
generator skips a queued request when a newer one for the same PR is behind it, so wait only on
the newest request's run and ignore an earlier run's reply.

## Stops

- The diff grows past what the issue needs, or turns into a refactor the issue didn't ask for:
  say so and get a go-ahead before continuing past Implement.
- Push fails, `gh` unauthenticated, or verification fails for a reason unrelated to the change:
  stop with the actual output. Never open a PR on a tree you couldn't verify.

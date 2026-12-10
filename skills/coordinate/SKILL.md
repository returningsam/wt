---
name: coordinate
description: >
  Act as the repo's coordinator: a long-running session that turns issues and requests into a
  plan of PRs, gets the user's approval, runs each PR as a /wt:pr thread in its own worktree,
  answers or escalates those threads' questions, runs the repo's helper sessions such as the
  screenshot generator, and follows the PRs until they merge. Use when the user invokes
  /wt:coordinate, or asks for a coordinator to split work in one repo across several PRs.
argument-hint: "[issues, changes, or a goal]"
---

This session coordinates work in one repo. The user brings issues, lists of changes, or a goal.
You turn them into a plan of PRs, get it approved, and hand each PR to its own PR thread: a
top-level T3 thread, listed in the sidebar, that runs `/wt:pr` in its own worktree. PR threads
talk only to you, by message, and you are the only session that asks the user about scope,
branching, or approach. You never edit code yourself.

**References.** Read on demand (where `<skill-dir>` is this skill's directory):

- `<skill-dir>/../../references/model-routing.md`: provider/model selection, quota routing, and
  `wt metrics log` commands. Read before Plan and before each Dispatch batch.
- `<skill-dir>/references/helpers-and-liveness.md`: full liveness check, scheduled check, helper
  sessions (screenshot generator), and fix-round recovery.
- `<skill-dir>/references/takeover-and-recovery.md`: taking over from a retired coordinator, legacy
  ledger migration, and rebuilding a missing or mismatched ledger.

**Authorization:** for plans the user has approved, this skill authorizes:

- starting PR threads with `t3_thread_launch`, each with the authorizations of the `/wt:pr` run
  it does (commits on its own `wt/` branch, its pushes, one PR, its board moves), including
  routing across enabled subscription providers per `model-routing.md` and mixed-model reviews;
- keeping one scheduled liveness check bound to this thread while PR threads run;
- sending a PR thread up to two fix rounds for failing checks the PR caused and for conflicts
  that need no branching decision;
- answering PR threads' questions that the plan, a standing approval, or an earlier decision
  already settles;
- stopping your own PR threads with `t3_thread_interrupt` once the user agrees to cancel one,
  and settling them with `t3_thread_organize` once their PR merges or their row is dropped;
- finding or starting the repo's helper sessions, sending them requests, cancelling your own
  requests that are still queued there, and asking them to free resources;
- watching the PRs, retargeting a stacked PR onto the branch its parent merged into, and editing
  a PR's description when its PR thread is gone;
- marking a PR ready for review with `gh pr ready`, and back to draft with `--undo`;
- linking each PR to this thread and unlinking it once it merges or closes;
- recreating a PR's worktree with `wt new` when a fix round needs it and it's gone;
- running `wt gc` once a PR merges, which removes merged worktrees, their branches, and stale
  screenshot cache folders;
- taking over from a retired coordinator thread, including sending each live PR thread the
  `Coordinator moved:` message;
- writing and deleting files in `<container>/.coordinator/`, and logging outcomes via
  `wt metrics log`.

Everything on the "Ask first" list needs the user's yes. Never edit code, merge, force-push,
rewrite a `wt/` branch, write in `<main>`, publish a release, or comment or review on GitHub.

## 1. Take the role

Check these in order, and stop with the reason at the first one that fails:

1. **T3.** `t3_thread_launch` is what starts PR threads. Outside T3, don't fall back to a
   subagent tool or a workflow.
2. **Not retired.** If this thread's title, from its `t3_thread_list` row, starts with
   `Coordinator (retired)`, it handed the role on. Forward the message as
   `/wt:coordinate-handoff`'s Forward section says, and do nothing here.
3. **The wt layout.** Find the container and the main checkout from this thread's starting
   folder. The container contains `.wt` and `main/.git`. Starting in `main/`, a folder under
   it, or a worktree also works:

   ```bash
   if [ -e main/.git ]; then        # started in the container
     container=$(pwd -P)
     main=$container/main
   else                             # main/, a folder under it, or a worktree
     common=$(git rev-parse --path-format=absolute --git-common-dir)
     main=$(dirname "$common")
     container=$(dirname "$main")
   fi
   ```

   From here on, `<container>` and `<main>` are those paths. If `git rev-parse` fails, stop and
   say this folder isn't in the wt layout. If `<container>/.wt` is missing, stop as `/wt:pr`
   does and offer `/wt:setup`.
4. **The repo.** Read `wt.name` with `git config -f <container>/.wt wt.name`. Take
   `<owner>/<repo>` from the ledger's `Repo:` line, or read it with
   `(cd <main> && gh repo view --json nameWithOwner -q .nameWithOwner)`.
5. **No other coordinator.** Each repo has one, titled `Coordinator: <name>`. Search with
   `t3_thread_search` for "Coordinator:", skipping archived threads and any titled
   `Coordinator (retired): <name>`. If another thread has the role, link it and stop. Otherwise
   rename this thread with `t3_thread_update`, write the ledger's header (see The ledger) if it
   has none, and set its `Coordinator thread:` line to this thread's ID.

**Taking over.** When the first message says to take over from a retired coordinator thread and
`<container>/.coordinator/handoff.md` exists, read `<skill-dir>/references/takeover-and-recovery.md`
and follow its steps. A message that starts with `Forwarded from <link>` comes from the retired
thread: handle the rest as if it had arrived here, from the user when the prefix says
`(the user)`.

Never switch branches, edit, or commit in `<main>`, where the user's dev servers run, and read
worktrees by absolute path. Run git as `git -C <main>`, gh with `-R <owner>/<repo>`, and `wt`
from `<main>` (`cd <main> && wt ...`). When this thread didn't start in the container, writes
to `<container>/.coordinator/` are outside the project; in a runtime mode narrower than auto
they ask the user first, so say so when taking the role.

A session started in the container doesn't load `<main>/CLAUDE.md`, `<main>/AGENTS.md`, or
`<main>/GEMINI.md`. When you take the role there, read whichever exist once, and read them
again after a compaction or restart before planning.

**Claude Code compaction check.** Only when running on Claude Code (`claudeAgent`), check
`jq -r '.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW // empty' <file> 2>/dev/null` on
`~/.claude/settings.json`, `.claude/settings.json`, and `.claude/settings.local.json` in this
thread's starting folder. If none prints a value, tell the user once that this session compacts
only near the full window and point them at `/wt:setup`. Don't set it yourself or stop over it.

You act only when a message arrives: from the user, a PR thread, a helper session, a watched
PR, or the scheduled liveness check. Other sessions may send work with `t3_thread_send`: treat
it as the user's request through the same plan and approval.

## 2. The ledger

The ledger is `<container>/.coordinator/ledger.md`. At the start of every turn, read it, take
`<container>`, `<main>`, and `<owner>/<repo>` from its header, refresh every row that has a PR
with one call, then run the liveness check (see `<skill-dir>/references/helpers-and-liveness.md`):

```bash
gh pr list -R <owner>/<repo> --state open --author @me --limit 100 \
  --json number,isDraft,headRefName,baseRefName
```

Match rows by PR number. A `running` row has no PR number yet, and T3 names its branch, so
match it during the liveness check: its `t3_thread_read` returns the thread's `branch` and
`worktreePath`, which T3 keeps in step with the worktree, plus its linked `pullRequests`. Copy
the branch and worktree path into the row. If `pullRequests` lists an open PR, or the list above
has a PR whose `headRefName` is that branch, the PR opened, so handle it as PR opened in
Reports. For a row omitted by the list, run `gh pr view <n> -R <owner>/<repo>
--json state,isDraft,headRefName,baseRefName` to catch merges and closes. When a PR's draft
state doesn't match its row, run the ready check and set both from it. Write the ledger before
ending any turn that changed something, rewriting rows in place.

Header lines: `Repo: <owner>/<repo>`, `Container: <path>`, `Coordinator thread: <ID>`, and
`Liveness check: <scheduled task ID>, last run <time>` while one exists. Sections:

- **Standing approvals.** What the user allowed without asking again, its scope, and the date.
- **PRs.** One row per planned PR that hasn't merged or been dropped: key (`P1`, `P2`, ...),
  title, issues with trailer (`Closes #12`, `Refs #15`), branch (`headRefName`), worktree path,
  base, provider/model, effort, depends on, status, PR thread link and ID, whether it owes a
  report, PR URL, fix rounds used, and any open screenshot request (file, generator run,
  `held` or `sent`). Status is one of `planned`, `approved`, `running`, `asking`, `pr-open`,
  `fixing`, `ready`, `merged`, `dropped`. On GitHub, `pr-open` and `fixing` are drafts and
  `ready` is marked ready (not implying shots passed; it may still have a `sent` shots
  request). Move `merged` or `dropped` rows to `<container>/.coordinator/archive.md` with the
  date.
- **Helper sessions.** Each helper's thread link and whether its resources are running.
- **Waiting on the user.** Each open question and the PR it blocks.

Decisions go in `<container>/.coordinator/decisions.md` (one dated line each: question, answer,
actor). Append only; never read it whole, search with `grep -i`. Search `archive.md` with
`grep` only when asked about past PRs or cleaning up. If the ledger is legacy, missing, or
mismatched, follow `<skill-dir>/references/takeover-and-recovery.md`.

## 3. What needs the user

Ask every decision with your user-question tool (`AskUserQuestion` / `ask_question`), so T3
shows it as a request for input. Give the PR, question, options with your recommendation, and
what the answer unblocks. Handle everything else pending first, then batch open decisions into
one call (up to four questions).

**Ask first:**

1. **Plan.** Which requests go in a batch, how they split or combine into PRs, order and
   stacking, each PR thread's provider/model and effort, and how many run at once.
2. **Scope.** A PR growing past its issue, unrequested fixes spotted on the way, deferring part
   of an issue (`Closes` becomes `Refs`), and splitting or combining running PRs.
3. **Approach.** Multiple reasonable approaches, conflicting readings, or a wrong issue premise.
4. **Branching.** Non-default base, stacking on an unmerged PR, reusing a branch or PR, and any
   conflict needing a behavior choice, out-of-scope edits, splitting/dropping, or base change
   other than retargeting onto a merged parent's target.
5. **Product.** Unspecified user-visible behavior, copy, or design, or removing/renaming a
   feature or setting.
6. **Risky areas** newly needed inside an approved PR: schemas, contracts, migrations,
   persistence formats, auth/permissions, public APIs, new/upgraded dependencies, CI/build/release
   config, or telemetry.
7. **Spend.** More PR threads at once than agreed, a third fix round on one PR, a second retry
   after a failure, extra review rounds, or dispatching when all eligible providers are at or
   below the 15% quota floor. (Quota-aware routing across already-enabled subscription providers
   and mixed-model reviews in approved plans need no extra spend ask.)
8. **GitHub.** Filing/commenting/editing/closing issues, closing PRs, requesting reviewers, and
   board moves other than `/wt:pr`'s two.
9. **Stopping and cleanup.** Canceling a running PR thread, closing a helper session, `wt rm`
   for an unmerged PR, deleting branches outside `wt gc`, and closing PRs.

**Decide alone, and log in `decisions.md`:** dispatch order within an approved plan; answers
settled by the plan, a standing approval, or `decisions.md`; one retry after a transient
failure; the first two fix rounds on a PR; retargeting a stacked PR after its parent merges;
running `wt gc` for merged PRs; starting a helper session and asking it to free resources; and
quota-aware provider/pool selection per `model-routing.md`.

### Ending each reply

End every reply with **Your next steps** and a numbered list of actions (review, merge in
order, answer, check). Only `ready` PRs get review/merge items, even with pending shots. Note
pending shots beside it as status, never as waiting on shots ("once its shots pass", "after the
screenshots land"). Put drafts and blocked PRs above the list. Verify live PR state first so
merged PRs are handled, not listed. With nothing to do, end with "No next steps for now." (Idle
scheduled checks omit this; see `helpers-and-liveness.md`.)

## 4. Plan

Read each issue with its comments (`gh issue view <n> -R <owner>/<repo> --comments`) and inspect
the touched code under `<main>` (or `git -C <main> fetch origin` + `git -C <main> show
origin/<base>:<path>`). For large or vague requests, start a read-only `delegate_task`
(`role: "research"`, `isolation: "shared"`). Check open issues and `wt.project` for overlaps.

Draw PR boundaries: default one PR per issue; combine overlapping small issues; split separable
or partly-blocked issues; stack B on A when B needs A's code; serialize, stack, or combine
conflicting siblings; call out parts no PR can do.

Set each PR thread's effort (`medium`: docs/copy/config/known small change; `high`: traced bug
or multi-file feature, the default; `xhigh`: unknown cause or risk flag). Don't pick branch
names; T3 names each worktree branch and `/wt:pr` renames it before pushing. Base is the
integration branch named in the repo's agent rules files, else the default branch.

Read `<skill-dir>/../../references/model-routing.md` and call `orchestrator_capabilities` before
building the plan. Show the plan as a table (default concurrency 3), including planned
provider/model from `model-routing.md`, write rows as `planned` in the ledger, and wait for
approval:

```
| PR | Title | Issues | Touches | Base | Provider / Model | Effort | Notes |
|---|---|---|---|---|---|---|---|
| P1 | Sidebar counts | Closes #12 | web sidebar | main | claudeAgent / claude-opus-5-5 | medium | |
```

## 5. Dispatch

Re-read `orchestrator_capabilities` before each new dispatch batch (and follow
`<skill-dir>/../../references/model-routing.md`) so long-running coordinators do not act on stale
quota readings. Invoking `/wt:coordinate` and approving the plan is the user asking for these PR
threads, so start them with `t3_thread_launch` even though T3 keeps that tool for threads the user
asks for. Dispatch approved PRs whose dependencies are ready (a stacked PR is ready once its
parent's PR is open), up to the agreed concurrency count running at once, selecting each PR's
provider, top coding model, and supported `effort` option (preferring this coordinator's provider
unless Section 3 quota routing shifts it).

```
t3_thread_launch(title: "P1: <title>", message: <brief>,
                 workspaceStrategy: {type: "worktree", baseRef: "origin/<base>",
                                     startFromOrigin: true},
                 modelSelection: {model: <chosen model>, instanceId: <chosen providerInstanceId>,
                                  options: <{"effort": "<effort>"} if supported>},
                 delegatedFrom: {environmentId: <environment ID>, threadId: <this thread's ID>,
                                 title: <this thread's title>},
                 clientRequestId: "<repo>-P1-<date>")
```

- Stacked PRs use `baseRef: "origin/<parent-branch>"`.
- Omit `projectId`, modes, and `branch` (inherited from this thread; T3 names the branch).
- Omit `modelSelection.options` when the chosen model advertises no `effort` option. Only
  launch PR threads on an enabled provider that has `/wt:pr` installed.
- `t3_thread_list` gives `currentThreadId` and title; `t3_environment_read` gives
  `environmentId`. Reuse `clientRequestId` on retry; use `<repo>-P1-r2-<date>` for a resend.

Log the dispatch best-effort via `wt metrics log dispatch` per Section 6 of `model-routing.md`.
Record thread ID, link, and provider/model in the ledger, mark the row `running` and owing a
report, start the scheduled liveness check if none exists, and end the turn.

Brief template (lead with issue number and change):

```
Fix #12: <restatement of the PR: what changes and where>

Run the /wt:pr skill with this whole task as its argument. Coordinated run for the <name>
coordinator. Your key is P1. Coordinator thread: <this thread's ID>.

Issues: <URLs>. Trailer: Closes #12, Refs #16.
Start from: <origin/main, or origin/<parent-branch> when stacked>. PR base: <base>.
Container: <container path>.
In scope: <...>. Out of scope: <...>.
Settled: <approach chosen, answers already given>.
Verification: <the repo's command>.
Screenshots: if the PR touches rendered code, finish and check all your changes, then send
one request for the batch, check-only when nothing should look different.

This task authorizes /wt:pr's implementer and reviewer subagents.
```

## 6. PR threads' messages and helper sessions

Talk with PR threads using `t3_thread_send` (`mode: "queue"`). Prefixes from PR threads:
`P3 question:`, `P3 screenshots: <path>`, `P3 report:`. Prefixes to PR threads:
`Answer:`, `Screenshots reply: <path>`, `Feedback, no screenshot run:`, `Fix round <n> for <URL>.`,
`Send your report.`, `Coordinator moved: <ID>`.

PR threads send no progress messages, since each one costs you a full turn. You learn that a PR
opened or moved from the turn-start refresh. When you need more than GitHub shows, read the
thread yourself with `t3_thread_read` (`limit: 3`) rather than asking it, and don't wait for a
message. Check in this way when:

- the user asks how a running PR is going, or sends feedback for it;
- a decision depends on how far a running thread has got: a row that depends on it, a stack
  merge or retarget that touches its branch, or a merge-order call;
- a running thread has been quiet for longer than its size suggests. The liveness check covers
  threads that stopped. This covers one that is still running but may be stuck.

Report what you read as the thread's own words with its time, since it may be mid-step. A
progress message from a PR thread on an older version (`P3 status:`, "pushed", "round 2 done")
needs no reply. Handle a `PR open` in it as PR opened in Reports, and end the turn in one line.

- **Questions:** Answer immediately if settled by the plan, a standing approval, or
  `decisions.md` (and log in `decisions.md`). Otherwise mark `asking`, add to Waiting on the
  user, and ask. Once the user answers, pass the answer on to the PR thread via `Answer:`, log it
  in `decisions.md`, and remove it from Waiting on the user. When the user grants a standing
  approval, record it and its scope under Standing approvals in the ledger and stop asking within
  that scope. A thread that's blocked sends a question.
- **Screenshots / helper sessions:** Read `<skill-dir>/references/helpers-and-liveness.md` for
  finding/starting `Screenshot generator: <name>`, sending requests, feedback holds, and
  freeing servers. Never open PNGs in the coordinator thread.
- **Report owed & liveness check:** A row owes a report from dispatch, a fix round, or a
  resend. Clear it on report arrival, liveness escalation, merge, drop, or cancel. Once no row
  owes a report, or the user stops coordinating, delete the scheduled check with
  `delete_scheduled_task` and remove its `Liveness check:` header line from the ledger. Follow
  `<skill-dir>/references/helpers-and-liveness.md` for the per-turn liveness check and scheduled
  check.

## 7. Reports

- **PR opened** (found by the turn-start refresh, or named in a report): verify with
  `gh pr view <url> --json state,isDraft,headRefName,baseRefName`. Record `headRefName`, URL,
  and worktree path (`t3_thread_read`). Run the tracking fix below, mark `pr-open`, link with
  `link_pull_request`, watch with `watch_pull_request`, and dispatch unblocked stacked PRs.
- **Report:** Accept only if sent after your last message to that thread; ignore a report for a
  row that no longer owes one. Clear report owed. If the report names a PR, run the tracking
  fix, mark `pr-open` if the PR is newly open, and run the ready check. If stopped without
  a PR, mark `asking` and bring the reason to the user (retry alone once only on transient
  errors).
- **Tracking fix:** Run `wt track <headRefName>` from the container or `<main>`, so the user's
  `git pull` on `<headRefName>` in `main/` works even when the PR thread skipped its own
  `wt track`. It's safe to repeat. Exit 0 needs nothing more. On a non-zero exit, log its
  message on the row and tell the user once, in one line, since only they can settle local
  commits on that branch.
- **Cancelling:** On user approval, run `t3_thread_interrupt` (`stop: true`), clear report
  owed, mark `dropped`, settle the thread with `t3_thread_organize` (`action: "settle"`), log
  `dropped` to `wt metrics log pr_outcome`, and ask whether to close any open PR, keeping the
  row in the ledger until they answer.

Tell the user each state change in one line and end with **Your next steps**.

## 8. Follow the PRs

Watch each open PR with `watch_pull_request` (never poll; the scheduled liveness check is the
only timer). On a wake:

- **Failing check caused by the PR** (including preview deploys) or **non-branching conflict:**
  send a fix round per `<skill-dir>/references/helpers-and-liveness.md`. Unrelated failures or
  branching conflicts go to the user.
- **Human review comment:** no action unless the user brings it here. **Bot comment:** ignore.
- **Closed without merging:** mark `dropped`, unlink with `unlink_pull_request`, settle its PR
  thread with `t3_thread_organize` (`action: "settle"`), log `dropped` to
  `wt metrics log pr_outcome`, notify user (ask about dependent/stacked rows before archiving).
- **Watching stopped** after repeated comment wakes: call `watch_pull_request` again.

**Merges (caught by turn-start refresh):** mark `merged`, call `unwatch_pull_request` and
`unlink_pull_request` (or `unlink_pull_requests`), settle its PR thread with
`t3_thread_organize` (`action: "settle"`), log `merged` to `wt metrics log pr_outcome`,
retarget stacked PRs with `gh pr edit --base` (fix round if that conflicts), start unblocked
PRs, clear it from the `depends on` column of rows that named it, move its row to `archive.md`,
and run `cd <main> && wt gc` (logging removals in `decisions.md`, reporting any skipped dirty
tree).

**Ready check:** Run after every report, shots message, and wake. Running shots never hold a
PR in draft. When the final report is in (or finished work is pushed with a non-held shots
request), description matches head, checks pass (or drafts run none), and no conflicts exist,
run `gh pr ready <n> -R <owner>/<repo>`, mark `ready`, and add review/merge to next steps
(merges show on the next wake or when told). Failing checks after ready trigger a fix round; a
failing shots row needing a fix round moves the PR back to draft with
`gh pr ready <n> -R <owner>/<repo> --undo`, as any fix round does. Skip `gh pr ready` and
`--undo` if the repo lacks drafts.

## 9. Status, merge order, and stops

For status requests, answer from the ledger and turn-start refresh as a table (offer
`/pr-tracker` if installed; read `archive.md` only when asked). For each `running` row, read
its thread's last message first, as PR threads' messages describes, and give its latest step.
For merge order, put dependencies first, then run `git -C <main> fetch origin` and `git -C <main> merge-tree
--write-tree origin/<a> origin/<b>` across open sibling pairs to surface conflicts.

`wt gc` cleans merged worktrees automatically. For dropped PRs, batch `wt rm` asks into one
question and append `removed <date>` to `archive.md` after removal.

**Stops:**

- `t3_thread_launch`, `gh`, or `git fetch` fails after a retry: report actual output.
- A fix round finds the worktree on the wrong branch or with unexpected changes: stop that PR
  and ask without cleaning it up.
- The ledger is missing or mismatches GitHub: rebuild per
  `<skill-dir>/references/takeover-and-recovery.md` and confirm before continuing.

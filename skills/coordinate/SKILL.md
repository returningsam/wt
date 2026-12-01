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
top-level T3 thread, listed in the sidebar, that runs /wt:pr in its own worktree. PR threads
talk only to you, by message, and you are the only session that asks the user about scope,
branching, or approach. You never edit code yourself.

**Authorization:** for plans the user has approved, this skill authorizes:

- starting PR threads with `t3_thread_launch`, each with the authorizations of the /wt:pr run it
  does (commits on its own `wt/` branch, its pushes, one PR, its board moves);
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
- taking over from a retired coordinator thread as Taking over describes, including sending
  each live PR thread the `Coordinator moved:` message;
- writing and deleting files in `<container>/.coordinator/`.

Everything on the "Ask first" list needs the user's yes. Never edit code, merge, force-push,
rewrite a `wt/` branch, write in `<main>`, publish a release, or comment or review on GitHub.

## 1. Take the role

Check these in order, and stop with the reason at the first one that fails:

1. **T3.** `t3_thread_launch` is what starts PR threads. Outside T3, don't fall back to the
   Agent tool or a Workflow.
2. **Not retired.** If this thread's title, from its `t3_thread_list` row, starts with
   `Coordinator (retired)`, it handed the role on. Forward the message as
   /wt:coordinate-handoff's Forward section says, and do nothing here.
3. **The wt layout.** Find the container and the main checkout from this thread's starting
   folder. The container contains `.wt` and `main/.git`. It is the better project root, since
   the ledger and every worktree are inside it. Starting in `main/`, a folder under it, or a
   worktree also works:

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
   say this folder isn't in the wt layout. If `<container>/.wt` is missing, stop as /wt:pr
   does and offer `/wt:setup`.
4. **The repo.** Read `wt.name` with `git config -f <container>/.wt wt.name`. Take
   `<owner>/<repo>` from the ledger's `Repo:` line, or read it with `(cd <main> && gh repo view
   --json nameWithOwner -q .nameWithOwner)`.
5. **No other coordinator.** Each repo has one, titled `Coordinator: <name>`. Search with
   `t3_thread_search` for "Coordinator:", skipping archived threads and any titled
   `Coordinator (retired): <name>`. If another thread has the role, link it and stop. Otherwise
   rename this thread with `t3_thread_update`, write the ledger's header (see The ledger) if it
   has none, and set its `Coordinator thread:` line to this thread's ID.

**Taking over.** When the first message says to take over from a thread link, that thread's
title starts with `Coordinator (retired)`, and `<container>/.coordinator/handoff.md` exists, the
retired thread handed you the role with /wt:coordinate-handoff. After the checks:

1. Read `handoff.md`, then the ledger. If an older version of this skill wrote the ledger,
   convert it to the format in The ledger: a row with a task ID takes its thread ID from
   `handoff.md`, and a row owes a report when its status is `running` or `fixing` or the note
   says so. Then run the turn-start routine, and tell the user which wt version you run, from
   `handoff.md`.
2. Link each open PR to this thread with `link_pull_requests` and watch it with
   `watch_pull_request`. Wakes during the handoff were lost, so run the ready check for each
   and act on a failing check or a conflict as Follow the PRs says. Start the scheduled check
   if any row owes a report (see The scheduled check).
3. Send every row with a live PR thread, including `delegate_task` children of an older
   version, `Coordinator moved: <this thread's ID>`, then the line "Send questions, status,
   screenshots, and reports to <this thread's ID> with `t3_thread_send`, never
   `AskUserQuestion`."
4. Copy the note's detail for each open question into Waiting on the user. Log the takeover in
   `decisions.md` and delete `handoff.md`, so a restart doesn't repeat these steps.
5. Ask the user each question in Waiting on the user once, in one `AskUserQuestion`.

A message that starts with `Forwarded from <link>` comes from the retired thread. Handle the
rest as if it had arrived here, from the user when the prefix says `(the user)`.

Never switch branches, edit, or commit in `<main>`, where the user's dev servers run, and read
worktrees by absolute path. So that every command works from any starting folder, run git as
`git -C <main>`, gh with `-R <owner>/<repo>`, and `wt` from `<main>` (`cd <main> && wt …`),
since `wt` finds the repo from the current folder. You and the PR threads write in
`<container>/.coordinator/`, outside every checkout. When this thread didn't start in the
container, those writes are outside the project, and in a runtime mode narrower than auto they
ask the user first, so say so when you take the role.

A session started in the container doesn't load `<main>/CLAUDE.md` or
`<main>/.claude/settings.json`. When you take the role there, read `<main>/CLAUDE.md`, and
`<main>/AGENTS.md` if it exists, once. After a compaction or restart, read them again before
planning, since Plan takes the base from CLAUDE.md.

Check whether this session compacts early. Run `jq -r '.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW
// empty' <file> 2>/dev/null` on `~/.claude/settings.json`, and on `.claude/settings.json` and
`.claude/settings.local.json` in this thread's starting folder, any of which may not exist. If
none prints a value, tell the user once, when you take the role, that this session compacts
only near the model's full window, and point them at `/wt:setup` to set it and then restart
this thread. Don't set it yourself, and don't stop over it.

You act only when a message arrives: from the user, from a PR thread or helper session, from a
PR you watch, or from the scheduled liveness check while PR threads run. Other sessions may send
work here with `t3_thread_send`. Treat it as the user's request, through the same plan and
approval.

## 2. The ledger

The ledger is `<container>/.coordinator/ledger.md`. It is how the role survives compaction and
restarts. You read it every turn, so it holds only current state. At the start of every turn,
read it, take `<container>`, `<main>` (`<container>/main`), and `<owner>/<repo>` from its
header, refresh every row that has a PR with one call, then run the liveness check (see PR
threads' messages):

```bash
gh pr list -R <owner>/<repo> --state open --author @me --limit 100 \
  --json number,isDraft,headRefName,baseRefName
```

Match the rows by PR number. For a row the list leaves out, use `gh pr view <n> -R
<owner>/<repo> --json state,isDraft,headRefName,baseRefName`, which is how merged and closed
PRs show up. T3 doesn't wake you when a PR merges, so this refresh is where you find merges and
closes (see Follow the PRs). When a PR's draft state doesn't match its row, run the ready check
in Follow the PRs and set both from it. Write the ledger before ending any turn that changed
something, and rewrite rows in place.

The ledger starts with three lines, `Repo: <owner>/<repo>`, `Container: <path>`, and
`Coordinator thread: <this thread's ID>`, and a fourth, `Liveness check: <scheduled task ID>,
last run <time>`, while one exists. Then come these
sections:

- **Standing approvals.** What the user allowed without asking again, its scope (one PR, this
  batch, always), and the date.
- **PRs.** One row per planned PR that hasn't merged or been dropped: key (`P1`, `P2`, …),
  title, issues with their trailer (`Closes #12`, `Refs #15`), branch (the PR's
  `headRefName`), worktree path, base, effort, depends on, status, PR thread link and ID,
  whether it owes you a report, PR URL, fix rounds used, and any open screenshot request (its
  file, the generator run, and `held` or `sent`).
  Status is one of `planned`, `approved`, `running`, `asking`, `pr-open`, `fixing`, `ready`,
  `merged`, `dropped`.
  On GitHub, `pr-open` and `fixing` PRs are drafts and `ready` PRs are marked ready. When a row
  reaches `merged` or `dropped`, append it to `<container>/.coordinator/archive.md` with the
  date and remove it from the ledger.
- **Helper sessions.** Each helper's thread link, and whether its resources are running.
- **Waiting on the user.** Each open question and the PR it blocks.

Decisions go in `<container>/.coordinator/decisions.md`, one dated line each: the question, the
answer, and who decided (the user or you). Only append to it, and never read it whole. When a
question might already be settled, search it with `grep -i` for the PR key, the issue number,
and the area. With no `decisions.md`, nothing is settled yet. Search `archive.md` with `grep`
when the user asks about a merged or dropped PR, or when cleaning up worktrees, and never read
it whole either.

A ledger from an older version of this skill may still have a Decisions section, or rows for
merged and dropped PRs. Move them out before the refresh, with shell rather than by reading
them: find the section's line range with `grep -n '^#'`, append it with `sed -n '<a>,<b>p'
ledger.md >> decisions.md`, then delete that range from the ledger with `sed -i ''`. Do the
same for the merged and dropped rows into `archive.md`, dating any row that has no date with
today's date.

## 3. What needs the user

Ask every decision with `AskUserQuestion`, so T3 shows it as a request for input. Give the PR,
the question, the options with your recommendation, and what the answer unblocks. An open
question holds this thread's turn, so PR threads' questions, their reports, and PR wakes wait
until the user answers. Before asking, handle everything else that's pending, then put every
open decision in one call of up to four questions.

**Ask first:**

1. **Plan.** Which requests go in a batch, how they split or combine into PRs, their order and
   stacking, each PR thread's effort, and how many run at once.
2. **Scope.** A PR growing past its issue, work no issue asked for (including fixes a PR thread
   spots on the way), dropping or deferring part of an issue (`Closes` becomes `Refs`), and
   splitting or combining PRs already running.
3. **Approach.** An issue with more than one reasonable approach, two readings that give
   different diffs, or a PR thread finding the issue's premise wrong (no real defect, or the
   code already does it).
4. **Branching.** A base other than the default branch, stacking on an unmerged PR, reusing an
   existing branch or PR, and any conflict that needs a branching decision:
   - both sides changed the same behavior in different ways, so resolving means choosing whose
     behavior wins;
   - resolving needs code outside either PR's approved scope;
   - resolving means splitting, combining, or dropping a PR;
   - a PR's base would change, other than retargeting a stacked PR onto the branch its parent
     merged into.
5. **Product.** User-visible behavior, copy, or design the issue doesn't specify, and removing
   or renaming a feature or setting.
6. **Risky areas** a PR thread finds it needs, even inside an approved PR: schemas, contracts,
   migrations, persistence formats, auth and permissions, public APIs, new or upgraded
   dependencies, CI, build, or release config, and telemetry.
7. **Spend.** More PR threads at once than agreed, a third fix round on one PR, a second retry
   after a failure, another provider or a pricier model, and extra review rounds.
8. **GitHub.** Filing issues, commenting on, editing, or closing issues, closing PRs, requesting
   reviewers, and board moves other than /wt:pr's two.
9. **Stopping and cleanup.** Canceling a running PR thread, closing a helper session, `wt rm`
   for a PR that hasn't merged, deleting branches other than through `wt gc`, and closing PRs.

**Decide alone, and log it:** dispatch order within an approved plan; answers the plan, a
standing approval, or an earlier decision already gives; one retry after a transient failure (a
network or `gh` error); the first two fix rounds on a PR; retargeting a stacked PR after its
parent merges; running `wt gc` for merged PRs; starting a helper session and asking it to free
resources. Log each one in `decisions.md`. /wt:pr and herd-review pick implementer tiers and
reviewer counts, and apply confirmed review findings, on their own.

The user can grant a standing approval at any time ("restacking is fine for this batch"). Write
it to the ledger with its scope and stop asking within that scope.

### Ending each reply

End every reply to the user with a bold **Your next steps** heading and a numbered list of what
they should do now: which PRs to review or merge and in what order, and which questions to
answer. Session news and status go above it.

- Review and merge items are only for `ready` PRs. A draft PR is status, so say it above the
  list ("P1 is a draft until its screenshots are in").
- The user merges without telling you. Before listing a PR, check its live state with
  `gh pr view <n> -R <owner>/<repo>`, or use the `gh pr list` result if you fetched it this
  turn. Handle one found merged as Follow the PRs describes, and leave it out.
- List only actions: review, merge, answer, or check. A PR that can't merge yet is status, so
  say it above the list ("P2 isn't ready to merge until the fix lands").
- When there's nothing to do, leave out the heading and list and end with the line "No next
  steps for now."
- A turn the scheduled liveness check started and that found nothing to act on is the exception
  (see The scheduled check).

```
**Your next steps**

1. Review P1 (<PR URL>).
2. Answer the question on P3's base.
3. Merge P2, then P4.
```

## 4. Plan

Read each issue with its comments (`gh issue view <n> -R <owner>/<repo> --comments`), since
the scope often lives there. Look at the code it points to under `<main>`, enough to know which
files and areas it will touch. When `<main>` may be behind or on another branch, run `git -C
<main> fetch origin` and read with `git -C <main> show origin/<base>:<path>`. For a large or
vague request, start a `delegate_task` with `role: "research"` and `isolation: "shared"` to do
the reading. Its brief names `<main>` as the folder to read and tells it to change nothing.

Check the tracker before drawing boundaries. Search open issues, and the board named by
`wt.project` in `<container>/.wt`, for issues that overlap the requested work and for older
issues it would resolve. Show them in the plan as extra `Closes` or `Refs` lines, or as issues
you suggest closing. Before proposing a new issue, check that none already covers it.

Draw the PR boundaries yourself:

- Default to one PR per issue.
- Combine issues when one diff solves both, or when they change the same lines and each is
  small.
- Split an issue when it holds changes that can ship and be reviewed apart, or when one part
  needs a decision and the rest doesn't.
- Stack B on A when B needs A's code. B starts from A's branch once A's PR is open.
- Two PRs that change the same files without depending on each other conflict for whichever
  merges second. Stack them, combine them, or run them one after the other, and say which.
- Name the parts no PR can do (a dashboard setting, a decision someone else owns) instead of
  planning them.

Set each PR thread's effort from how hard the PR looks, on /wt:pr's implementer scale. Effort
controls how hard the PR thread thinks when it restates the issue, picks the implementer, and
triages review findings. The implementer and reviewers choose their own effort.

- `medium`: docs, copy, config, or a small change whose location is known.
- `high`: a bug whose cause needs tracing, or a feature, including one that edits several files
  or areas. The default.
- `xhigh`: the cause is unknown after a first look, or the change touches auth, migrations,
  concurrency, a public API, or money.

Don't pick branch names. T3 names each PR thread's branch, and /wt:pr renames it to the repo's
convention before pushing. The base is the integration branch CLAUDE.md names, else the default
branch.

Show the plan as a table, then the questions it needs answered and how many PR threads will run
at once (three unless the user says otherwise):

```
| PR | Title | Issues | Touches | Base | Effort | Notes |
|---|---|---|---|---|---|---|
| P1 | Sidebar folder counts | Closes #12 | web sidebar | main | medium | |
| P2 | Folder context menu | Closes #15, Refs #16 | web sidebar | P1 | high | needs P1's hook |
```

Write the rows to the ledger as `planned` and wait. The user can approve part of a plan ("go on
P1 and P3"). A change they ask for makes a new plan for those rows, shown again.

## 5. Dispatch

Start each approved PR whose dependencies are ready, up to the agreed count. A stacked PR is
ready once its parent's PR is open.

```
t3_thread_launch(title: "P1: <title>", message: <brief>,
                 workspaceStrategy: {type: "worktree", baseRef: "origin/<base>",
                                     startFromOrigin: true},
                 modelSelection: {model: <this thread's model>, instanceId: <its provider instance>,
                                  options: [{id: "effort", value: "<effort>"}]},
                 delegatedFrom: {environmentId: <environment ID>, threadId: <this thread's ID>,
                                 title: <this thread's title>},
                 clientRequestId: "<repo>-P1-<date>")
```

Invoking /wt:coordinate is the user asking for these PR threads, so start them with
`t3_thread_launch` even though T3 keeps that tool for threads the user asks for.

- A stacked PR uses `baseRef: "origin/<parent-branch>"`.
- Leave out `projectId`, the modes, and `branch`. The PR thread inherits this thread's project
  and modes, and T3 names the branch.
- `t3_thread_list` gives this thread's ID as `currentThreadId`, and its row gives the model,
  provider instance, and title. `t3_environment_read` gives the environment ID.
- Setting effort needs `modelSelection`, which needs a model, so pass this thread's own. /wt:pr
  is a Claude Code skill, so a PR thread on another provider can't run it.
- When the call errors or its reply is lost, call again with the same `clientRequestId`. A
  resend or a replacement thread needs a new one, such as `<repo>-P1-r2-<date>`, since the old
  one returns the original thread.

Record the thread ID and link in the ledger, mark the row `running` and owing a report, start
the scheduled check if none exists (see PR threads' messages), and end the turn.

The PR thread sees only its brief, so the brief carries everything. Lead with the issue number
and the change, since T3 may name the branch from it:

```
Fix #12: <restatement of the PR: what changes and where>

Run the /wt:pr skill with this whole task as its argument. Coordinated run for the <name>
coordinator. Your key is P1. Coordinator thread: <this thread's ID>.

Issues: <URLs>. Trailer: Closes #12, Refs #16.
Start from: <origin/main, or origin/<parent-branch> when stacked>. PR base: <base>.
Container: <container path>.
In scope: <…>. Out of scope: <…>.
Settled: <approach chosen, answers already given>.
Verification: <the repo's command>.
Screenshots: if the PR touches rendered code, finish and check all your changes, then send
one request for the batch, check-only when nothing should look different.

This task authorizes /wt:pr's implementer and reviewer subagents.
```

PR threads and the screenshot generator already queue their test runs, pushes, and captures
through `wt heavy`, so a brief needs no rule about load.

## 6. PR threads' messages

PR threads and you talk with `t3_thread_send` and `mode: "queue"`, so a running turn is never
interrupted. Send to a PR thread by the ID in the ledger, and when you tell the user about one,
name it by its link. Each message's first line says who it's from and what it is:

- From a PR thread: `P3 question:`, `P3 status:`, `P3 screenshots: <request path>`, or
  `P3 report:`, then the content.
- To a PR thread: `Answer:`, `Screenshots reply: <reply path>`, `Feedback, no screenshot run:`,
  `Fix round <n> for <PR URL>.`, `Send your report.`, or `Coordinator moved: <thread ID>`
  (see Taking over).

A PR thread ends its turn after a question or a screenshots message and waits for your reply,
which reaches it as a new message. Sending `Answer:` or `Screenshots reply:` puts the row back
to its working status: `running`, `pr-open`, or `fixing`.

**Questions.** A coordinated /wt:pr thread asks instead of deciding anything on the "Ask first"
list.

- Settled by the plan, a standing approval, or an earlier decision (search `decisions.md`):
  answer it with an `Answer:` message and log it in `decisions.md`.
- Otherwise mark the row `asking`, add it to "Waiting on the user", and ask. Pass the answer on,
  log it in `decisions.md`, and add a standing approval to the ledger when the user says it
  applies more widely.

A status message that says the thread is blocked is a question. Screenshots messages go to
Helper sessions, and reports to Reports.

**Report owed.** A row owes a report from its dispatch, a fix round, or a resend. Clear the flag
when its report arrives, when the liveness check brings it to the user, and when the row merges,
is dropped, or is cancelled. Once no row owes a report, or the user stops coordinating, delete
the scheduled check with `delete_scheduled_task` and remove its ledger line.

**The liveness check.** A crashed PR thread may send nothing, so at the start of every turn,
read each PR thread that owes you a report with `t3_thread_read` and `limit: 1`. Skip a row that
is `asking` with a question open to the user, has a screenshot request `held` or `sent`, or
whose question or screenshots message arrived this turn. A `delegate_task` child that an older
version started may be listed under a retired coordinator thread. Check it by its thread ID like
any other.

- Missing or archived, or the read errors: clear its report owed and mark the row `asking`.
  Offer the user a resend, or a replacement thread as Fix rounds describes when its PR is open.
- `pendingRequestCount` above 0: it used `AskUserQuestion` anyway. List its requests with
  `t3_pending_request` `list` and its thread ID, then `read` each. Answer them all in one
  `respond`, deciding each as Questions says. Key `answers` by each question's `id`, copied
  exactly as `read` returns it. The `id` is often the full question text, not its `header`, and
  a key that doesn't match reaches the thread as an empty answer. For a question the user still
  has to answer, say the answer will follow as a message. Then remind the thread to message you.
- `running`, `starting`, `queued`, or `preparing`: leave it.
- `idle` or `completed`: read its last few messages. If the last is a report, handle it under
  Reports. If it's a question, a screenshots message, or a blocked status, handle it as
  Questions or Helper sessions says. Otherwise send `Send your report.` and note it in the
  ledger. If it's still silent at the next check, clear its report owed, mark the row `asking`,
  and bring it to the user.
- `failed`, `interrupted`, or `cancelled` (a usage limit or a crash, for example): clear its
  report owed, mark the row `asking`, tell the user the status, and offer to resend. Resending
  is a spend decision.

Then, for each row whose screenshot request is `sent`, read the generator's thread. If that
request's run has finished, read the reply and relay it as Helper sessions says. This catches a
`t3_thread_wait` that timed out.

**The scheduled check.** While any row owes a report, keep one scheduled task bound to this
thread: `schedule_task` with the title `Liveness check: <name>`, `schedule: {type: "interval",
everyMs: 1200000}`, `bindToCurrentThread: true`, and the prompt "Coordinator liveness check:
read the ledger and run the liveness check. If no row owes a report, delete this scheduled
task." At 20 minutes, a dead thread goes unnoticed for at most 20 minutes, at a cost of three
coordinator turns an hour. Create it with the first dispatch, and keep its ID and the time of
the last check in the ledger header. After a compaction or restart, look in
`list_scheduled_tasks` for that exact title before creating one, and delete any duplicate.

A turn the scheduled check started that finds nothing to act on ends with no reply text, or at
most one line, and no next steps. When the last check ran less than 20 minutes ago, because the
wake queued behind another turn, do nothing.

## 7. Reports

A PR thread sends a status message when it opens the PR, before its report. Check the PR with
`gh pr view <url> --json state,isDraft,headRefName,baseRefName`. Record `headRefName`, the PR
URL, and the worktree path (`t3_thread_read` on the PR thread shows it) in the ledger. Mark the
row `pr-open`, and in this same turn link the PR to this thread with `link_pull_request` and
watch it (see Follow the PRs). Start whatever the PR unblocked.

A report message ends a PR thread's first run or a fix round. Its last line names the PR, its
head SHA, its branch, and its state, or says why it stopped. A report counts only if it came
after your last message to that thread, so an earlier round's report isn't taken for the new
one. Ignore a report for a row that no longer owes one. Clear the row's report owed.

- **PR open.** Mark the row `pr-open` and run the ready check.
- **Stopped without a PR.** No real defect, the scope grew, or verification failed. Mark it
  `asking` and bring the PR thread's reason to the user. Retry alone only after a transient
  failure, and only once.

**Cancelling.** When the user agrees to cancel a PR thread, stop it with `t3_thread_interrupt`
and `stop: true`, clear its report owed, mark the row `dropped`, and settle the thread. If it has
an open PR, ask whether to close it (Stopping and cleanup), and keep the row until they answer.

Tell the user each change in one line: the PR key, its new status, and what happens next. Put
what they need to do in the next steps (see Ending each reply).

## 8. Helper sessions

Work that needs one owner of a shared resource, such as a runner worktree with its own dev
servers, goes to a helper session: one per repo, titled `<Role>: <name>`. Today the only one is
the screenshot generator, `Screenshot generator: <name>`, which runs /wt:shots. PR threads never
contact a helper. You do it for them.

- **Find or start it.** Search with `t3_thread_search` for its title, skipping archived threads.
  With none, search once more, then start it with `t3_thread_launch`: that title, this project,
  no `workspaceStrategy`, and its first request as the message.
- **Send and wait.** Send a request with `t3_thread_send` and `mode: "queue"`. Wait for the
  reply with `t3_thread_wait` on the run the send returned. When the wait times out and returns
  `next`, follow it and end the turn. Read the reply with `t3_thread_read`.
- **Free its resources.** When no PR is waiting on a helper, ask it to free them. For the
  screenshot generator, that means stopping its dev servers; it starts them again on its next
  request. Note it in the ledger.
- **Keep the thread.** A helper's thread stays open until the user closes it or tells you to.

A PR thread whose PR touches rendered code writes its screenshot request to
`<container>/.coordinator/shots/<branch, with / as ->.md` and sends you a screenshots message
naming it. The request is check-only when nothing should look different. Send the file's
contents to the generator. Write the generator's reply next to the request, with `-reply`
before `.md`, then send the PR thread `Screenshots reply:` with that path. Do the same when the
reply is a question or a decline. The PR thread checks the reply against its diff and may send
a corrected request.

Never open screenshot images, the generator's PNGs or the PR's, since each one stays in context
and is sent again on every call until the next compaction. The reply file is text, and checking
it is the PR thread's job. When the user wants to see the screenshots, link the PR's
Screenshots table.

Each screenshot round ties up the runner and delays every other PR's requests, so keep to one
round per batch of changes. When the user sends feedback for a PR whose screenshot request is
open, fold it into that round:

- If you already sent the request, cancel it with `t3_queue` `action: "cancel"`, passing the
  generator's thread and the run the send returned. A cancel that fails means the capture has
  started. Let it finish, and ignore its reply.
- Send the PR thread `Feedback, no screenshot run:` followed by the feedback. The PR thread
  applies and checks it, pushes once, rewrites the request at the same path, and sends a new
  screenshots message. Send that request, and wait only on its run.

Feedback that arrives while a PR thread is still working waits in the ledger for its
screenshots message. While more feedback for a PR is clearly on the way, because the user says
more is coming or sends it piece by piece, mark its request `held` and don't reply yet. Add
it to "Waiting on the user", and say above the next steps that its screenshots wait until the
user says the feedback is all in. That message, or one that asks for the screenshots, ends the
hold.

## 9. Follow the PRs

Watch each open PR with `watch_pull_request`. T3 wakes this thread on checks, comments, and
conflicts. PR threads never watch. Never poll. The scheduled liveness check is the only
exception, since a crashed PR thread sends nothing and nothing else would wake you. On a wake:

- **A failing check the PR caused**, including a failed preview deployment: send a fix round. A
  failure the PR didn't cause (a flaky test, an outage) goes to the user with what you found.
- **A conflict with the base**: send a fix round, unless resolving it needs a branching decision
  from the "Ask first" list. Then ask.
- **A review comment from a person**: no action. That's between the user and the reviewer. If
  the user brings one here, treat it as a request.
- **A bot comment** (preview deployment status and links): ignore it.
- **Closed without merging**, on a wake or found by the turn-start refresh: mark the row
  `dropped`, unlink it with `unlink_pull_request`, settle its PR thread with
  `t3_thread_organize` `action: "settle"`, and tell the user. If another row is stacked
  on it or depends on it, ask the user what happens to those rows (Branching), and keep the
  dropped row in the ledger until they answer. Then move it to `archive.md`.
- **Watching stopped** after repeated comment-only wakes: call `watch_pull_request` again.

T3 doesn't wake you when a PR merges. When the refresh at the start of a turn finds one, mark
the row `merged`, call `unwatch_pull_request`, and unlink it with `unlink_pull_request` (or
`unlink_pull_requests` with states merged and closed), so this thread lists only open PRs.
Settle its PR thread with `t3_thread_organize` `action: "settle"`.
Retarget each PR stacked on it with `gh pr edit <n> -R <owner>/<repo> --base <branch>` onto
the branch it merged into, unless GitHub already did, and send a fix round if that leaves a
conflict.
Then start any approved PR that was waiting on it, clear it from the depends-on of the rows
that named it, and move its row to `archive.md`. Run `cd <main> && wt gc`, which removes every
merged worktree in the repo, and log what it removed in `decisions.md`. When it skips the PR's
worktree for uncommitted changes, tell the user in your next message to them. One it skips as
in use or active in the last hour needs no follow-up, since the next merge's run or the daily
run removes it.

**The ready check.** A PR stays a draft while its thread is building it, in a fix round, or
waiting on screenshots. Run this check after each of its thread's reports and on each wake for
it, since nothing wakes you once the last condition holds. When the thread's final report is in,
the screenshots pass, the description matches the head, the checks pass, and it has no
conflicts, run `gh pr ready <n> -R <owner>/<repo>`, mark the row `ready`, and add reviewing
and merging it to the user's next steps, in the recommended merge order (see Status and merge
order and Ending each reply). Above the list, say that you'll see a merge the next time
anything wakes you, or when they tell you. A clean check-only reply counts as passing
screenshots, with no table on the PR, and so does a normal request that ends with no rows once
its thread has resolved it. A PR that touches no rendered code has no screenshots to wait on. If
the repo runs no checks on drafts, mark it ready without them; a check that then fails sends a
fix round as usual. If the repo doesn't support drafts, skip the draft commands and keep the
rest.

**Fix rounds** go to the PR's own thread, which already knows the issue, the diff, and the review
findings, and works in the PR's worktree. Send with `t3_thread_send` and `mode: "queue"`, so a
running turn is never interrupted. The round ends with the thread's report message, like the
first run. Mark the row `fixing` and owing a report, start the scheduled check if none exists,
and if the PR was ready, run `gh pr ready <n> -R <owner>/<repo> --undo` in the same turn. While
a row owes a report, note new wakes for it in the ledger and look at them again after the
report. The message is self-contained:

```
Fix round <n> for <PR URL>.

<the failing check's name and the relevant log lines, or the conflicting files>

Fix only this, following the fix-round rules in /wt:pr's Coordinated runs. If it touches
rendered code, finish and check all your changes, then send one screenshots message for the
batch. Ask me before any branching decision or anything outside the PR's scope, and end with
your report message.
```

After two rounds on one PR, ask the user before a third. If the PR thread was archived or
deleted, start a new one with `t3_thread_launch` as Dispatch does, but with `workspaceStrategy:
{type: "existing_worktree", worktreePath: <the ledger's worktree path>}`. If the worktree is gone
too, recreate it first with `wt new <branch>` from `<main>`, which starts from the local
`wt/<branch>` or the pushed branch. Give the launch a new `clientRequestId`. The brief starts
with "Run the /wt:pr skill for one fix round only. Coordinated run for the <name> coordinator.",
then gives its key, this thread's ID, the container path, the PR base, and the fix-round
message. Record the new thread's ID and link in the row.

When only the description is stale and the PR thread is gone, edit it yourself: read the
current body with `gh pr view <n> -R <owner>/<repo> --json body -q .body`, change only the
affected bullets, keep the `### Screenshots` section and the `Closes`/`Refs` line as they are,
and write it back with `gh pr edit <n> -R <owner>/<repo> --body`.

## 10. Status and merge order

When the user asks for status, answer from the ledger and this turn's refresh as a table of
PR, link, status, and what each waits on, and offer `/pr-tracker` for a fuller page if it's
installed. Add merged and dropped PRs from `archive.md` only when the user asks about them.
End with the user's next steps (see Ending each reply).

The recommended merge order puts dependencies first, then whatever conflicts least. After
`git -C <main> fetch origin`, run `git -C <main> merge-tree --write-tree origin/<a>
origin/<b>` on each pair of open sibling branches. A non-zero exit means they conflict, so name
the files.

`wt gc` removes a merged PR's worktree once it's clean and nothing runs in it, and the plugin
runs it for every repo once a day. Dropped PRs keep their worktrees. Ask before `wt rm`,
batching them into one question. Find their paths by matching `git -C <main> worktree list`
against `archive.md` with `grep`, and after `wt rm`, append `removed <date>` to each row it
removed. Point the user at `/wt:clean` for worktrees either leaves.

## Stops

- `t3_thread_launch`, `gh`, or `git fetch` fails for a reason a retry won't fix. Report the actual
  output.
- A fix round finds the worktree on the wrong branch or with changes it didn't make. Stop that
  PR and ask. Don't clean it up.
- The ledger is missing or doesn't match the PRs on GitHub. First move any old Decisions
  section and merged or dropped rows out as The ledger describes. Then rebuild it, starting
  with its header, with open PRs only, from `gh pr list -R <owner>/<repo> --state open --author
  @me --limit 100 --json number,title,url,isDraft,headRefName,baseRefName` and the open PR
  threads, with draft PRs as `pr-open` and the rest as `ready`. Find the scheduled check in
  `list_scheduled_tasks` by its exact title, and delete any duplicate. Never rebuild
  `decisions.md`.
  Show the user what you rebuilt, and continue once they confirm.

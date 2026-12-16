# Liveness check, helper sessions, and fix rounds (`/wt:coordinate`)

## The liveness check

A crashed PR thread may send nothing, so at the start of every turn, read each PR thread that
owes you a report with `t3_thread_read` and `limit: 1`. Skip a row that is `asking` with a
question open to the user, has a screenshot request `held` or `sent`, or whose question,
need, or screenshots message arrived this turn. A `delegate_task` child that an older version started
may be listed under a retired coordinator thread. Check it by its thread ID like any other.

- Missing or archived, or the read errors: clear its report owed and mark the row `asking`.
  Offer the user a resend, or a replacement thread as Fix rounds describes when its PR is open.
- `pendingRequestCount` above 0: it used its user-question tool anyway. List its requests with
  `t3_pending_request` `list` and its thread ID, then `read` each. Answer them all in one
  `respond`, deciding each as Questions says. Key `answers` by each question's `id`, copied
  exactly as `read` returns it. The `id` is often the full question text, not its `header`, and
  a key that doesn't match reaches the thread as an empty answer. For a question the user still
  has to answer, say the answer will follow as a message, and ask it in a question thread.
  Then remind the thread to message you.
- `running`, `starting`, `queued`, or `preparing`: leave it.
- `idle` or `completed`: read its last few messages. If the last is a report, handle it under
  Reports. If it's a question, a need, or a screenshots message, handle it as Questions,
  `need-requests.md`, or Helper sessions says. If you already replied to its last need or
  question, or are still running the need's command, leave it. Otherwise send `Send your report.` and note it in the
  ledger. If it's still silent at the next check, clear its report owed, mark the row `asking`,
  and bring it to the user.
- `failed`, `interrupted`, or `cancelled` (a usage limit or a crash, for example): clear its
  report owed, mark the row `asking`, tell the user the status, and offer to resend. If the
  failure was a usage limit, log `event: "rate_limited"` to `wt metrics log pr_outcome`
  (best-effort) and suggest the highest-headroom alternate provider if resending. Resending is
  a spend decision.

Then read each question thread in Waiting on the user with `t3_thread_read` and `limit: 1`,
skipping an entry marked `asked here`:

- `pendingRequestCount` above 0, or `running`, `starting`, `queued`, `preparing`, or `waiting`:
  leave it. The user hasn't answered yet.
- `idle` or `completed`: read its last few messages. If they hold its answer, handle it as
  `question-threads.md` says. Otherwise relaunch it.
- Missing or archived, or `failed`, `interrupted`, or `cancelled`: relaunch it.

To relaunch, stop the old thread with `t3_thread_interrupt` (`stop: true`) if it still exists
and settle it. Route the new one with the `question` role in `model-routing.md`. If the old
thread's last message or error shows a usage limit, leave out the provider that failed. If no
provider is eligible, start none. Ask the question as plain text in your reply (never with your
user-question tool), mark the entry `asked here`, and list it in the next steps as "Answer P3's
question above". Otherwise start a new one with the same questions and the relaunch
`clientRequestId`, record its link, ID, provider, and model in Waiting on the user, mark the
entry `relaunched`, and log it in `decisions.md`. If a `relaunched` entry's thread fails too,
settle it, ask the question as plain text in your reply (never with your user-question tool),
mark the entry `asked here`, and list it in the next steps as "Answer P3's question above".

Then, for each row whose screenshot request is `sent`, read the generator's thread. If that
request's run has finished, read the reply and relay it as Helper sessions says. This catches a
`t3_thread_wait` that timed out.

Last, for each row that owes a report and has a PR open, run `wt track <headRefName>` as the
tracking fix in Reports says. A PR thread may have pushed without running it, or skipped it
after switching provider. Say nothing when it exits 0.

## The scheduled check

While any row owes a report or Waiting on the user has a question thread, keep one scheduled
task bound to this thread: `schedule_task` with the title `Liveness check: <name>`,
`schedule: {type: "interval", everyMs: 1200000}`, `bindToCurrentThread: true`, and the prompt
"Coordinator liveness check: read the ledger and run the liveness check. If no row owes a
report and no question thread is open, delete this scheduled task." At 20 minutes, a dead
thread goes unnoticed for at most 20 minutes, at a cost of three coordinator turns an hour.
Create it with the first dispatch or question thread, and keep its ID and the time of the last
check in the ledger header. After a compaction or restart, look in `list_scheduled_tasks` for
that exact title before creating one, and delete any duplicate.
Once no row owes a report and no question thread is open, or the user stops coordinating,
delete the task with `delete_scheduled_task` and remove its `Liveness check:` header line from the
ledger.

A turn the scheduled check started that finds nothing to act on ends with no reply text, or at
most one line, and no next steps. When the last check ran less than 20 minutes ago, because the
wake queued behind another turn, do nothing.

## Helper sessions

Work that needs one owner of a shared resource, such as a runner worktree with its own dev
servers, goes to a helper session: one per repo, titled `<Role>: <name>`. Today the only one is
the screenshot generator, `Screenshot generator: <name>`, which runs `/wt:shots`. PR threads
never contact a helper. You do it for them.

- **Find or start it.** Search with `t3_thread_search` for its title, skipping archived
  threads. With none, search once more, then start it with `t3_thread_launch`: that title, this
  project, no `workspaceStrategy`, its first request as the message, and `modelSelection` for
  the `shots` role from `<skill-dir>/../../references/model-routing.md` (where `<skill-dir>` is
  the `coordinate` skill directory): `hydrogen-l-tf` at `high` on `antigravityCli`, falling
  back to `claude-sonnet-5-5` at `high` when Claude weekly headroom is `>= 30%`. Carve-out: if
  `<container>/.wt-shots/runner/` does not exist yet (first-time runner setup), stay on a
  top-tier coding model by omitting `modelSelection` (or picking the highest-headroom top model
  when this coordinator's headroom is below 30%).
- **Send and wait.** Send a request with `t3_thread_send` and `mode: "queue"`. Wait for the
  reply with `t3_thread_wait` on the run the send returned. When the wait times out and returns
  `next`, follow it and end the turn. Read the reply with `t3_thread_read`.
- **Free its resources.** When no PR is waiting on a helper, ask it to free them. For the
  screenshot generator, that means stopping its dev servers; it starts them again on its next
  request. Note it in the ledger.
- **Keep the thread.** A helper's thread stays open until the user closes it or tells you to.

A PR thread whose PR touches rendered code writes its screenshot request to
`.shots-request/request.md` in its own worktree and sends you a screenshots message naming it.
A thread on an older version may name a file in `<container>/.coordinator/shots/` instead. The
request is check-only when nothing should look different. If the PR is not recorded in the
ledger yet, take its URL from the request and handle it as PR opened in Reports first. Send
the file's contents to the generator and mark the screenshot request `sent`, then run the ready
check and write the ledger before waiting on the generator so the PR can move to `ready` while
screenshots run. Write the generator's reply to
`<container>/.coordinator/shots/<branch>-reply.md` with each / in the branch as - (for
`wt/fix/i12-sidebar-counts`, `wt-fix-i12-sidebar-counts-reply.md`), never into the PR's
worktree, clear `sent` from the row, and send the PR thread `Screenshots reply:` with that
path. Do the same when the reply is a question or a decline. The PR thread checks the reply
against its diff and may send a corrected request.

When a row with an open `sent` screenshot request reaches `merged` or `dropped`, cancel the
queued generator run with `t3_queue` `action: "cancel"` (ignoring its reply if already
running), clear the request from the row, and ask the generator to free resources if no other
row is waiting on it.

Never open screenshot images, the generator's PNGs or the PR's, since each one stays in context
and is sent again on every call until the next compaction. The reply file is text, and checking
it is the PR thread's job. When the user wants to see the screenshots, link the PR's
Screenshots table.

Each screenshot round ties up the runner and delays every other PR's requests, so keep to one
round per batch of changes. When the user sends feedback for a PR whose screenshot request is
open, fold it into that round:

- If you already sent the request, cancel it with `t3_queue` `action: "cancel"`, passing the
  generator's thread and the run the send returned. A cancel that fails means the capture has
  started. Let it finish, and ignore its reply. Clear the old `sent` request from the row.
- Send the PR thread `Feedback, no screenshot run:` followed by the feedback. Mark the row
  `fixing` and owing a report, and if the PR was `ready`, run
  `gh pr ready <n> -R <owner>/<repo> --undo` in the same turn. The PR thread applies and checks
  the feedback, pushes once, rewrites the request at the same path, and sends a new screenshots
  message. Send that request, and wait only on its run.

Feedback that arrives while a PR thread is still working waits in the ledger for its
screenshots message. While more feedback for a PR is clearly on the way, because the user says
more is coming or sends it piece by piece, cancel any queued generator run (ignoring its reply
if already running), mark its request `held`, and don't reply yet. If the PR was `ready`, run
`gh pr ready <n> -R <owner>/<repo> --undo` and mark it `pr-open` until the feedback settles.
The row's `held` request records the hold, so it gets no question thread. Say above the next
steps that its screenshots wait until the user says the feedback is all in. That message, or
one that asks for the screenshots, ends the hold.

## Fix rounds and thread recovery

Fix rounds go to the PR's own thread, which already knows the issue, the diff, and the review
findings, and works in the PR's worktree. Keep fix rounds on that same thread and provider to
preserve in-thread prompt caching. Send with `t3_thread_send` and `mode: "queue"`, so a running
turn is never interrupted. The round ends with the thread's report message, like the first run.
Cancel any queued `sent` screenshot request with `t3_queue` `action: "cancel"` (ignoring its
reply if already running) and clear `sent` from the row. Mark the row `fixing` and owing a
report, and start the scheduled check if none exists. If the PR was `ready`, including when
screenshots come back with a failing row that needs a fix round, run
`gh pr ready <n> -R <owner>/<repo> --undo` in the same turn. When a failing check or
non-branching conflict wake arrives on a `ready` row whose screenshot request is `sent` (so
the PR thread is idle waiting on screenshots), start the fix round right away using these
steps. While the PR thread is actively working (initial implementation, a fix round, or
mid-turn after `Screenshots reply:`), note new wakes in the ledger and look at them again
after the report; if a `ready` PR gets a failing check or conflict while mid-turn, run
`gh pr ready <n> -R <owner>/<repo> --undo` and mark `pr-open` right away so it does not stay
listed as `ready`. The message is self-contained:

```
Fix round <n> for <PR URL>.

<the failing check's name and the relevant log lines, the failing screenshot row, or the conflicting files>

Fix only this, following the fix-round rules in /wt:pr's Coordinated runs. If it touches
rendered code, finish and check all your changes, then send one screenshots message for the
batch. Ask me before any branching decision or anything outside the PR's scope, and end with
your report message.
```

After two rounds on one PR, ask the user before a third. If the PR thread was archived or
deleted, start a new one with `t3_thread_launch` as Dispatch does, but with `workspaceStrategy:
{type: "existing_worktree", worktreePath: <the ledger's worktree path>}`. If the worktree is
gone too, recreate it first with `wt new <branch>` from `<main>`, which starts from the local
`wt/<branch>` or the pushed branch. Give the launch a new `clientRequestId`. The brief starts
with "Run the /wt:pr skill for one fix round only. Coordinated run for the <name> coordinator.",
then gives its key, this thread's ID, the container path, the PR base, and the fix-round
message. Record the new thread's ID and link in the row.

When only the description is stale and the PR thread is gone, edit it yourself: read the
current body with `gh pr view <n> -R <owner>/<repo> --json body -q .body`, change only the
affected bullets, keep the `### Screenshots` section and the `Closes`/`Refs` line as they are,
and write it back with `gh pr edit <n> -R <owner>/<repo> --body`.

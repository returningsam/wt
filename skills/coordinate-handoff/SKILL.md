---
name: coordinate-handoff
description: >
  Hand the repo's coordinator role from this thread to a fresh coordinator thread: bring the
  ledger current, write a handoff note, release this thread's PRs and scheduled check, retire
  this thread, and start the new coordinator on the installed /wt:coordinate. Use when the user
  invokes /wt:coordinate-handoff, or asks to move the coordinator to a new session or onto an
  updated wt plugin.
argument-hint: "[reason]"
---

Run this in the repo's coordinator thread, titled `Coordinator: <name>`. It hands the role to a
new coordinator thread, for one of two reasons: this thread's context is long or stale, or the
wt plugin was updated and the coordinator should run the new /wt:coordinate. This thread may
hold an older /wt:coordinate in its context, so read the installed one where this skill says
to. It is `<base>/../coordinate/SKILL.md`, where `<base>` is this skill's base directory.

**Authorization:** invoking this skill authorizes writing the ledger and
`<container>/.coordinator/handoff.md`, unwatching and unlinking this thread's PRs, deleting its
scheduled liveness check, renaming this thread, one `t3_thread_launch` for the new coordinator,
settling this thread, and forwarding later messages to the new coordinator. Invoking it is the
user asking for that thread, so start it with `t3_thread_launch` even though T3 keeps that tool
for threads the user asks for. Nothing else: no messages to PR threads or helper sessions, no
answers to their pending requests, and nothing on GitHub beyond the unwatch and unlink. The new
coordinator does the rest.

## 1. Check the role

Stop with the reason if either check fails:

- `t3_thread_list` gives this thread's ID as `currentThreadId`, and its row's title is
  `Coordinator: <name>`. A title that starts with `Coordinator (retired)` means this thread
  already handed off, so go to Forward.
- Find `<container>` as /wt:coordinate's Take the role does, and check that
  `<container>/.coordinator/ledger.md` exists. Take `<owner>/<repo>` from its header.

## 2. Bring the ledger current

Read the installed /wt:coordinate's The ledger and PR threads' messages sections. Run the
turn-start routine they describe, the PR refresh and the liveness check, but only to update the
ledger. Anything it would send a PR thread, answer, or ask the user goes in the handoff note
instead. Leave the row of a PR that merged or closed in place, since the new coordinator
finishes it as Follow the PRs says.

Then write the ledger in the format The ledger gives, rewriting rows an older version wrote:
each PR thread needs its thread ID and link, not a task ID, and whether it owes a report.

## 3. Write the handoff note

Write `<container>/.coordinator/handoff.md`. The ledger stays the source of truth, so keep the
note short and put in it only what the ledger doesn't hold:

- the date, this thread's ID and link (its `t3_thread_list` row), the reason (the argument, or
  what the user said), and the installed wt version, from `version` in
  `<base>/../../.claude-plugin/plugin.json` or from `claude plugin list`;
- questions open to the user, verbatim, with their options;
- feedback held for a PR;
- screenshot requests in flight, with the generator's run IDs;
- PR threads an older version started with `delegate_task`, with their thread IDs, since their
  questions and finish notices come to this thread;
- what the refresh and the liveness check found that still needs acting on;
- promises made to the user, and anything else that lives only in this thread's context.

## 4. Release this thread

1. Call `unwatch_pull_request` for each PR in the ledger, then `unlink_pull_requests` with
   states open, closed, and merged.
2. Delete the scheduled liveness check with `delete_scheduled_task`. Take its ID from the
   ledger header, or find it in `list_scheduled_tasks` by the exact title `Liveness check:
   <name>`. Remove the header line.

## 5. Start the new coordinator

Rename this thread `Coordinator (retired): <name>` with `t3_thread_update` and `action:
"rename"`. The rename comes before the launch so the new coordinator's one-coordinator check
passes. Then start it with `t3_thread_launch`, the title `Coordinator: <name>`, the
`clientRequestId` `<name>-coordinator-handoff-<date>`, and this message:

```
/wt:coordinate Take over from <this thread's link>. Read <container>/.coordinator/handoff.md first.
```

Leave out `projectId`, `workspaceStrategy`, `modelSelection`, and the modes, so the new thread
starts in this project's root with this thread's model and modes. When the call errors or its
reply is lost, call again with the same `clientRequestId`.

If it still fails, undo the handoff: rename this thread back to `Coordinator: <name>`, link
and watch each open PR again, recreate the scheduled check as /wt:coordinate's The scheduled
check says if any row owes a report, delete `handoff.md`, and report the error.

Tell the user the new thread's link in one or two lines. Then settle this thread with
`t3_thread_organize` and `action: "settle"`, which applies at turn end.

## 6. Forward

From here on, this thread only forwards, including after a compaction or restart. Its title,
starting with `Coordinator (retired)`, marks it. Send every message that arrives, whether from
a PR thread, the screenshot generator, a delegated task's finish notice, or a child's pending
question, to the new coordinator with `t3_thread_send` and `mode: "queue"`. Start it with
`Forwarded from <this thread's link>:`, then the message as it arrived. Find the new
coordinator with `t3_thread_search` for `Coordinator: <name>`. Do nothing else with it.

When the user writes here, reply with one line that links the new coordinator thread.

## Stops

- This thread doesn't hold the role, or the ledger is missing (see Check the role).
- The refresh's `gh` call fails for a reason a retry won't fix. Stop before releasing anything,
  and report the actual output.
- `t3_thread_launch` fails after the retry. Undo as Start the new coordinator says, and report
  the actual output.

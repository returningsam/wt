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
to. The installed one is `<skill-dir>/../coordinate/SKILL.md`, where `<skill-dir>` is this skill's
directory.

**Authorization:** invoking this skill authorizes writing the ledger and
`<container>/.coordinator/handoff.md`, unwatching and unlinking this thread's PRs, deleting its
scheduled liveness check, renaming this thread, one `t3_thread_launch` for the new coordinator,
settling this thread, and forwarding later messages to the new coordinator. If the launch
fails, it also authorizes the undo: renaming this thread back, linking and watching its open PRs
again, recreating the scheduled check, and deleting `handoff.md`. Invoking it is the user asking
for the new thread, so start it with `t3_thread_launch` even though T3 keeps that tool for
threads the user asks for. Nothing else: no messages to PR threads, question threads, or helper
sessions, no answers to their pending requests, and nothing on GitHub beyond the unwatch and
unlink. The new coordinator does the rest.

## 1. Check the role

Find `<container>` as /wt:coordinate's Take the role does. `t3_thread_list` gives this thread's
ID as `currentThreadId`, and its row gives the title. If the title starts with `Coordinator
(retired)`, go to Forward. Otherwise stop with the reason at the first of these that fails:

- The title is `Coordinator: <name>`.
- `<container>/.coordinator/ledger.md` exists. Take `<owner>/<repo>` from its header.
- Record the installed wt version from `<skill-dir>/../../.claude-plugin/plugin.json` (or
  `<skill-dir>/../../plugin.json` when present). On Claude Code, verify that `version` matches wt's
  version in `claude plugin list`; if they differ, this session loaded an older plugin, so tell
  the user to restart this thread and run `/wt:coordinate-handoff` again.

## 2. Bring the ledger current

Read the installed `/wt:coordinate`'s `The ledger` section (`<skill-dir>/../coordinate/SKILL.md`)
and `The liveness check` section (`<skill-dir>/../coordinate/references/helpers-and-liveness.md`).
Run the turn-start routine they describe, the PR refresh and the liveness check, but only to
update the ledger. Anything it would send a PR thread, answer, relaunch, or ask the user goes in
the handoff note instead. Don't act on a merge or close the refresh finds, and leave that row's
status as it was, so the new coordinator's own refresh handles it under Follow the PRs.

Then write the ledger in the format The ledger gives, rewriting what an older version wrote:
the header's `Coordinator thread:` line names this thread, and each row has its PR thread's ID
and link, not a task ID, and whether it owes a report.

## 3. Write the handoff note

Write `<container>/.coordinator/handoff.md`. The ledger stays the source of truth, so keep the
note short and put in it only what the ledger doesn't hold:

- the date, this thread's ID and link (its `t3_thread_list` row), the reason (the argument, or
  what the user said), and the installed wt version;
- for each question in the ledger's Waiting on the user, the detail the ledger lacks, such as
  its exact wording and options;
- feedback held for a PR;
- screenshot requests in flight, with the generator's run IDs;
- `P3 need:` commands not yet answered, and any still running, with the command and directory;
- PR threads an older version started with `delegate_task`, with their thread IDs, since their
  questions and finish notices come to this thread;
- what the refresh and the liveness check found that still needs acting on;
- promises made to the user, and anything else that lives only in this thread's context.

## 4. Release this thread

1. Call `unwatch_pull_request` for each PR in the ledger, then `unlink_pull_requests` with
   states open, closed, and merged.
2. Delete the scheduled liveness check with `delete_scheduled_task`. Take its ID from the
   ledger header, or find it in `list_scheduled_tasks` by the exact title
   `Liveness check: <name>`. Remove the `Liveness check:` line of the ledger header.

## 5. Start the new coordinator

Rename this thread `Coordinator (retired): <name>` with `t3_thread_update` and `action:
"rename"`. The rename comes before the launch so the new coordinator's one-coordinator check
passes. Then start it with `t3_thread_launch`, the title `Coordinator: <name>`, the
`clientRequestId` `<name>-handoff-<this thread's ID>-<HHMM>`, and this message:

```
Run the /wt:coordinate skill with this whole task as its argument.
Take over from <this thread's link>. Read <container>/.coordinator/handoff.md first.
```

Leave out `projectId`, `workspaceStrategy`, `modelSelection`, and the modes, so the new thread
starts in this project's root with this thread's model and modes. When the call errors or its
reply is lost, call again with the same `clientRequestId`.

If it still fails, search with `t3_thread_search` for a thread titled `Coordinator: <name>`
other than this one, skipping archived threads. If one exists, the launch worked, so carry on
with it. Otherwise undo the handoff, which resumes this thread's role: rename it back to
`Coordinator: <name>`, link and watch each open PR again, recreate the scheduled check as
`<skill-dir>/../coordinate/references/helpers-and-liveness.md`'s `The scheduled check` says,
delete `handoff.md`, and report the error. A later attempt gets a new
`clientRequestId`.

Once the new thread exists, set the ledger header's `Coordinator thread:` line to its ID with
`sed -i ''` on that one line, since the new coordinator may already be writing the ledger. Tell
the user the new thread's link in one or two lines. Then settle this thread with
`t3_thread_organize` and `action: "settle"`, which applies at turn end.

## 6. Forward

A thread whose title starts with `Coordinator (retired)` and whose ID isn't the ledger header's
`Coordinator thread:` only forwards, including after a compaction or restart. If that line is
missing or names this thread, tell the user once and do nothing.

- A message from a PR thread, a question thread, the screenshot generator, a delegated task's
  finish notice, or a child's pending question: send it to the `Coordinator thread:` with
  `t3_thread_send` and `mode: "queue"`, starting with `Forwarded from <this thread's link>:` and
  then the message as it arrived.
- A message from the user: forward it the same way, verbatim, starting with
  `Forwarded from <this thread's link> (the user):`, and reply with one line that links the new
  coordinator thread.
- A wake from the scheduled liveness check: drop it.

After each forwarding turn, settle this thread again with `t3_thread_organize`. Do nothing else
here.

## Stops

- The title isn't `Coordinator: <name>`, the ledger is missing, or (on Claude Code) the plugin
  versions differ (see Check the role).
- The refresh's `gh` call fails for a reason a retry won't fix. Stop before releasing anything,
  and report the actual output.
- `t3_thread_launch` fails after the retry and no new coordinator thread exists. Undo as Start
  the new coordinator says, and report the actual output.

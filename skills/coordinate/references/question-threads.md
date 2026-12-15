# Question threads (`/wt:coordinate`)

Your own user-question tool holds your turn open until the user answers. Every PR thread
report, screenshot reply, PR wake, and liveness check queues behind it. So you ask through a
question thread: a short-lived thread that asks the user with its own user-question tool, so T3
still shows a request for input, and sends you the answer. You end your turn and stay free.

Ask with your own user-question tool (`AskUserQuestion` / `ask_question`) only when nothing else
can arrive: no row is `running`, `fixing`, `pr-open`, or `ready`, and no helper request is
`sent`. The first plan approval in an idle repo is one such case.

## Starting one

Invoking `/wt:coordinate` is the user asking for question threads, as for PR threads, so start
each with `t3_thread_launch`. Batch one PR's open decisions (or the plan's) into one question
thread, up to four questions. A new question for a PR whose question thread is still open gets
its own question thread.

```
t3_thread_launch(title: "Question: <name> P3 <short topic>", message: <brief>,
                 modelSelection: <the question role from model-routing.md>,
                 delegatedFrom: {environmentId: <environment ID>, threadId: <this thread's ID>,
                                 title: <this thread's title>},
                 clientRequestId: "<repo>-Q-P3-<date>-<HHMM>")
```

- Title a plan approval `Question: <name> plan`, and use `Q-plan` in its `clientRequestId`.
- Omit `workspaceStrategy`, so it starts in the project root, and omit `projectId` and modes.
- Reuse the `clientRequestId` on retry.

Mark the row `asking`, add each question to Waiting on the user with the PR it blocks (or the
plan) and the thread's link and ID, and end the turn.

Brief template (the question thread runs no skill, so the brief holds everything):

```
Ask the user these questions for the <name> coordinator. Coordinator thread: <this thread's
ID>. Key: P3.

Context: <PR title and URL, issue URLs, what the answer unblocks>.

1. <question> Options: <A>, <B>. The coordinator recommends <A>, because <reason>.
2. ...

Ask them all in one call to your user-question tool. Answer the user's follow-ups in this
thread. Stay read-only. You may read files and run `gh issue view` and `gh pr view`, but never
edit, commit, push, or write to GitHub, and never message any thread but the coordinator.

Once every question has an answer, send the coordinator one message with `t3_thread_send` and
`mode: "queue"`. Start it with `Q-P3 answer:`, then give each question and the user's answer,
including any conditions the user added in follow-ups. If the user says to drop or defer a
question, send that as its answer. Then end your turn. If the send fails, put the message in
your final message instead.
```

For the plan, the key is `plan` and the message starts with `Q-plan answer:`.

## Handling the answer

When a `Q-P3 answer:` arrives, pass the answer on to the PR thread via `Answer:` (or go on with
the plan for `Q-plan answer:`). Log it in `decisions.md` with the actor "user (via question
thread)", remove it from Waiting on the user, and settle the question thread with
`t3_thread_organize` (`action: "settle"`).

If the user answers in the coordinator thread instead, or the question goes moot (its PR merged
or was dropped, or a later answer superseded it), stop the question thread with
`t3_thread_interrupt` (`stop: true`), settle it, and update the ledger.

The liveness check in `helpers-and-liveness.md` covers question threads that stop before
sending their answer.

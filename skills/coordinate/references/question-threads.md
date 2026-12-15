# Question threads (`/wt:coordinate`)

Your own user-question tool holds your turn open until the user answers. Every PR thread
report, screenshot reply, PR wake, and liveness check queues behind it. So you ask through a
question thread: a short-lived thread that asks the user with its own user-question tool, so T3
still shows a request for input, and sends you the answer. You end your turn and stay free.

Ask with your own user-question tool (`AskUserQuestion` / `ask_question`) only when nothing else
can arrive: every row is `planned`, `approved`, `merged`, or `dropped` with no open PR, no helper
request is `sent`, and Waiting on the user has no question thread. The first plan approval in an
idle repo is one such case. Confirming a rebuilt ledger is the other, even with work running,
since queued messages should wait until the ledger is right.

## Starting one

Invoking `/wt:coordinate` is the user asking for question threads, as for PR threads, so start
each with `t3_thread_launch`. Batch one PR's open decisions (or the plan's) into one question
thread, up to four questions. A new question for a PR whose question thread is still open gets
its own question thread.

Read `orchestrator_capabilities` before launching, and pick the provider and model with the
`question` role in `model-routing.md`. That routing keeps your own provider unless another has
much more headroom. If every eligible pool is at or below the 15% floor, launch no thread. Ask
the questions as plain text in your reply (never with your user-question tool), add each to
Waiting on the user marked `asked here`, and list it in the next steps as "Answer P3's question
above".

Each question thread has a key: the PR's key (or `plan`) and a short slug of its topic, such as
`P3-base-branch` or `plan-v1`.

```
t3_thread_launch(title: "Question: <name> P3 <short topic>", message: <brief>,
                 modelSelection: {model: <chosen model>, instanceId: <chosen provider
                                  instance ID>, options: <only if the model has effort>},
                 delegatedFrom: {environmentId: <environment ID>, threadId: <this thread's ID>,
                                 title: <this thread's title>},
                 clientRequestId: "<repo>-Q-<key>-<date>")
```

- Title a plan approval `Question: <name> plan`.
- Omit `workspaceStrategy`, so it starts in the project root, and omit `projectId` and modes.
- Reuse the `clientRequestId` on retry. A relaunch adds `-2`.

Add each question to Waiting on the user with its key, the PR it blocks (or the plan), the
thread's link and ID, and the thread's provider and model. If a PR thread sent the question,
mark its row `asking`. Leave other rows' status as it is. Start the scheduled check if none
exists (see `helpers-and-liveness.md`), then end the turn.

Brief template (the question thread runs no skill, so the brief holds everything):

```
Ask the user these questions for the <name> coordinator. Coordinator thread: <this thread's
ID>. Key: <key>.

Context: <PR title and URL, issue URLs, what the answer unblocks. For the plan, the plan table
and concurrency.>

1. <question> Options: <A>, <B>. The coordinator recommends <A>, because <reason>.
2. ...

Ask them all in one call to your user-question tool. Stay read-only. You may read files and run
`gh issue view` and `gh pr view`, but never edit, commit, push, or write to GitHub, and never
message any thread but the coordinator.

If the user replies with a follow-up instead of an answer, answer it, then ask every question
still open again with your user-question tool. Never end a turn with a question open and no
user-question request for it.

Once every question has an answer, send the coordinator one message with `t3_thread_send` and
`mode: "queue"`. Start it with `Q-<key> answer:`, then give each question and the user's answer,
including any conditions the user added in follow-ups. If the user says to drop or defer a
question, send that as its answer. End your turn with the same message as your final message.
```

## Handling the answer

Ignore a `Q-<key> answer:` whose key is no longer in Waiting on the user, since the liveness
check may have found the answer first. Otherwise act on it:

- A PR thread's question: once every question that thread sent has an answer, pass them on via
  `Answer:` and mark the row `fixing` if it was in a fix round, else `running`.
- The plan: an approval marks the rows `approved` and goes on to Dispatch. A revision updates
  the planned rows and starts a new plan question thread.
- Anything else, such as a resend, a third fix round, closing a PR, or `wt rm`: do what the
  answer decides, and set the row's status to match.

Log it in `decisions.md` with the actor "user (via question thread)", remove it from Waiting on
the user, and settle the question thread with `t3_thread_organize` (`action: "settle"`).

If the user answers in the coordinator thread instead, act on it the same way with the actor
"user", and stop the question thread with `t3_thread_interrupt` (`stop: true`) before settling
it.

A question goes moot when a later answer supersedes it, or when it blocks a PR thread whose row
reaches `merged` or `dropped`. Stop and settle its question thread, and remove it from Waiting
on the user. A question about the merged or dropped row itself, such as whether to close its PR,
stays open.

The liveness check in `helpers-and-liveness.md` covers question threads that stop before
sending their answer.

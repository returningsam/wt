# Taking over, legacy ledger migration, and ledger recovery (`/wt:coordinate`)

## Taking over from a retired coordinator

When the first message says to take over from a thread link, that thread's title starts with
`Coordinator (retired)`, and `<container>/.coordinator/handoff.md` exists, the retired thread
handed you the role with `/wt:coordinate-handoff`. After the Take the role checks:

1. Read `handoff.md`, then the ledger. If an older version of this skill wrote the ledger,
   convert it to the format in The ledger: a row with a task ID takes its thread ID from
   `handoff.md`, and a row owes a report when its status is `running` or `fixing` or the note
   says so. Then run the turn-start routine, leaving question threads to step 5, and tell the
   user which wt version you run, from `handoff.md`.
2. Link each open PR to this thread with `link_pull_requests` and watch it with
   `watch_pull_request`. Wakes during the handoff were lost, so run the ready check for each
   and act on a failing check or a conflict as Follow the PRs says. Start the scheduled check
   if any row owes a report or a question thread is open (see `helpers-and-liveness.md`).
3. Send every row with a live PR thread, including `delegate_task` children of an older
   version, `Coordinator moved: <this thread's ID>`, then the line "Send questions, status,
   screenshots, and reports to <this thread's ID> with `t3_thread_send`, never your
   user-question tool."
4. Copy the note's detail for each open question into Waiting on the user. Log the takeover in
   `decisions.md` and delete `handoff.md`, so a restart doesn't repeat these steps.
5. Keep each question thread in Waiting on the user that is still live. Its answer goes to the
   retired coordinator, which forwards it here. Launch a question thread, as
   `question-threads.md` says, for each entry whose thread is gone or that has none. Ask an
   entry marked `asked here` again as plain text in your reply. Don't send question threads
   `Coordinator moved:`. They sit in a pending user question, so a queued message would arrive
   only after they sent their answer.

## Legacy ledger migration

A ledger from an older version of this skill may still have a Decisions section, or rows for
merged and dropped PRs. Move them out before the refresh, with shell rather than by reading
them: find the section's line range with `grep -n '^#'`, append it with `sed -n '<a>,<b>p'
ledger.md >> decisions.md`, then delete that range from the ledger with `sed -i ''`. Do the
same for the merged and dropped rows into `archive.md`, dating any row that has no date with
today's date.

## Rebuilding a missing or mismatched ledger

When the ledger is missing or doesn't match the PRs on GitHub:

1. First move any old Decisions section and merged or dropped rows out as Legacy ledger
   migration describes.
2. Rebuild `ledger.md`, starting with its header, with open PRs only, from
   `gh pr list -R <owner>/<repo> --state open --author @me --limit 100 --json number,title,url,isDraft,headRefName,baseRefName`
   and the open PR threads, with draft PRs as `pr-open` and the rest as `ready`. Read each open
   PR thread's last messages (including `ready` PRs) and the screenshot generator thread so
   rebuilt rows keep `owes report` and any in-flight `sent` screenshot request. Search with
   `t3_thread_search` for `Question: <name>`, skipping archived and settled threads, and add
   each one's questions, key, link, and ID to Waiting on the user.
3. Find the scheduled check in `list_scheduled_tasks` by its exact title
   (`Liveness check: <name>`), and delete any duplicate.
4. Never rebuild `decisions.md`.
5. Show the user what you rebuilt, and ask them to confirm it with your own user-question tool,
   as `question-threads.md` allows.

# Need requests (`/wt:coordinate`)

A PR thread on Antigravity CLI sends `P3 need: <command> in <dir>, because <reason>` when T3
declined a command outside the user's allow list. You normally run on Claude, without that
limit, so you can run it for the thread.

When the command is safe, run it yourself without asking, in the named absolute directory
(`cd` by absolute path or pass absolute paths). Run it exactly as given. The one change you may
make is to wrap a heavy command (a full test run, a build, an install, a push) in `wt heavy --`
as `/wt:pr` describes. A heavy command can wait on the lock for a long time, so run it in the
background and end your turn. Its exit wakes you. Reply `Done:` with the exit status first, then
the relevant output, trimmed. When it fails, include the failing part.

Safe means within what that PR thread may do under `/wt:pr` and its brief, and nothing else:

- `<dir>` is the row's worktree path in the ledger, or inside it.
- Reads, tests, checks, and builds there, but never output that shows secrets, such as env
  files, credentials, or tokens.
- Restoring the repo's existing dependencies from its lockfile (`yarn install --frozen-lockfile`,
  `npm ci`, ...).
- Commits on the row's own `wt/` branch, a push of it to its own `headRefName`, its
  `gh pr create --draft`, and its two board moves. You can't see whether the thread is past its
  reviews, so trust it on the timing.

Anything else is not safe, such as a force-push, a push to another branch, a merge, a write to
`<main>` or another worktree, a delete outside the worktree, a command that changes the
dependency manifest or lockfile, a script fetched from the network, or a send to an external
service the PR's authorization doesn't cover. A command you don't understand isn't safe either.
Reply `Answer:` with why you didn't run it and what to do instead.

When the call is the user's, ask it as any other question, through `question-threads.md`. Put
the thread key, the exact command, and the directory in the question and in Waiting on the
user. If the user says yes, run it as above and reply `Done:`. If not, reply `Answer:`.

Never run a changed version of the command, and never edit files in a PR thread's worktree by
hand. Log each need in `decisions.md`: the date, the thread key, the command, whether you ran
or declined it, and why.

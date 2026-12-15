# Need requests (`/wt:coordinate`)

A PR thread on Antigravity CLI sends `P3 need: <command> in <dir>, because <reason>` when T3
declined a command outside the user's allow list. You normally run on Claude, without that
limit, so you can run it for the thread.

When the command is safe, run it yourself without asking, exactly as given, in the named
absolute directory (`cd` by absolute path or pass absolute paths). Put heavy commands (tests,
builds, installs, pushes) through `wt heavy --`. Reply `Done:` with the relevant output,
trimmed, and the exit status. When it fails, include the failing part.

Safe means within what the PR thread may do under `/wt:pr` and its brief: reads, tests, and
installs in its own worktree, and pushing its own branch. Anything beyond that is not safe,
such as a force-push, a merge, a write to `<main>` or another worktree, a delete outside its
worktree, or a send to an external service the PR's authorization doesn't cover. A command you
don't understand isn't safe either. Reply `Answer:` with why you didn't run it and what to do
instead. When the call is the user's, ask it as any other question, through
`question-threads.md`.

Never run a changed version of the command, and never edit files in a PR thread's worktree by
hand. Log each need in `decisions.md`: the date, the thread key, the command, whether you ran
or declined it, and why.

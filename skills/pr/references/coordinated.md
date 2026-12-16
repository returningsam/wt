# Coordinated runs (`/wt:pr`)

A task that says "Coordinated run for the <name> coordinator" comes from a `/wt:coordinate`
session. The coordinator speaks for the user: where `/wt:pr` says to ask or tell the user, that
means the coordinator. Talk only to the coordinator, never to another session. The brief
settles the restatement, scope, starting point, PR base, and the repo's container folder, so
don't ask about those again. Wherever `/wt:pr` says base, including the implementer brief and
the review's diff command, use the brief's PR base.

**Messages.** Never use your interactive user-question tool (`AskUserQuestion` / `ask_question`)
in a coordinated run. Send everything to the coordinator thread the brief names, with
`t3_thread_send` and `mode: "queue"`. Start each message with your key from the brief (P3 here)
and its kind, then the content:

- `P3 question:` for anything you need decided. End your turn after it.
- `P3 screenshots: <request path>` to have the coordinator run a screenshot request. End your
  turn after it.
- `P3 need: <exact command> in <absolute dir>, because <reason>` for a command T3 declined, as
  Declined actions below says. Keep working on what doesn't depend on it.
- `P3 report:` with the report, at the end of the first run and of each fix round, or when the
  coordinator sends `Send your report.` Make it your final message of the turn too.

Send nothing else. Each message wakes the coordinator for a full turn, so don't announce that
the PR opened, a push landed, or a step finished. The coordinator finds your PR and its head on
GitHub, and reads this thread when it needs more. Put that progress in your report instead.

The coordinator's reply arrives as a new message in this thread, starting with `Answer:`,
`Done:`, `Screenshots reply:`, `Feedback, no screenshot run:`, or `Fix round <n>`. A message that
starts with `Coordinator moved: <thread ID>` means a new coordinator took over. Send every later
message to that thread ID, and carry on with what you were doing. If you were waiting for an
`Answer:` or `Done:` reply, keep waiting, and resend nothing you already sent. If a send fails, put the message in
your final message of the turn instead, where the coordinator's liveness check reads it. If an
answer to a user-question tool says the real answer will follow as a message, end your turn and
wait for it.

A brief that says "for one fix round only" skips sections 1 to 8 of `/wt:pr`. Confirm the
branch with `git status -sb`, run the Fix rounds steps below on the fix-round message in the
brief, and end with a report message.

**Declined actions.** This applies when the thread runs on Antigravity CLI, where T3 can
decline a command outside the user's allow list and tell you to continue without it. Early on,
read `permissions.allow` in `~/.gemini/antigravity-cli/settings.json` and prefer commands it
allows. If the file is missing or the read is declined, go on without it. When T3 declines an
action, don't retry it or work around it: no rephrased command, wrapper script, or other tool
that does the same thing. Send a need message with the exact command, the absolute directory to
run it in, and why you need it, then keep working on whatever doesn't depend on it. When
nothing else can move, end your turn. The reply arrives as a new message that starts with
`Done:` and the command's exit status and output, or `Answer:` and why the coordinator didn't
run it or what to do instead. Don't send your report while a need is unanswered. When your
implementer or a reviewer reports a declined command, send the need for it the same way.

**Ask instead of deciding.** Unless the brief settles it, send a question and wait for the
answer before:

- growing or narrowing the scope, including fixes you notice on the way;
- taking an approach other than the brief's, or a second reading of the issue;
- using another branch or base, stacking, or reusing a branch;
- resolving a conflict by choosing one side's behavior over the other's, or with code outside
  the PR's scope;
- deciding user-visible behavior, copy, or design the issue doesn't specify;
- touching schemas, contracts, migrations, persistence formats, auth, public APIs,
  dependencies, CI, build or release config, or telemetry;
- any GitHub action beyond this skill's authorization.

Ask even when the change looks small. Apply confirmed review findings as Review says, except
one that falls under this list: ask about that one instead.

**Changes to cutting the worktree.** T3 already made your worktree from the brief's starting
point and named its branch. Don't run `wt new`. If HEAD isn't at the starting point, move it
there once, before your first commit, and only while the tree is clean and this worktree has no
commits of its own (`git reflog show --format=%gs HEAD | grep -q '^commit'` finds none):

```bash
git fetch origin
git reset --hard <start-from>
```

If git reports a locked ref, T3 is still renaming the branch, so run it again. Install
dependencies if they're missing or the lockfile differs from what T3 installed.

**Changes to screenshots.** The coordinator runs the screenshot generator for you. Don't send
the request to the generator, and skip the generator's link in the report and the wait in the
screenshot follow-up. Instead, once the PR is open, write the request to
`.shots-request/request.md` in this worktree, with a `.shots-request/.gitignore` that holds
`*` so git never sees the folder, and send a screenshots message naming the request's absolute
path. Keep it in this worktree: a write outside it stops the thread for the user's approval in
some providers. The `Screenshots reply:` message gives the path of the generator's reply, or
says why there is none. Check the reply as the screenshot follow-up describes. If the reply is
a question from the generator, or the request was wrong, write a corrected request and send it
again. If the code is wrong, say so in your report. A `Feedback, no screenshot run:` message carries the user's
feedback instead, and authorizes its own commits, one push, and one description edit, as a fix
round does. Apply all of it, run verification through `wt heavy`, publish and update the
description the way fix rounds do, then rewrite the request at the same path and send it again.

**Changes to opening the PR.** Before pushing, check `git branch --show-current`. If it's still
T3's temporary `wt/<8 hex>` name, or doesn't start with `wt/`, rename it to
`wt/<type>/i<issue>-<slug>` (`wt/<type>/<slug>` with no issue), adding `-2` if that name is
taken, with `git branch -m wt/<branch>`.

Then run this before you open the PR, and again after every later push, including fix rounds:

```bash
wt track <branch>
```

This step is required. T3 makes the worktree without `wt new`, so `<branch>` in `main/` is
missing, has no upstream, or sits on the old starting commit, and the user's `git pull` there
fails until `wt track` fixes it. It prints one line saying what it changed. If it exits
non-zero, don't fix the branch by hand. Put its message in your report and carry on.

Open the PR against the brief's PR base with `gh pr create --draft`. If GitHub rejects
`--draft` because the repo doesn't support drafts, open it without and say so in your report.
Don't watch it, and never mark it ready, in the first run or a fix round. The coordinator does
both.

**Changes to the report.** Send the report after the screenshot exchange is done. Its last
line, and the last line of your final message, is
`PR <full URL>, head <SHA>, branch <wt/branch>, checks and reviews <state>`, or
`Stopped: <reason>` when there's no PR.

**Fix rounds.** A coordinator message that starts with `Fix round` is a fix round for your PR:
a failing check, a conflict, or a failing screenshot row. Beyond the one push in the
Authorization paragraph, each round authorizes its own commits, one push, and one description
edit. Do only what the message lists.
Add new commits and never amend, rebase, or reset. For a conflict, run `git fetch origin` and
merge `origin/<base>` into the branch. Run verification through `wt heavy`, then publish the
commits the same way Open the PR does, and run `wt track <branch>` after the push. When what the PR does changed, update its description:
read the current body with `gh pr view --json body -q .body`, change only the affected
bullets, keep the `### Screenshots` section and the `Closes`/`Refs` line as they are, and write
it back with `gh pr edit --body`. If the fix touches rendered code, send one new screenshot
request for the whole round as above, normal or check-only as Screenshots decides, after the
description edit. Log a `fix_round` event with `wt metrics log pr_outcome` (best-effort), then
end with a report message with the same last line.

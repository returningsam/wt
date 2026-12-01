---
name: pr
description: >
  Implement a GitHub issue or a described change (a bug fix, a feature, anything a PR can
  resolve) in an isolated git worktree, get independent subagent reviews before anything is
  pushed, fold them in, then open an assigned PR with before/after screenshots when it makes
  a visible change. Use when the user invokes /wt:pr, or asks to fix a bug or implement an issue in a
  worktree and PR it.
---

Implement an issue or change in a worktree, harden it against independent reviews, then open
the PR. Nothing leaves the machine until the findings are triaged and applied.

**Authorization:** invoking this skill authorizes one local commit sequence on the worktree
branch, one `git push` of it, one `gh pr create`, and the two status moves on the issue's
project-board item described in Resolve the issue and Open the PR. When the PR touches
rendered code, it also authorizes sending the repo's screenshot generator a request, normal or
check-only, and starting that generator's thread when none exists (see Screenshots and Open
the PR). Nothing else. No other branch, no force-push after the PR exists, no merge, no
writes to the original checkout, no other edit to the issue.

**Heavy jobs.** Every repo's sessions share one Mac, so run heavy work through `wt heavy --`.
It waits on `/tmp/heavy-jobs.lock` until the jobs ahead finish, then runs the command at low
priority. That covers the verification command, any full test, check, lint, or build, and the
push, whose hook often runs the tests. A targeted run of one or two spec files can skip it.
Keep any test-worker limit the repo asks for inside the command, as in
`wt heavy -- env VITEST_MAX_WORKERS=2 yarn test`. Wrap a command with `&&` or `;` whole, as
`wt heavy -- zsh -c '<command>'`, or only its first part waits. Never wrap a dev server, since
it would hold the lock until it stops.

The wait can outlast the 10-minute cap on a foreground Bash call, so run these in the
background and wait for them to finish. If one times out while waiting, run it again through
`wt heavy`, never without it.

## Coordinated runs

A task that says "Coordinated run for the <name> coordinator" comes from a `/wt:coordinate`
session. The coordinator speaks for the user: where this skill says to ask or tell the user,
that means the coordinator. Talk only to the coordinator, never to another session. The brief
settles the restatement, scope, starting point, PR base, and the repo's container folder, so
don't ask about those again. Wherever this skill says base, including the implementer brief and
the review's diff command, use the brief's PR base.

**Messages.** Never use `AskUserQuestion` in a coordinated run. Send everything to the
coordinator thread the brief names, with `t3_thread_send` and `mode: "queue"`. Start each
message with your key from the brief (P3 here) and its kind, then the content:

- `P3 question:` for anything you need decided. End your turn after it.
- `P3 status:` when the PR opens (`PR open <URL>, branch <wt/branch>`).
- `P3 screenshots: <request path>` to have the coordinator run a screenshot request. End your
  turn after it.
- `P3 report:` with the report, at the end of the first run and of each fix round, or when the
  coordinator sends `Send your report.` Make it your final message of the turn too.

The coordinator's reply arrives as a new message in this thread, starting with `Answer:`,
`Screenshots reply:`, `Feedback, no screenshot run:`, or `Fix round <n>`. A message that starts
with `Coordinator moved: <thread ID>` means a new coordinator took over. Send every later
message to that thread ID, and carry on with what you were doing. If you were waiting for an
answer, keep waiting, and resend nothing you already sent. If a send fails, put the message in
your final message of the turn instead, where the coordinator's liveness check reads it. If an
answer to an `AskUserQuestion` says the real answer will follow as a message, end your turn and
wait for it.

A brief that says "for one fix round only" skips sections 1 to 8. Confirm the branch with `git
status -sb`, run the Fix rounds steps below on the fix-round message in the brief, and end with
a report message.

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

Ask even when the change looks small. Apply confirmed review findings as Review says,
except one that falls under this list: ask about that one instead.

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
`<container>/.coordinator/shots/<branch, with / as ->.md` (for `wt/fix/i12-sidebar-counts`,
`wt-fix-i12-sidebar-counts.md`) and send a screenshots message naming that path. The
`Screenshots reply:` message gives the path of the generator's reply, or says why there is
none. Check the reply as the screenshot follow-up describes. If the reply is a question
from the generator, or the request was wrong, write a corrected request and send it again. If
the code is wrong, say so in your report. A `Feedback, no screenshot run:` message carries the
user's feedback instead, and authorizes its own commits, one push, and one
description edit, as a fix round does. Apply all of it, run verification through `wt heavy`,
publish and update the description the way fix rounds do, then rewrite the request at the same
path and send it again.

**Changes to opening the PR.** Before pushing, check `git branch --show-current`. If it's still
T3's temporary `wt/<8 hex>` name, or doesn't start with `wt/`, rename it to
`wt/<type>/i<issue>-<slug>` (`wt/<type>/<slug>` with no issue), adding `-2` if that name is
taken. Then make sure `<branch>` in `main/` exists, tracks `wt/<branch>`, and sits on its
history. T3 may have created it before the reset.

```bash
git branch -m wt/<branch>    # only when renaming
git show-ref -q --verify refs/heads/<branch> || git branch --track <branch> wt/<branch>
git merge-base --is-ancestor <branch> wt/<branch> || git branch -f <branch> wt/<branch>
git branch --set-upstream-to=wt/<branch> <branch>
```

`git branch -f` refuses when the user has `<branch>` checked out in `main/`. Leave it then, and
say so in your report. Open the PR against the brief's PR base with `gh pr create --draft`. If
GitHub rejects `--draft` because the repo doesn't support drafts, open it without and say so in
your report. Don't watch it, and never mark it ready, in the first run or a fix round. The
coordinator does both.

**Changes to the report.** Send the report after the screenshot exchange is done. Its last
line, and the last line of your final message, is
`PR <full URL>, head <SHA>, branch <wt/branch>, checks and reviews <state>`, or
`Stopped: <reason>` when there's no PR.

**Fix rounds.** A coordinator message that starts with `Fix round` is a fix round for your PR:
a failing check or a conflict. Beyond the one push in the Authorization paragraph, each round
authorizes its own commits, one push, and one description edit. Do only what the message lists.
Add new commits and never amend, rebase, or reset. For a conflict, run `git fetch origin` and
merge `origin/<base>` into the branch. Run verification through `wt heavy`, then publish the
commits the same way Open the PR does. When what the PR does changed, update its description:
read the current body with `gh pr view --json body -q .body`, change only the affected
bullets, keep the `### Screenshots` section and the `Closes`/`Refs` line as they are, and write
it back with `gh pr edit --body`. If the fix touches rendered code, send one new screenshot
request for the whole round as above, normal or check-only as Screenshots decides, after the
description edit. End with a report message with the same last line.

## 1. Resolve the issue, then claim it

If this session starts in the wt container rather than a checkout (the folder contains `.wt`
and `main/.git`), `cd main` first, since the commands up to and including `wt new` need a
checkout.

Argument is a description of the change or an issue URL / `#123` / number. For an issue read the
comments too (`gh issue view <n> --comments`) — the scope often lives there, not in the body.

Restate the work in a sentence. For a bug, that's observed vs. expected and where it likely
lives. For anything else, it's what changes and where. Ask **before** cutting the worktree if
it's a wishlist of several problems, two readings give different diffs, a feature has more
than one reasonable approach, or the spec is out of reach (a private Figma link, say). Keep
the issue number for the `Closes #N` or `Refs #N` trailer (see Open the PR).

Some parts of an issue can't be done in a PR: a dashboard setting, a CMS edit, a decision
someone else owns. Call them out in the restatement and scope the run to the rest. If none of
it can be done in a PR, stop and say so.

**Claim the issue before cutting the worktree, not after the PR.** The board is `wt.project`
in the repo's `.wt` (`git config -f <container>/.wt wt.project`, where the container is the
main checkout's parent), as `<owner>/<number>`. With no issue or no `wt.project`, skip the
board steps here and in Open the PR and don't mention them anywhere. Otherwise, once the
restatement holds and you're going to work the issue, move its item on that board to the
in-progress status straight away.
The board is how the user sees what's being worked on; a ticket sitting in `Todo` or `Needs
info` while a worktree is running reads as unclaimed, and moving it only at the end defeats
the point. Find the item with `gh project item-list <project> --owner <org> --format json`,
filtering on `content.repository` as well as the issue number — boards span repos, so numbers
collide — then set it:

```bash
gh project item-edit --id <item> --project-id <proj> \
  --field-id <status-field> --single-select-option-id <in-progress>
```

Project, field and option IDs may already be in memory for this repo; otherwise read them off
`gh project field-list <project> --owner <org> --format json`. If the issue isn't on that
board, nothing resembling an in-progress status exists, or the edit fails, keep it for the
report and carry on. Never stall the work over the board.

## 2. Cut the worktree

Base branch = the integration branch CLAUDE.md names (e.g. a `staging` release gate), else
`gh repo view --json defaultBranchRef -q .defaultBranchRef.name`.

Branch name: match existing convention
(`git branch -r --sort=-committerdate | head -20`) —
usually `<type>/i<issue>-<slug>`, where the type (`fix`, `feat`, `chore`, …) matches the work
and the repo's existing branches. Create the worktree with
`wt new --base origin/<base> <branch>` (not `EnterWorktree`). It prints the worktree path as its
last stdout line; `cd` there and confirm with `pwd && git status -sb`. You're on `wt/<branch>`;
`<branch>` in the main checkout tracks it, so the user can `git pull` there at any time to test
your commits.

If `wt new` exits 3, the repo isn't in the `main/` + `worktrees/` layout yet, or it is but
has no `.wt` file. Relay its instructions to the user and stop. A missing `.wt` is fixed
with `/wt:setup`; offer it, but don't run it without a yes.

All work happens in the worktree — never edit the original checkout. Install deps with the
package manager the committed lockfile implies.

## 3. Implement

Hand the implementation to an implementer agent, and pick its effort from the work. Every
implementer runs on Opus. Look at the code the restatement points to first, enough to judge
how hard the change is, then pick one:

| Agent | When |
|---|---|
| `wt:implementer-medium` | Docs, copy, config, or a small change whose location is already known |
| `wt:implementer-high` | A bug whose cause needs tracing, or a feature, including one that edits several files or areas. The default when unsure |
| `wt:implementer-xhigh` | The cause is still unknown after a first look, or the change touches auth, migrations, concurrency, a public API, or money |

Spawn it in the foreground (`run_in_background: false`) and give it the worktree path, the
restatement, the issue URL and its relevant comments, the base branch, and the repo's
verification command behind `wt heavy --` (`wt heavy -- yarn validate`,
`wt heavy -- make check`, …). If those agent types aren't available, spawn `general-purpose`
with `model: opus` and the agent file's instructions, and say so in the report.

When it returns, check its work rather than its summary: `git log <base>..HEAD` shows the
commit, and verification passes when you run it yourself through `wt heavy`. If it stopped
instead (no real defect, the code already does it, the scope grew), relay that and stop the run. If its result
is wrong or incomplete, spawn it again with what's missing, one tier higher if the miss looks
like the work was harder than you judged. Keep the adjacent problems it noted for the report.

## 4. Review — before anything is published

Invoke the **herd-review** skill (`Skill(skill: "herd-review")`) on the worktree. Hand it:

- the worktree path and the exact diff command (`git diff <base>...HEAD`),
- the restatement and the issue URL, if there is one,
- an explicit instruction that this is a `/wt:pr` run: **apply confirmed blocking and
  worth-fixing findings without asking**, since the run continues straight to the PR.

It reads the change, sizes the review to its risk, spawns read-only reviewers, triages the
merged findings against the code, and applies the confirmed ones. Keep its list of applied and
rejected findings for the report.

Re-run verification through `wt heavy` after the findings land, then add one clean commit for
them. Never amend, rebase, or reset committed work — the user may have pulled it, and rewritten history breaks
their `git pull`.

## 5. Screenshots

Run this after the review findings are committed, so the after shots show the final state.
Decide by whether a visible change is expected, not by which files changed. Rendered code is
anything that draws web pages, components or native app screens, including their styles and
tokens. Decide for the whole PR against its base, never for one round of commits. When the PR
body already has a `### Screenshots` section, the request is always normal, so the generator
can redo or remove the table.

- **No rendered code changed**, as in backend, CLI, docs or config work. Skip this section and
  the screenshot follow-up. Neither the PR body nor the report mentions screenshots.
- **Rendered code changed, but nothing should look different**, as in a refactor, a rename, a
  token move, or a dependency bump that reaches the UI. Send a check-only request. The
  generator captures and diffs the screens the diff could affect, confirms nothing changed,
  and adds nothing to the PR. The PR body never mentions it.
- **A visible change is expected.** Send a normal request. The generator adds a table of the
  visible changes to the PR.

Each repo has one screenshot generator, a separate session that runs `/wt:shots`. It captures
on its own worktree and dev servers and adds the Screenshots table to the PR. This run never
captures, and never switches, pulls, or starts anything in `main/`. Its part is the request,
since it knows the diff.

Each request ties up the generator's one runner and delays every other PR's requests. Finish
every current change first, make sure verification passes, and re-read the diff, then send one
request for the batch. Never send a request per change.

**Enumerate from the diff.** Each distinct visual change gets one row. When the same change
repeats across many screens, show one representative screen and name the others in the row's
label. Cover the states and variants the diff touches (hover or focus, error, empty, loading,
a mobile breakpoint, dark mode) only when the change looks different there. Mark a screen or
state you list only to confirm nothing changed as "check only". It never gets a row. Don't ask for
test evidence (a whole-app sweep, a functional run, timing strips) as rows. Some screens only
appear after an interaction (a button press, an open modal, a form error). List those from the
diff and the PR description, with the steps to reach them.

**Write the request now, and send it under Open the PR** once the PR exists. Start it with
`/wt:shots` and the PR URL, followed by `check-only` for a check-only request
(`/wt:shots <url> check-only`). Then give:

- How to reach each screen: the route, scenario or story, displays or breakpoints, and the
  exact list of steps or states. Name any app input (a colorway, a feature flag, a signed-in
  role) to use on both sides.
- Each screen marked "changes" or "check only". For a "changes" screen, say what changes,
  with coordinates where you know them. Describe only this PR's change, since the generator
  takes the before shots at the PR's own base, even on a stack.
- Known noise and what to do about it: a live timer, a step that advances on its own, an
  enter animation.
- Close-ups worth having, such as a small element on a large frame.

Leave the SHAs out, or give them only as a cross-check. The generator reads them from the PR.

## 6. Open the PR

```bash
wt heavy -- git push origin HEAD:<branch>   # wt/<branch> → origin/<branch>; always name the target
```

Write the body by the rules below, then run one `gh pr create`:

```bash
gh pr create --head <branch> --base <base> --assignee @me --title "…" --body "…"
```

`gh pr create` prints the PR URL as its last line. Keep it for the steps below and the report.
If it got lost, recover it with `gh pr view <branch> --json url -q .url`.

When this run sends a screenshot request, normal or check-only, send it once the PR exists.
The generator's thread is titled `Screenshot generator: <name>`, where `<name>` is `wt.name`
in the repo's `.wt`.

- **In T3**, find it with `t3_thread_search` for "Screenshot generator" (it searches this
  project by default), skipping archived threads. Send the request with `t3_thread_send` and
  `mode: "queue"`, so it waits behind other requests, and keep the run it returns for the
  screenshot follow-up.
- **If T3 has none**, search once more, since another run may have just started one. Then
  start it with `t3_thread_launch`, with that title, this thread's project and no
  `workspaceStrategy`, and the request as its message. Keep its link and run for the
  screenshot follow-up.
- **Outside T3**, look in `ListAgents` for a peer with that name and send the request with
  `SendMessage`. Nothing there can start a session, so with no peer, put the request in the
  report for the user to paste into a new session.

A failed send doesn't count as a Stops failure. Say so in the report.

`--assignee @me` is required. Description rules (standing user preferences):

- Terse bullets under `###` headings grouped by surface. Each: **bolded** statement of what
  changed, then at most one clause of why — dropped when self-evident. Outcome first, not
  mechanism.
- No prose paragraphs, no narrative summary, no restating the diff.
- No "Test plan" section. No "lint/type-check/CI is green" filler. No diff stats (line
  counts, `+X / −Y`, files changed).
- Keep `Closes #N` when there's an issue; with none, leave the trailer out. If the PR leaves any part of the issue or request undone, use `Refs #N`
  instead so merging doesn't close the issue. Never mention the reviews, the subagents, or this
  skill — the body describes the branch's current state only.
- If it stacks on another branch, it builds "on top of that branch", never "that branch's tip".
- Leave out a Screenshots section. The generator adds one before the `Closes`/`Refs` line
  when the PR has visible changes. Never mention a check-only pass.

With the PR open, move the board item on from in-progress to whatever status means *awaiting
review* (`Ready for review`, `In review`, …), using the same `item-edit` call as when you
claimed the issue. Same caveat: if there's no such status or the edit fails, keep it for the
report and move on.

## 7. Report

The report's first line is always the PR link, with the full URL as both text and target:

```
PR: [<full URL>](<full URL>)
```

Never a bare `#123`, and never leave the link out, even when the run ends with a warning.
Then:

- What the change does (a sentence or two), and which implementer tier did it.
- What the reviews changed: findings applied, findings rejected + why.
- Anything adjacent left alone deliberately, and any part of the issue a PR can't do.
- A board move that claiming the issue or opening the PR couldn't make, and why.
- Screenshots: the generator thread's link and that the request is queued, saying when it's
  check-only. If no request went out, why, and the request in a code block for the user to
  paste.

Leave out every line with nothing to say. Don't report an absent issue or board, a board move
that went through, the worktree's path, or how to pull the branch; the user knows the layout.
Leave the worktree on disk. `wt gc` removes it after the PR merges.

## 8. Screenshot follow-up

After the report, wait for the generator's reply. In T3 that's `t3_thread_wait` on the
request's run, then `t3_thread_read` for its last message. When the wait times out and
returns `next`, follow it and end the turn. Over `SendMessage`, the reply arrives as a
message. Never poll.

Check the reply against the diff. A screen that should have changed but showed no change, or
a difference the diff doesn't explain, means the request or the code is wrong. If it's the
request, send a corrected one the same way. If it's the code, tell the user rather than
fixing it unasked. The same goes for a difference on a check-only screen. If you meant that
change, the request should have marked the screen "changes", so send a corrected one. If you
didn't, it's a regression, so tell the user. A normal request that comes back with no rows
means every "changes" screen was marked wrong. Check the diff again, and send a corrected
request, check-only if nothing should look different. Then give the user a short follow-up:
the table is on the PR, plus any unverified rows, layout problems, or rows the generator
couldn't capture. A clean check-only reply needs only one line saying nothing changed.

If the branch gets new commits that touch rendered code later in this session, send a new
request, normal or check-only as Screenshots decides, once the whole batch is done and
checked. Feedback that arrives while a request is still out goes into the same batch. In T3
the generator skips a queued request when a newer one for the same PR is behind it, so wait
only on the newest request's run and ignore an earlier run's reply.

## Stops

- The diff grows past what the issue needs, or turns into a refactor the issue didn't ask
  for → say so, get a go-ahead before continuing past Implement.
- Push fails, `gh` unauthenticated, or verification fails for a reason unrelated to the change →
  stop with the actual output. Never open a PR on a tree you couldn't verify.

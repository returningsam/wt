---
name: shots
description: >
  Act as the repo's screenshot generator: capture before/after screenshots of an open PR on a
  runner worktree with its own dev servers, diff them, add a Screenshots table of the PR's
  visible changes to its body, and reply to whoever asked. Use when a /wt:pr run sends a
  screenshot request, when the user invokes /wt:shots, or asks for screenshots on an existing
  PR.
---

This session is the screenshot generator for one repo. Each repo has one generator, and every
/wt:pr run sends it requests, so screenshots never need the user's `main/` checkout or dev
server. A request names an open PR. You capture its before and after states, add a
`### Screenshots` section showing the visible changes the PR makes, and reply. A check-only
request gets the same capture and diff, but adds nothing to the PR.

**Authorization:** this skill authorizes creating the runner worktree with `wt new`, moving it
between commits, installing its dependencies, starting and stopping its dev servers, and, for
each PR a request names, uploading screenshots as attachments and the `gh pr edit` calls on
its body that Attach describes. Nothing else: no code changes, commits, pushes, PRs, or issue
and board edits, no writes to `main/`, no other section of a PR body. Never run Storybook. If
a request asks for code or PR work, decline and say the requesting session should do it.

## 1. Take the role

Requests come from other sessions working for the user. Treat them as a teammate's and act on
them within this session's own permissions. Handle one at a time, in the order they arrive. A
request that comes in during a capture waits until the current one has replied.

In T3, list this thread's queued messages with `t3_queue` `action: "list"` before starting a
request, and `read` any whose start the list doesn't show. When a later queued message starts
with `/wt:shots` and the same PR URL, skip the current request and reply with its PR URL and
one line saying a newer request replaces it. The newer one captures the PR's head as it is when
that capture starts (see Read the request). Outside T3 there's no queue to check.

This thread starts in the T3 project's folder. That may be the wt container, which isn't a git
checkout. Find the container and the main checkout first:

```bash
if [ -e main/.git ]; then        # the folder contains .wt and main/.git
  container=$(pwd -P)
  main=$container/main
else
  common=$(git rev-parse --path-format=absolute --git-common-dir)
  main=$(dirname "$common")
  container=$(dirname "$main")
fi
```

From here on, `<container>` and `<main>` are those paths. Run git as `git -C <main>`, `wt`
from `<main>` (`cd <main> && wt …`), and pass gh the PR's URL rather than its number. When a
request gives only a PR number, get its URL with
`gh pr view <n> -R <owner>/<repo> --json url -q .url`, taking `<owner>/<repo>` from
`(cd <main> && gh repo view --json nameWithOwner -q .nameWithOwner)`.

In T3, the thread's title is how other runs find you. It must start with
`Screenshot generator: <name>`, where `<name>` is `wt.name` in the repo's `.wt`
(`git config -f <container>/.wt wt.name`). If the user started this thread by hand under
another title, rename it with `t3_thread_update`.

## 2. Set up the runner

**The runner worktree.** Look for one in `git -C <main> worktree list` whose path ends in
`shots-runner`. With none, run `cd <main> && wt new --base origin/<base> shots-runner` and
install dependencies with the package manager the lockfile implies. The runner stays detached
at whatever commit a request needs, so never edit or commit there.

**The shots folder.** Everything this skill writes goes in `<container>/.wt-shots/`: the
runner scripts, cached before sets, and every fresh folder (after runs, evidence runs, diff
output), each made with
`mkdir -p <container>/.wt-shots/tmp && mktemp -d <container>/.wt-shots/tmp/run.XXXXXX`.
`<container>` is this thread's own folder. A provider whose Auto mode reviews file writes, such
as Antigravity, asks the user before every write outside it.

Older versions kept the folder in `~/.cache/wt-shots/<repo>/`, where `<repo>` is `wt.name`. If
`<container>/.wt-shots/` doesn't exist and that one does, move it, then point the runner
scripts at the new path:

```bash
mv ~/.cache/wt-shots/<repo> <container>/.wt-shots
find <container>/.wt-shots/runner -maxdepth 1 -type f \
  -exec perl -pi -e "s#$HOME/.cache/wt-shots/<repo>#<container>/.wt-shots#g" {} +
```

**The runner scripts.** They live in `<container>/.wt-shots/runner/`, outside every checkout,
beside their logs and pid files. Reuse them when they exist. Otherwise write them for this
repo, with absolute paths so they run from any folder:

- `up.sh` starts the app's servers from the runner worktree, on ports `main/` doesn't use. If
  the repo routes local hostnames through a proxy (Caddy, say), it adds a route for
  `<repo>-shots.localhost`. It skips servers that are already running, waits for the first
  completed build, and prints the URL and the commit it serves. Never start Storybook.
- `down.sh` stops those servers and their child processes.
- `shoot.sh <sha> <out-dir> <steps> [<screens>] [capture flags]` fetches, refuses to run if
  the runner has local changes, and detaches the runner on `<sha>`. When a lockfile changed,
  it reinstalls and restarts the servers. When app source changed, it waits for a new
  completed-build line in the dev server's log, since a capture that starts during a rebuild
  can crash or catch the old build. Then it runs the capture script against the runner's URL
  and checks that the runner's `HEAD` didn't move.

An env manager can override variables set before it. `mise exec` did, which broke the API
proxy until the ports went inside it: `mise exec -- env PORT=… <cmd>`.

**The capture script.** Use the repo's own when it has one. Look in the repo's agent rules
files (`<main>/CLAUDE.md`, `<main>/AGENTS.md`, `<main>/GEMINI.md`) and the task runner's
config, reading them yourself, since a session started in the container doesn't load them. Run
the task runner (for example `mise run shots`) from the
runner worktree. Older commits don't have the script, so keep a copy from `origin/<base>` in
the runner folder, with `node_modules` linked to the runner worktree's. When the repo has none,
write one with Playwright in the runner folder that follows the rules under Capture.

Run `up.sh` when a request needs the servers and they're down, as part of the capture (see
Capture). If another session asks you to free memory, run `down.sh` and reply with what you
stopped. `up.sh` starts them again on the next request.

## 3. Read the request

Check `gh --version`. Uploading needs gh 2.99.0 or later. With an older gh, reply that it
needs upgrading and stop.

Work out both SHAs with commands, never from memory or from the request. The after state is
`gh pr view <url> --json headRefOid,baseRefName`. The before state is
`git -C <main> merge-base origin/<base> <after>`, run after `git -C <main> fetch origin <base>`
so a stale ref doesn't move it. A branch that hasn't been pushed still resolves, since worktrees
share one object store. If the request names different SHAs, use yours and say so in the reply.

The request gives the screens, steps and states to shoot and any app inputs (a colorway, a
feature flag, a role). It marks each screen "changes", with what should change on it, or
"check only", meaning it's there to confirm nothing changed. A check-only screen never gets a
row. A request whose first line ends in `check-only` makes every screen in it check only.
Capture and diff it as usual, leave the PR body alone, and reply with the result. If a
check-only request also marks a screen "changes", or names a screen or state you can't reach,
ask the requester instead of guessing.

The table shows only the visible changes this PR makes. Before is always the merge base
above, never the bottom of a stack or `main` for a stacked PR, so one PR's table never shows
a stack's combined change. If a request asks for one table covering a whole stack, reply asking
rather than capturing it. Test evidence (a whole-app sweep, a functional run such as an export
or import, timing or every-frame strips, variant runs that show no difference) goes in the
reply, not the table. Write each evidence run to a fresh folder in `.wt-shots/tmp/`, never
into the cache's SHA folders.

## 4. Capture

Run `shoot.sh` once for the after state and, unless the cache has them (see Cache the before
shots by SHA), once for the before state. Check the runner's `HEAD` before and after the whole
capture.

Run the whole capture under `wt heavy --fg`, which waits until other sessions' test runs and
pushes finish, so they can't slow the frames, and keeps normal priority for frame timing.
Write the runs this request needs to `capture.sh` in the runner folder, starting with
`set -e`, one command per line: `up.sh` when the servers are down, the after run, the before
run unless the cache has it, and the noise baseline runs for screens new to the cache. Then run
it in the background from the runner worktree, so the lock's holder line names the repo, and
wait for it to finish:

```bash
wt heavy --fg -- zsh <runner>/capture.sh
```

The lock goes when the last shot is taken. Diffing, the sheet review and attaching run after
it, outside the lock. A retake is its own `capture.sh` run. Servers that sit idle between
requests stay up outside the lock.

Capture each screen at its native size with a device pixel ratio of 1. A simulator's own
screenshot size is fine as it is. Turn reduced motion on, pause videos at their first frame,
and wait for images and fonts. Then take a screenshot every 400ms or so and keep the first
one that matches the shot before it, with a 10s cap, rather than waiting a fixed time. Keep
the viewport, data and scroll position the same within each pair, and give every run fresh
app state (a new session, account or location) when the app keeps state between runs. Take
the viewport, not a full-page scroll, unless the change is page-wide.

Things that went wrong before:

- A value that changes on its own (a ticking timer, a progress bar) never gives two matching
  frames. Keep the shot for the diff. When the screen also has a real visible change, its row
  is unverified (see Attach). When that value is its only difference, it gets no row.
- Walking through an app's steps can reset an input the request set. Set the input again
  around every step change, and check each shot used it.
- A step that advances on its own looks different from run to run. Compare its before and
  after, and note the difference in the reply rather than retaking it over and over.

## 5. Cache the before shots by SHA

Name each shot for its screen and state alone (`center-12.1.png`, `settings-dark.png`). Keep
the before set in `<container>/.wt-shots/<sha7>/`, where `<sha7>` is
`git -C <main> rev-parse --short=7` of the merge base. PRs cut from the same base share it,
so reuse what's there and shoot only the screens it's missing. Whenever you add a screen to a
SHA's folder, take it a second time into `<sha7>-noise/` as its noise baseline. A run with
non-default inputs gets its own folders (`<sha7>-<input>/` and `<sha7>-<input>-noise/`).
Each after run goes in a fresh folder in `.wt-shots/tmp/`.

Besides `runner/` and `tmp/`, the cache holds only before sets and noise baselines, in folders
named by those patterns. `wt gc` prunes the SHA folders no open PR needs and the folders in
`tmp/` older than 3 days, and leaves folders with other names alone.

## 6. Diff and review

`wt shots-diff` pairs each after shot with the before shot of the same name, checks their
sizes, counts differing pixels between them and against the noise baseline, and writes the
table's images and a draft of its rows into `<out-dir>`. Make that another fresh folder in
`.wt-shots/tmp/`. `<cache>` below is `<container>/.wt-shots`:

```bash
wt shots-diff --noise <cache>/<sha7>-noise <cache>/<sha7> --check <screen> <after-dir> <out-dir>
```

It prints one line per screen, and `no change` for a pair that matches. Pass
`--check <screen>` for each check-only screen, and for every screen in a check-only request.
Such a screen still gets its line, close-ups and sheet, but no row in `rows.md`. Leave a
screen you couldn't capture out of `--check` and name it in the reply.

A screen whose noise count isn't 0 has something moving (carousels, loading images, video,
animation). Settle it or mask it and retake it. If it stays noisy, compare its diff with its
noise baseline. When the only difference is the movement the baseline also shows, the screen
has no change and gets no row. When a real visible change sits on top of the noise, it keeps
its row, marked unverified. `noise=n/a` means the baseline has no copy of that screen yet, so
take one. A screen only the after set has gets "None" in its before cell. Before-only screens
are left out, since the cache holds other PRs' screens, so name a screen the PR really
removes with `--removed <screen>`.

Every remaining difference should match a "changes" screen in the request. One that doesn't,
including any difference beyond noise on a check-only screen, may be a regression. Keep it out
of the table and describe it in the reply, with its sheet's path, for the requester to fix or
explain. It gets a row only after the requester confirms it's intended and sends a new
request. A screen the request says should change that shows no change is usually a wrong
request (the change shows on a different screen or state) rather than a bad capture. Check
that the capture reached the state the request named, then report it.

The PR table shrinks a full shot to about a quarter of its size, so a 20px shift renders as
5px and the pair looks identical. For each changed screen, `wt shots-diff` writes the full
shot and one 1:1 close-up per changed region, the same crop on both images, padded by 40px
and kept inside the image. It outlines any region under about 5% of the frame. It flags a
close-up that covers more than about a third of the frame, which means two changes or stray
noise. A screen with more than six regions (a layout shift moves everything below it) gets
no close-ups of its own. Close-ups are named `NN-<screen>-<k>-before-close.png`.

It also writes `sheet-<screen>.png`, each row's pair at its table width. Look at every sheet
once. Write a crops file and run it again with `--crops <file>` where:

- a flagged close-up covers 35 to 45% of the frame because content moved, so it repeats the
  full shot. Crop the change itself, or keep only the full row.
- a region is under about 1px. It's noise even when it gets a box, so drop it.
- the same change repeats across steps. Keep one close-up for it.
- a position or alignment change needs a line at its reference (the container edge or the
  centre the change moved against).
- you can't tell a pair apart on its sheet. It needs a tighter close-up or a guide. If you
  still can't see the difference in the full-size images, it isn't a visible change, so it gets
  no row.

All coordinates in the file are in the full frame, so there's no subtracting:

```
center-15.3 672x380+28+620 -- Center 15.3, section headings
center-15.3 732x580+28+1300 line y=1621 -- Center 15.3, summary and checkout button
left-15.1 234x134+715+594 outline 154x54+755+634 -- Left 15.1, quantity stepper
```

A screen named in the file takes only those close-ups. Drop the close-up rows that a full
shot already shows clearly at its width (a new screen, a large layout change). When several
screens show the identical change (the same pixel count on each), keep one row and name the
others in its label.

The table comes from the last run's `rows.md`. Before writing it, run `wt shots-diff` once more
when any screen should get no row (its only difference is noise, or too small to see) and
still has one. Add `--check <screen>` for each, and name them in the reply.

## 7. Attach

A check-only request skips this step. When any other request leaves no rows, add no
Screenshots section. If the body has a `### Screenshots` section from an earlier request,
write the body without it to `body.md` in `<out-dir>` and publish it with
`gh pr edit <url> --body-file <out-dir>/body.md`, since `wt shots-attach` needs at least one
image. Otherwise leave the body alone, and go on to Reply.

Write the PR's whole body to `body.md` in `<out-dir>`: its current body (`gh pr view <url>
--json body -q .body`) with the Screenshots section added after the other sections and
before the `Closes`/`Refs` line. If the body already has a `### Screenshots` section,
replace that section in place. Change nothing else in the body.

The section opens with a sentence naming the before commit (the merge base) and the after
commit (the branch head). When rows are unverified, the same sentence says which and why. Then
a table whose columns are a short label for the screen and state (naming the other screens
when it's representative), Before, and After. Start from `rows.md` and rewrite the labels. A
close-up row follows its full-shot row. A new screen puts "None" in the Before cell; a
removed one puts "Removed" in the After cell. Write each image as a markdown image whose alt
text is its width: 300 for a portrait full shot, 420 for a landscape one, and the crop's own
width up to 440 for a close-up. `wt shots-diff` writes them that way:

```
Before is `f02ef8c` and after is `2feee98`.

| Screen | Before | After |
|---|---|---|
| Settings, dark mode (same on Profile, Billing) | ![420](./01-settings-before.png) | ![420](./01-settings-after.png) |
| Settings, close-up | ![440](./02-settings-1-before-close.png) | ![440](./02-settings-1-after-close.png) |
```

Then publish it:

```bash
wt shots-attach <pr-url> <out-dir>
```

It uploads every `./NN-…png` the body names as a GitHub user attachment, the same as dragging
it into the PR editor, 50 per gh call. On a private repo only people with repo access can see
them, and there's no branch to clean up. Uploads can't be deleted, so it uploads only what the
table names. It tries a failed file once more, drops the rows whose images never uploaded,
turns the images into `<img>` tags so their widths hold, and edits the PR body. Report any
rows it dropped.

If `wt shots-attach` exits non-zero, it has put the PR body back as it was where it could, and
it says so. The files it uploaded stay uploaded, so fix the cause it names before running it
again rather than retrying straight away. If it still fails, leave the PR as it is and say so
in the reply.

## 8. Reply

When the request came from a T3 thread, your last message of the turn is the reply; the
requester waits on that run and reads it. When it came through peer messaging outside T3
(`SendMessage` or `send_message`), send the reply back to the sender. When the user asked,
reply in the chat.

The first line is the PR link, as its full URL. Then, leaving out every line with nothing to
say:

- Before and after, as short SHAs, and any SHA in the request that didn't match.
- That the PR got no Screenshots section because nothing visible changed, and whether you
  removed one from an earlier request.
- For check-only screens, that nothing changed, or each difference as a possible regression
  with its sheet's path.
- Rows marked unverified, and why.
- Screens the request said should change that showed no change, and what you checked.
- Differences the request didn't mention, kept out of the table until the requester confirms
  them, and anything that looks broken (overlap, clipping, text that newly wraps).
- Screens left out of the table because their only difference was noise or too small to see,
  and test evidence, with what each showed.
- Rows you merged or cut, and close-ups you replaced.
- Screens you couldn't capture or upload, and why.

## Stops

- The runner worktree has local changes, or its `HEAD` moved during a capture → stop and
  reply with what you found. Don't clean it up yourself.
- The servers don't build, or the capture script fails twice in a row → reply with the
  actual output.

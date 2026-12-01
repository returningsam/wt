# wt

Git worktrees in a predictable layout, on branches the main checkout can pull from.

```
<repo>/
├── .wt                       layout marker: name and project board
├── main/                     main checkout — dev servers run here
└── worktrees/
    └── wt-fix-i545-foo/      worktree on branch wt/fix/i545-foo
```

An agent commits on `wt/<branch>` in the worktree. `<branch>` in `main/` tracks that branch
locally, so `git switch <branch> && git pull` in `main/` picks the work up without removing
the worktree, and hot reload keeps running.

## The .wt file

`<repo>/.wt` marks the layout. `wt new` won't create worktrees without it. It uses
git-config syntax, so both shell scripts and git can read it:

```
[wt]
	name = bk-rail
	project = UseAllFive/12
```

- `name` — the project's display name. The custom T3 Code build uses it for project titles.
- `project` — the repo's GitHub project board as `<owner>/<number>`, for issue skills.

`/wt:setup` writes the file after looking at the repo, and you confirm it first.

## Install

```sh
claude plugin marketplace add returningsam/wt
claude plugin install wt@wt
```

The plugin's `bin/` is on Claude's `PATH`. For a plain terminal, add it yourself:

```sh
export PATH="$HOME/.claude/plugins/marketplaces/wt/bin:$PATH"
```

## Commands

- `wt new [--base <ref>] <branch>` — create `worktrees/wt-<branch>` on `wt/<branch>`, and
  point `<branch>` in `main/` at it. Prints the worktree path. Starts from an existing local
  or remote `<branch>` when there is one, otherwise from the default branch.
- `wt rm [--force] <branch | path>` — remove the worktree and its `wt/` branch, and point
  `<branch>` back at `origin/<branch>`. Refuses when the worktree is dirty or its commits
  exist nowhere else.
- `wt gc [--dry-run] [--all]`: removes the repo's merged worktrees and prunes its stale
  screenshot cache folders. `--all` does it for every repo in the registry (see below), and
  `--dry-run` prints what it would do without removing anything.

  It removes a worktree on `wt/<branch>` only when the tree is clean, no process has its working
  directory inside it, and the work has merged. Merged means `wt/<branch>` is an ancestor of the
  default branch and has at least one commit made on it, or a merged PR for `<branch>` contains
  `wt/<branch>`. For that squash-merge case it runs `wt rm --force`, then deletes `<branch>` in
  `main/` when nothing has it checked out and the PR contains it. It skips the main checkout,
  the `shots-runner` worktree, and worktrees that aren't on a `wt/` branch.

  In `~/.cache/wt-shots/<wt.name>/` it deletes a folder named `<sha>`, `<sha>-noise`,
  `<sha>-<input>`, or `<sha>-<input>-noise` once the folder is more than 3 days old, unless
  `<sha>` starts the head or merge base of an open PR. It keeps `runner/` and names any folder
  that doesn't fit those patterns without touching it.

  The PR checks use `gh` against `origin`'s GitHub repo. When `gh` is missing or fails, gc skips
  the squash-merge check and the cache and says so. It prints one line per removal, per pruned
  folder, and per merged worktree it had to skip, and exits 1 when a removal failed.
- `wt migrate` — move a repo into the `main/` + `worktrees/` layout. Repairs existing
  worktrees and moves Claude's per-project history to the new path. Run it with the editor and
  dev servers closed; it moves the repo out from under anything open on it.
  Then run `/wt:setup` to write `.wt`.
- `wt shots-diff [--noise <dir>] [--crops <file>] [--removed <screen>] [--check <screen>] <before-dir> <after-dir> <out-dir>`: pairs
  before and after screenshots by file name, counts the pixels that differ, and writes a PR
  table's images to `<out-dir>`. Each changed screen gets a full shot and a padded close-up of
  each changed region, a draft of the table's rows in `rows.md`, and a contact sheet per screen.
  `--crops` gives close-ups by hand, `--removed` adds a row for a screen the change removes,
  and `--check` diffs a screen without giving it a row. Needs ImageMagick 7.
- `wt shots-attach <pr-url> <dir>`: uploads the screenshots `<dir>/body.md` names as PR
  attachments, turns them into `<img>` tags, and makes the file the PR's body. Needs gh 2.99.0
  or later.
- `wt heavy [--fg] [--] <command...>`: runs the command while holding `/tmp/heavy-jobs.lock`,
  so test suites, builds, pushes with a test hook, and screenshot captures from every repo's
  sessions run one at a time. The command runs under `nice -n 10`. `--fg` keeps normal
  priority, for captures whose frame timing needs it. When the lock is taken, it prints one line
  on stderr, naming the holder's repo, branch, and command when another `wt heavy` holds it, then
  waits. It exits with the command's status, or 2 on a usage error.

  The command gets `HEAVY_JOBS_LOCKED=1`. When that's already set, an ancestor holds the lock,
  so `wt heavy` runs the command directly. A repo's own hook can take the same lock with
  `/usr/bin/lockf -k /tmp/heavy-jobs.lock` when `HEAVY_JOBS_LOCKED` isn't set; taking it a
  second time under a holder deadlocks. Off macOS it uses `flock`, or runs the command without
  a lock when neither exists.

`~/.local/state/wt/repos` is the registry `wt gc --all` walks, with one container path per line.
`wt new` and `wt gc` add the current repo, and `wt gc --all` drops repos whose `.wt` is gone.
It follows `XDG_STATE_HOME` when that's set. `WT_STATE_DIR` and `WT_SHOTS_DIR` move the state
folder and the screenshot cache, for testing.

`wt new` exits 3 when the repo still needs migrating, or when `.wt` is missing. `wt` with no
arguments lists the commands.

Before 0.8.0 these were separate scripts named `wt-new` and `wt-rm`. In 0.8.0,
`wt migrate` was `wt new --migrate`.

## Claude integration

`WorktreeCreate` and `WorktreeRemove` hooks route `claude --worktree` and worktree-isolated
subagents through `wt new` and `wt rm`, so agent worktrees land in the same layout.

A `SessionStart` hook runs the plugin's own `wt gc --all` in the background, at most once a
day. It writes the run's output to `~/.local/state/wt/gc.log`, holds `gc.lock` beside it so two
sessions can't start it at once, and prints nothing into the session.

The `pr` skill (`/wt:pr`) implements an issue in a worktree (a bug fix, a feature, anything a
PR can resolve), runs independent reviews over it, then opens an assigned PR from `wt/<branch>`
to `origin/<branch>`. It hands the implementation to one of the plugin's `implementer-*`
agents, all on Opus, picking `medium`, `high`, or `xhigh` effort from how hard the work looks.
When the change touches rendered code, it sends the repo's screenshot generator a request that
marks each screen as one that changes or one to check only, starting that generator's T3
thread if none exists. For a change that shouldn't look different, the request is check-only.

The `shots` skill (`/wt:shots`) runs in that generator session, one per repo. It captures the
before and after states of a PR on its own `shots-runner` worktree and dev servers, so your
`main/` checkout and dev environment stay untouched. It uploads the shots as attachments on
the PR (gh 2.99.0 or later) and adds a before/after table of the PR's visible changes to the
PR body. Screens that only confirm nothing changed are diffed but stay out of the table. A
pixel diff finds each change, and a cropped, annotated close-up keeps a small change visible
at table size. Requests are handled one at a time.

The `coordinate` skill (`/wt:coordinate`) runs in a long-lived coordinator session, one per
repo, inside T3 Code. You bring it issues or a goal. It checks them against open issues,
proposes how to split them into PRs and how much effort each needs, and waits for your
approval. Then it starts a delegated T3 thread for each PR that runs `/wt:pr` in its own
worktree. PR threads talk only to the coordinator. The coordinator answers what the approved
plan already settles, asks you the rest, and runs the screenshot generator for them. It watches the PRs,
sends a PR's own thread back to fix failing checks and conflicts, leaves review comments to
you, and tells you when each PR is ready, with a merge order. It never merges. When a PR
merges, it runs `wt gc` to remove the PR's worktree. Its state lives in
`<repo>/.coordinator/ledger.md`.

The `setup` skill (`/wt:setup`) writes or updates `.wt`. It suggests a name and finds the
repo's project board from the boards its recent issues are on.

The `clean` skill (`/wt:clean`) lists the repo's worktrees, removes the merged ones with
`wt gc`, sorts the rest by whether removing them loses anything, and runs `wt rm` on the ones
you pick.

## Rules that keep `git pull` working

Never amend, rebase, or reset commits on a `wt/` branch — the main checkout may already have
pulled them. Push with `git push origin HEAD:<branch>`.

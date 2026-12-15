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
- `wt rm [--force | --merged] <branch | path>` — remove the worktree and its `wt/` branch, and
  point `<branch>` back at `origin/<branch>`. Refuses when the worktree is dirty or its commits
  exist nowhere else. `--merged` drops only the second check, for a squash-merged branch.
- `wt track [<branch>]`: puts `<branch>` in `main/` back the way `wt new` leaves it, for a
  worktree `wt new` didn't make, such as a coordinated PR thread's. It creates `<branch>` if
  it's missing, sets its upstream to `wt/<branch>`, and fast-forwards it to `wt/<branch>`. When a
  worktree has `<branch>` checked out, it fast-forwards there only if that tree has no
  uncommitted changes. It never moves `<branch>` off commits of its own, and exits 1 when
  `<branch>` has diverged from `wt/<branch>`. `<branch>` defaults to the current `wt/` branch. It
  runs from any worktree or the container, is safe to repeat, and prints one line saying what it
  changed.
- `wt gc [--dry-run] [--all] [--register]` — remove the repo's merged worktrees and prune its
  stale folders in `<container>/.wt-shots/`. `--all` does it for every repo in the
  registry, `--dry-run` prints what it would do, and `--register` only adds the current repo to
  the registry. The header of `libexec/gc` lists the rules it checks before removing anything.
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
- `wt metrics <log|report|path> [...]`: records append-only JSONL outcomes in
  `~/.local/state/wt/metrics.jsonl` (`dispatch`, `review`, `pr_outcome`) and summarizes routing
  headroom, PR quality by model, mixed-review precision and unique catch rates, and tuning
  signals.
- `wt install [--claude] [--antigravity] [--dotfiles] [--t3code [path]] [--apply-t3code] [--source <wt-dir>] [--all] [--dry-run]`:
  single deploy script for updating Claude Code, building and validating `~/.gemini/config/plugins/wt`
  from canonical skills and prompts, bumping the dotfiles submodule, and checking or applying
  the minimal T3 Code quota-exposure patch.

`~/.local/state/wt/repos` is the registry `wt gc --all` walks, with one container path per line.
`wt new`, `wt gc`, and the `SessionStart` hook add the current repo, and `wt gc --all` drops
repos whose `.wt` is gone.
It follows `XDG_STATE_HOME` when that's set. `WT_STATE_DIR` and `WT_SHOTS_DIR` move the state
folder and the screenshot cache, for testing.

`wt new` exits 3 when the repo still needs migrating, or when `.wt` is missing. `wt` with no
arguments lists the commands.

Before 0.8.0 these were separate scripts named `wt-new` and `wt-rm`. In 0.8.0,
`wt migrate` was `wt new --migrate`.

## Agent integration

`wt` is the single source of truth for skills, canonical agent prompts (`references/prompts/`),
routing and quota rules (`references/model-routing.md`), and outcome metrics (`wt metrics`).
`scripts/build-agents` generates provider-specific agent wrappers for Claude Code and
Antigravity CLI from those canonical prompts, and `wt install` deploys them.

`wt install --antigravity` copies the skills and references into `~/.gemini/config/plugins/wt` as
regular files, because Antigravity refuses to read through symlinks that leave the plugin folder.
Edits in a checkout don't reach Antigravity until you run it again. Each run builds and validates
the whole plugin before replacing the old one, so a failed run leaves the old one in place.

`WorktreeCreate` and `WorktreeRemove` hooks route `claude --worktree` and worktree-isolated
subagents through `wt new` and `wt rm`, so agent worktrees land in the same layout.

A `SessionStart` hook adds the session's repo to the registry, and runs the plugin's own
`wt gc --all` in the background at most once a day. It writes the run's output to
`~/.local/state/wt/gc.log`, holds `gc.lock` beside it so two sessions can't start it at once,
and prints nothing into the session.

The `pr` skill (`/wt:pr`) implements an issue in a worktree (a bug fix, a feature, anything a
PR can resolve), runs independent reviews via `/wt:herd-review`, then opens an assigned PR from
`wt/<branch>` to `origin/<branch>`. It hands implementation to an implementer on the session's
own provider, picking `medium`, `high`, or `xhigh` effort from how hard the work looks.
When the change touches rendered code, it sends the repo's screenshot generator a request that
marks each screen as one that changes or one to check only, starting that generator's T3
thread if none exists. For a change that shouldn't look different, the request is check-only.

The `herd-review` skill (`/wt:herd-review`) sizes a review from 1 to 5 read-only lenses, mixes
top-tier model families on 3+ and risk-flag reviews (inverting Lens 1 against the implementer's
family), routes Lens 3 convention checks to a mid-tier cloud model, triages findings against the
code, and logs per-lens precision and unique catches via `wt metrics`.

The `shots` skill (`/wt:shots`) runs in that generator session, one per repo. It captures the
before and after states of a PR on its own `shots-runner` worktree and dev servers, so your
`main/` checkout and dev environment stay untouched. It uploads the shots as attachments on
the PR (gh 2.99.0 or later) and adds a before/after table of the PR's visible changes to the
PR body. Screens that only confirm nothing changed are diffed but stay out of the table. A
pixel diff finds each change, and a cropped, annotated close-up keeps a small change visible
at table size. Requests are handled one at a time.

The `coordinate` skill (`/wt:coordinate`) runs in a long-lived coordinator session, one per
repo, inside T3 Code. Root the repo's T3 project at `<repo>/`, the container, so the ledger and
every worktree sit inside it; a project rooted at `main/` works too. Sessions started in the
container don't load `main/CLAUDE.md`, `main/AGENTS.md`, `main/GEMINI.md`, or `main/.claude/`
settings, so the skills read the repo's agent rules files themselves. Keep one T3 project per
repo. You bring the coordinator issues or a goal. It checks
them against open issues, proposes how to split them into PRs and how much effort each needs,
and waits for your approval. Then it starts a T3 thread for each PR, listed in the sidebar, that
runs `/wt:pr` in its own worktree. PR threads talk only to the coordinator, by message. While
they run, a scheduled check every 20 minutes catches one that stopped without reporting. The
coordinator answers what the approved plan already settles, runs the screenshot generator for
them, and runs a safe command that T3 declined for a PR thread on Antigravity CLI. For that,
add an Antigravity CLI instance in T3 whose id or name contains "deny", with Auto mode
escalations set to "Deny and continue". It asks you the rest in a short-lived `Question:`
thread, so other threads' messages don't wait on your answer. It watches the PRs, sends a PR's
own thread back to fix failing checks and conflicts, leaves review comments to you, and tells you when each PR is ready, with a
merge order. It never merges. When a PR merges, it runs `wt gc` to remove the PR's worktree. Its
current state lives in `<repo>/.coordinator/ledger.md`, which it reads every turn. Its decisions
log and the rows of merged and dropped PRs go in `decisions.md` and `archive.md` next to it, so
the ledger stays small.

The `coordinate-handoff` skill (`/wt:coordinate-handoff`) runs in the coordinator thread and
hands the role to a fresh coordinator thread. Run it when the coordinator's context is long or
stale, or after a plugin update so the coordinator runs the new `/wt:coordinate`. It brings the
ledger current, writes what lives only in the old thread's context to
`<repo>/.coordinator/handoff.md`, releases the old thread's PRs and scheduled check, renames it
`Coordinator (retired): <name>`, and starts the new thread. The old thread then only forwards
messages that still reach it. After `wt install`, a running session sees a new skill or a new
skill version only after a restart. For a plugin update, restart the old coordinator thread
first, only so it runs the current handoff skill, then run the handoff. The new thread loads the
new `/wt:coordinate` on its own.

The `setup` skill (`/wt:setup`) writes or updates `.wt`. It suggests a name and finds the
repo's project board from the boards its recent issues are on. It also offers to make every
session started in the repo's T3 project folder, the container or `main/`, auto-compact at
about 200k tokens. That covers the coordinator, the screenshot generator, and your own sessions
there, but not PR threads in worktrees.

The `clean` skill (`/wt:clean`) lists the repo's worktrees, removes the merged ones with
`wt gc`, sorts the rest by whether removing them loses anything, and runs `wt rm` on the ones
you pick.

## Rules that keep `git pull` working

Never amend, rebase, or reset commits on a `wt/` branch — the main checkout may already have
pulled them. Push with `git push origin HEAD:<branch>`.

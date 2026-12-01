---
name: clean
description: >
  Find stale git worktrees in the current repo, remove the ones whose work is already
  merged, and sort the rest into safe-to-remove, needs a decision, and keep for the user to
  pick from. Use when the user invokes
  /wt:clean, or asks to clean up, prune, or list stale worktrees.
---

Clean up worktrees in the current repo. Gather facts, classify, remove merged work, ask
about the rest, then remove what the user picks. `wt gc` decides what counts as merged and
removes it, so this skill and the daily `wt gc` run never disagree.

**Authorization:** invoking this skill authorizes `git fetch --prune`, `git worktree prune`,
`wt gc` (which removes merged worktrees and stale screenshot cache folders without asking), and
removing the worktrees the user selects under Ask. Nothing else: no pushes, no edits inside a
worktree, no changes to `main/`'s checked-out branch.

## 1. Gather

Run from anywhere in the repo. Find the main checkout with
`git rev-parse --path-format=absolute --git-common-dir` (its parent). Then:

```bash
git -C <root> fetch -q --prune origin
git -C <root> worktree prune -v
git -C <root> worktree list --porcelain
default=$(git -C <root> symbolic-ref -q --short refs/remotes/origin/HEAD || echo main)
```

Report what `worktree prune` removed; those were entries whose directory was already gone.

Then run `wt gc --dry-run` from the repo. Each `would remove <dir> (<branch>, <reason>)` line is
a merged worktree. A `skipped <dir> (<branch>): <reason>` line is one gc won't touch yet: merged
but dirty or in use, or a merged PR whose head isn't available locally. A line saying gh failed
means gc couldn't check squash merges, so say so in the report.

Skip the main checkout and the worktree this session is running in. For every other
worktree, collect:

- **Branch.** From the `branch` line. Detached or not under `wt/` is a legacy or foreign
  worktree (often under `.claude/worktrees/`); `wt rm` won't take it, see Remove.
- **Dirty.** `git -C <dir> status --porcelain | wc -l`, split into tracked changes and
  untracked files.
- **Unique commits.** Commits on `wt/<branch>` that aren't on `<branch>`, `origin/<branch>`,
  or `$default`. This is the same check `wt rm` makes:
  `git log --oneline wt/<branch> --not <branch> origin/<branch> $default` (drop refs that
  don't exist).
- **PR.** `gh pr list --head <branch> --state all --json number,state,url,headRefOid,mergedAt`.
  Skip this column if `gh` isn't authenticated, and say so.
- **Last activity.** `git log -1 --format=%cr wt/<branch>` and the directory's mtime.

## 2. Classify

**Merged (remove without asking):** every worktree `wt gc --dry-run` would remove. gc counts
a worktree as merged when it's clean, no process has its working directory inside it, and
either `wt/<branch>` is an ancestor of `$default` with at least one commit made on it, or a
merged PR's `headRefOid` contains `wt/<branch>`.

**Safe to remove:** clean, no unique commits, but no merge found (pushed without a merged
PR, or never used).

**Needs a decision:**

- Dirty in any way. List the changed paths.
- Merged, but gc skipped it because a process is running in it. Name the process.
- Unique commits with no PR, or a PR that's `CLOSED` without merging. List the commits.
- PR `MERGED` but the worktree has commits after `headRefOid`.

**Keep:** PR `OPEN`, or activity within the last 3 days and no PR. Show these so the user
sees the whole picture, but don't offer them for removal unless asked.

## 3. Ask

Before removing a worktree the user picks, warn if a dev server or editor might be using it.
Check with `lsof -t +d <dir> 2>/dev/null | head` (non-recursive, fast) and name any processes
found. gc already checks the merged bucket.

Remove the merged bucket first (see Remove). Then print one compact table per bucket, merged
included so the user sees what went. Columns are worktree dir name, branch, PR link, last
activity, and the reason for the bucket. Then use `AskUserQuestion` with
`multiSelect: true`: one question for safe-to-remove (all listed) and one for
needs-a-decision. With more than 4 in a bucket, offer "all of them", "none", and "let me
list them" instead of one option per worktree.

## 4. Remove

Remove the merged bucket with `wt gc`. It checks each worktree again before removing it, runs
`wt rm --force` only for a verified squash merge, deletes `<branch>` in `main/` after one when
the PR contains it, and prunes the repo's stale screenshot cache folders. Report its lines.

For each selected `wt/` worktree:

```bash
wt rm <branch>            # clean, no unique commits
wt rm --force <branch>    # merged by a PR but in use, or the user chose to drop the work
```

Use `--force` only for a worktree gc found merged by a PR but skipped as in use, or for a
needs-a-decision worktree the user selected knowing what it drops. If `wt rm` refuses anything
else, report its message and move on; don't retry with `--force`.

For a legacy or foreign worktree, use `git -C <root> worktree remove <dir>` (add `--force`
under the same rule), then delete its branch with `git branch -d`, never `-D` unless the
user chose to drop the work.

## 5. Report

A few lines: what was removed, what was kept and why, and anything that failed with the
tool's message. If `.claude/worktrees/` is now empty, mention it can be deleted.

---
name: setup
description: >
  Write or update the .wt file that marks a repo as using the main/ + worktrees/ layout,
  with its display name and GitHub project board. Use when the user invokes /wt:setup,
  when wt new exits 3 because .wt is missing and the user asks to fix it, or after
  wt migrate.
argument-hint: "[name]"
---

Write `<container>/.wt` for the current repo. `wt new` refuses to create worktrees
without it, and the custom T3 Code build reads it for the project name.

**Authorization:** invoking this skill authorizes read-only `git` and `gh` commands,
writing `<container>/.wt` after the user confirms its contents, and setting the compaction
window in `.claude/settings.local.json` of the repo's T3 project folder after a separate yes.
Nothing else: no other edits inside `main/` or any worktree, no git config changes, no T3
changes without a separate yes.

## 1. Find the container

```bash
if [ -e main/.git ]; then        # started in the container
  container=$(pwd -P)
  root=$container/main
else
  common=$(git rev-parse --path-format=absolute --git-common-dir)
  root=$(dirname "$common")      # the main checkout
  container=$(dirname "$root")
fi
```

The repo must already be in the layout: `$root` ends in `/main` and `$container/worktrees`
exists. If it isn't, stop and tell the user to close editors and dev servers for the repo
and exit agent sessions in it, then run `cd $root && wt migrate` and reopen from
`$root/main`.

If git commands in `$root` fail with "must be run in a work tree", check
`git -C $root config core.bare`. A main checkout with `core.bare = true` is broken; report
it with the fix (`git -C $root config core.bare false`) and stop until the user fixes it or
asks you to.

If `$container/.wt` already exists, read it with `git config -f $container/.wt --list` and
treat this run as an update: keep existing values unless the user asks to change them.

## 2. Gather the values

**name.** The argument if given. Otherwise suggest one from the container folder and the
`origin` remote (`git -C $root remote get-url origin`), preferring the name the user would
call the project out loud: `newark-arts` over `web`, `bk-rail` over `app`. Lowercase with
dashes.

**project.** The GitHub project board, as `<owner>/<number>`. Start from the boards the
repo's recent issues are on; the board can belong to a different owner than the repo:

```bash
gh issue list -R "$(cd "$root" && gh repo view --json nameWithOwner -q .nameWithOwner)" --state all \
  --limit 40 --json projectItems -q '[.[].projectItems[].title] | group_by(.) | map("\(length)\t\(.[0])") | .[]'
```

Then find that board's number with `gh project list --owner <owner> --limit 100
--format json`, checking the repo's owner first. One clear board: suggest it. Several, or
none on the issues: list the owner's open boards and ask. No boards, or `gh` fails: leave
`project` out.

## 3. Confirm and write

Show the file you'd write:

```
[wt]
	name = bk-rail
	project = brooklynrail/1
```

Wait for the user to confirm or edit. Then write it with git so the format is exact:

```bash
git config -f "$container/.wt" wt.name "<name>"
git config -f "$container/.wt" wt.project "<owner>/<number>"   # only if there is one
```

Report the path and contents in two lines.

## 4. T3 Code project

The repo's T3 project is rooted at the container or at `main/`. Find it by resolving each
live project's root and comparing it with both:

```bash
sqlite3 -separator $'\t' ~/.t3/userdata/state.sqlite \
  "select project_id, workspace_root, title from projection_projects where deleted_at is null;" |
while IFS=$'\t' read -r id r title; do
  real=$(cd "$r" 2>/dev/null && pwd -P) || continue
  if [ "$real" = "$container" ] || [ "$real" = "$root" ]; then
    printf '%s\t%s\t%s\n' "$id" "$real" "$title"
  fi
done
```

Set `$target`, the folder the next section writes to, to `$container` or `$root`, whichever
matched. With no project, or if `sqlite3` or the database is missing or the query errors, use
`$container`. If both folders have a project, recommend archiving the one at `main/`, because a
repo should have one T3 project, at the container. Two projects break the one screenshot
generator per repo, since `t3_thread_search` searches only the current project. Ask the user
which one they run the coordinator in, and use that one.

T3 Code saves a project's title when the project is added, so an existing project keeps its
old title (often `main`). If its title differs from `name`, offer to rename it. On yes, run
`t3 project rename <workspace root> <name>` if the `t3` CLI is available; otherwise tell the
user to rename it in the project's settings. Never write to `state.sqlite` directly.

## 5. Earlier compaction in the project folder (Claude Code)

When Claude Code is installed or used in this repo, check whether any settings layer already
sets its compaction window. Otherwise skip this section. Older versions of this skill wrote it
in `main/`, so check both folders:

```bash
target=${target:-$container}
for f in ~/.claude/settings.json \
  "$container/.claude/settings.json" "$container/.claude/settings.local.json" \
  "$root/.claude/settings.json" "$root/.claude/settings.local.json"; do
  jq -r --arg f "$f" '.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW // empty | "\($f): \(.)"' "$f" 2>/dev/null
done
```

If one does, report the file and its value and skip this section, since the user chose it.
When `$target` is inside a git repo (`git -C "$target" rev-parse` succeeds), also check that
git ignores the file with `git -C "$target" check-ignore -q .claude/settings.local.json`. The
container usually isn't in one. If git doesn't ignore it, tell the user to add
`.claude/settings.local.json` to the repo's `.gitignore` or their global one and run
`/wt:setup` again, and skip the offer.

Otherwise, offer to set it to `200k`, and recommend yes. Every Claude Code session started in
`$target` then compacts at about 200k tokens instead of the model's full window. That includes
the coordinator, the screenshot generator (the coordinator and /wt:pr start it in the project
folder), and the user's own sessions there. PR threads run in their own worktrees, so they
aren't affected. The coordinator keeps its state in its ledger, so compaction costs it little,
and each call of a long coordinator session sends far less. Other sessions in `$target` keep
only the compaction summary. On yes, merge the key into the existing JSON, keeping every other
key:

```bash
f="$target/.claude/settings.local.json"
mkdir -p "$target/.claude"
[ -s "$f" ] || echo '{}' > "$f"
jq '.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW = "200k"' "$f" > "$f.tmp" && mv "$f.tmp" "$f"
```

If `jq` fails on the existing file, remove `$f.tmp` and show the user the error. Sessions
already running pick up the setting only after a restart.

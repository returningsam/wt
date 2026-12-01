#!/bin/zsh
# SessionStart hook: adds the session's repo to wt gc's registry, and starts wt gc --all in the
# background at most once a day.
# Prints nothing and always exits 0, so it can't add to the session's context or block it.
{
  zmodload zsh/datetime zsh/stat || exit 0
  state=${WT_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/wt}
  wt=${CLAUDE_PLUGIN_ROOT:-${0:a:h:h}}/bin/wt
  fresh() { local -A st; zstat -H st $1 2>/dev/null && (( EPOCHSECONDS - st[mtime] < $2 )) }

  $wt gc --register
  mkdir -p $state || exit 0
  fresh $state/gc.last 86400 && exit 0
  # A lock left over a day belongs to a run that died.
  if ! mkdir $state/gc.lock; then
    fresh $state/gc.lock 86400 && exit 0
    rmdir $state/gc.lock && mkdir $state/gc.lock || exit 0
  fi
  # Another session may have finished a run between the check above and taking the lock.
  if fresh $state/gc.last 86400; then rmdir $state/gc.lock; exit 0; fi
  touch $state/gc.last
  # An app launched from the Dock doesn't get the shell's PATH, so gh would go missing.
  path=($HOME/.local/share/mise/shims /opt/homebrew/bin /usr/local/bin $path)
  (
    trap 'rmdir $state/gc.lock' EXIT
    print -r -- "wt gc --all, $(date)"
    nice -n 10 $wt gc --all
  ) >| $state/gc.log 2>&1 &!
} </dev/null >/dev/null 2>&1
exit 0

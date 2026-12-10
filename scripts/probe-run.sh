#!/usr/bin/env bash
# probe-run.sh — run one probe and write its transcript in the shape the
# evidence rule verifies:
#
#   $ <command, exactly as given>
#   <stdout and stderr, interleaved; a final newline is added if missing>
#   # exit: <code>
#
# Usage: probe-run.sh <transcript-path> -- <command...>
#   One command argument runs through `bash -c`: quote it as one string to use
#   shell syntax (the recorded `$ ` line is that string). More than one
#   argument runs directly, as argv, and the recorded `$ ` line is
#   shell-quoted per word, so replaying it reproduces the run (an earlier
#   version's `$*` join truncated `bash -c '<cmd>'` at its first space and
#   still recorded `# exit: 0`; a bare `set` head once dumped the
#   environment).
#   The transcript is overwritten. probe-run.sh exits with the probe's own exit
#   code, so a failing probe is visible; the transcript is written either way.
#   Name the probe in the receipt frontmatter with the same command string:
#     probes:
#       - name: <short name>
#         run: <command, exactly as given here>
#         transcript: <transcript-path>
# Exit 2: usage error.
# Exit 3: the probe ran but its transcript could not be written to
#   <transcript-path>; the transcript is kept at the path printed on stderr.
set -u
[ "$#" -ge 3 ] && [ "$2" = "--" ] || { echo "usage: probe-run.sh <transcript> -- <command...>" >&2; exit 2; }
out="$1"; shift 2
# Write outside the tree and move into place at the end: a probe that checks
# for a clean worktree must not see its own
# half-written transcript, and an interrupted run leaves no partial file.
tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
# One argument is the `bash -c` string form (recorded verbatim); more run as
# argv with the header shell-quoted per word, so replaying the `$ ` line
# re-parses to the same argv and reproduces the run. A first word that is an
# assignment or a reserved word is single-quoted, because shell meaning
# returns in command position when it is re-parsed bare.
if [ "$#" -eq 1 ]; then
  ( printf '$ %s\n' "$1"; bash -c "$1" 2>&1 ) > "$tmp"
else
  case "$1" in
    [A-Za-z_]*=*|'!'|'{'|'}'|case|do|done|elif|else|esac|fi|for|function|if|in|select|then|time|until|while|'[['|']]'|'(('|'))'|coproc)
      _hdr="'${1//\'/\'\\\'\'}'"
      ;;
    *) printf -v _hdr '%q' "$1" ;;
  esac
  if [ "$#" -gt 1 ]; then
    printf -v _rest '%q ' "${@:2}"
    _hdr="$_hdr ${_rest% }"
  fi
  ( printf '$ %s\n' "$_hdr"; "$@" 2>&1 ) > "$tmp"
fi
rc=$?
# The footer always starts its own line, even after output with no final newline.
{ [ ! -s "$tmp" ] || [ "$(tail -c 1 "$tmp" | od -An -c | tr -d ' ')" = '\n' ] || printf '\n'
  printf '# exit: %d\n' "$rc"; } >> "$tmp" \
  && mkdir -p "$(dirname "$out")" && mv "$tmp" "$out" || {
  trap - EXIT
  echo "probe-run: probe exited $rc but its transcript could not be written to $out; kept at $tmp" >&2
  exit 3
}
echo "probe-run: exit $rc -> $out"
exit "$rc"

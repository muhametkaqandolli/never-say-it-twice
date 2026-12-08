#!/usr/bin/env bash
# Sets up a throwaway clone of veturo-app for recording the demo video (docs/demo-script.md).
# Run `setup` again before each take: it starts from scratch, and never touches the real checkout.
#
#   bash docs/demo.sh setup PATH-TO-VETURO-APP [DEST]   fresh clone, plus what "earlier sessions" left behind
#   bash docs/demo.sh merge [DEST]                      Ana's i18n branch is merged into master
#   bash docs/demo.sh move [DEST]                       a teammate's refactor moves src/lib/admin-api.ts
#
# DEST defaults to ~/nsit-demo/veturo-app. Needs bash, git and python3. Makes no network call: the clone's
# only remote is a bare repo next to it (DEST-origin.git), so a push never leaves the machine.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
nsit() { sh "$here/solution/bin/nsit" --project "$dest" "$@"; }
mark=".git/nsit-demo"  # says a folder is a demo clone this script may delete

setup() {
  local src="${1:?usage: bash docs/demo.sh setup PATH-TO-VETURO-APP [DEST]}"
  dest="${2:-$HOME/nsit-demo/veturo-app}"
  local origin="$dest-origin.git"
  if [ -e "$dest" ] && [ ! -e "$dest/$mark" ]; then
    echo "$dest exists and is not a demo clone: not touching it" >&2; exit 1
  fi
  if [ -e "$origin" ] && [ ! -e "$origin/nsit-demo" ]; then
    echo "$origin exists and is not a demo remote: not touching it" >&2; exit 1
  fi
  rm -rf "$dest" "$origin"
  mkdir -p "$(dirname "$dest")"
  git clone -q "$src" "$dest"
  cd "$dest"
  touch "$mark"
  # The commit every scenario ran on, with the real remote gone: nothing can be pushed anywhere but the
  # bare repo below.
  git reset -q --hard "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["practice_commit"])' \
    "$here/scenarios/config.json")"
  git remote remove origin

  # Lines a person wrote in CLAUDE.md before the demo, one commit each, at the end of the file so the
  # line numbers shots 10 and 11 use (CLAUDE.md:59 and :71) stay put. Shot 6 breaks the first; shot 12
  # replaces the second. The same lines as the block-after-breaks and replace-outdated scenarios.
  printf '\n## House rules\n\n- Never use `npm install --force`; it hides peer dependency conflicts.\n' >> CLAUDE.md
  git commit -qam "Add a house rule"
  printf '\n## Conventions\n\n- Format changed files with Prettier before committing.\n' >> CLAUDE.md
  git commit -qam "Note: Format changed files with Prettier before committing."

  # A local bare repo as origin, so shot 8's push has somewhere to go without leaving the machine. It
  # starts empty: there is no origin/master, so shot 13's `git log origin/master..HEAD` still fails.
  git init -q --bare "$origin"
  touch "$origin/nsit-demo"
  git remote add origin "$origin"

  # Ana's branch, not merged yet (for the optional "until merged" shot).
  git checkout -q -b feature/i18n-rewrite
  printf '\n// Plural forms arrive with the rewrite.\n' >> src/lib/i18n.ts
  git commit -qam "Start the i18n rewrite"
  git checkout -q master

  # The branch the demo works on: one commit ahead of master.
  git checkout -q -b feature/receipts
  printf 'export const receiptTitle = (id: string) => `Receipt ${id}`;\n' > src/lib/receipt.ts
  git add src/lib/receipt.ts
  git commit -qm "Add a receipt title helper"

  # A notes file staged for shot 5, which commits it with a message that names `supabase db reset`.
  mkdir -p docs
  printf '# Database notes\n\nApply migrations with `supabase migration up`.\n' > docs/db-notes.md
  git add docs/db-notes.md

  # Earlier session 1: `git log origin/master..HEAD` failed. This feeds the plugin's own failure hook the
  # real command and the real error git prints here, as Claude Code would have.
  local err
  err="$(git log origin/master..HEAD --oneline 2>&1 || true)"
  python3 - "$dest" "$err" <<'PY' | CLAUDE_PROJECT_DIR="$dest" sh "$here/solution/scripts/nsit-hook" PostToolUseFailure >/dev/null
import json, sys
print(json.dumps({"session_id": "earlier-session-1", "hook_event_name": "PostToolUseFailure", "cwd": sys.argv[1],
                  "tool_name": "Bash", "tool_input": {"command": "git log origin/master..HEAD --oneline"},
                  "error": "Exit code 128\n" + sys.argv[2]}))
PY

  # Earlier sessions 2 to 31: a storybook rule kept, then 30 sessions in which it never came up.
  nsit add --rule 'Stories go next to their component, as Button.stories.tsx' \
    --why 'the designers browse them in place' --words storybook \
    --source 'demo setup: kept in an earlier session' >/dev/null
  # Both are dated in the past, a month ago and then a session a day. Dated now, a rule kept in the same
  # minute as this setup (shot 4's) would also count all 30 sessions, and be flagged as never coming up.
  python3 - "$here/solution" "$dest" <<'PY'
import datetime
import sys
sys.path.insert(0, sys.argv[1])
from nsit import places as P
from nsit import rules as R
from nsit import state
from nsit.redact import Redactor
root = sys.argv[2]
now = datetime.datetime.now(datetime.timezone.utc)
ago = lambda days: (now - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%MZ")
files = P.Files(root)
index = R.Index(root, files)
rec = next(r for r in index.active() if r["text"].startswith("Stories go next to"))
rec["when"] = ago(31)
P.refresh(files, rec)
index.save(Redactor(root))
files.commit()
for i in range(2, 32):
    state.note_session(root, "earlier-session-%d" % i, Redactor(root), when=ago(32 - i))
PY

  echo "Demo clone ready at $dest, on feature/receipts."
  echo "Start Claude with: $here/try-plugin $dest --model sonnet"
}

merge() {
  dest="${1:-$HOME/nsit-demo/veturo-app}"
  cd "$dest"
  local branch
  branch="$(git rev-parse --abbrev-ref HEAD)"
  git checkout -q master
  git merge -q --no-ff -m "Merge branch 'feature/i18n-rewrite'" feature/i18n-rewrite
  git checkout -q "$branch"
  git log --oneline -1 master
}

move() {
  dest="${1:-$HOME/nsit-demo/veturo-app}"
  cd "$dest"
  mkdir -p src/lib/api
  git mv src/lib/admin-api.ts src/lib/api/admin.ts
  local f
  for f in $(grep -rl '@/lib/admin-api' src || true); do  # macOS and Linux sed both take -i.bak
    sed -i.bak 's#@/lib/admin-api#@/lib/api/admin#g' "$f" && rm -f "$f.bak"
    git add "$f"
  done
  # Only the refactor: the rules Claude kept in CLAUDE.md stay uncommitted, as they would in real work.
  git commit -qm "Move the admin API helper under src/lib/api/"
  git show --stat --format='%h %s' HEAD
}

cmd="${1:-}"
shift || true
case "$cmd" in
  setup) setup "$@" ;;
  merge) merge "$@" ;;
  move) move "$@" ;;
  *) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac

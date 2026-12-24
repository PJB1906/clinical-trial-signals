#!/bin/bash
# Prepares a Claude Code cloud session: git identity, database and packages.
# It does nothing on your own laptop.
[ "$CLAUDE_CODE_REMOTE" = "true" ] || exit 0
cd "$CLAUDE_PROJECT_DIR" || exit 1

# Commits belong to the repository owner only, with no other name or signature.
git config user.name "PJB1906"
git config user.email "91221463+PJB1906@users.noreply.github.com"
git config commit.gpgsign false
git config tag.gpgsign false
echo "Commits will be made by: $(git var GIT_AUTHOR_IDENT | cut -d'>' -f1)>"
echo "Committer: $(git var GIT_COMMITTER_IDENT | cut -d'>' -f1)>"

service postgresql start >/dev/null 2>&1
for _ in $(seq 15); do pg_isready -q && break; sleep 1; done
as_admin() { su postgres -c "psql -tAc \"$1\""; }
[ "$(as_admin "SELECT 1 FROM pg_roles WHERE rolname = 'signals'")" = "1" ] ||
  as_admin "CREATE ROLE signals LOGIN PASSWORD 'signals'"
for name in signals signals_test; do
  [ "$(as_admin "SELECT 1 FROM pg_database WHERE datname = '$name'")" = "1" ] ||
    as_admin "CREATE DATABASE $name OWNER signals"
  # pgvector comes from the environment's setup script; it is not needed until step 3.
  su postgres -c "psql -q -d $name -c 'CREATE EXTENSION IF NOT EXISTS vector'" 2>/dev/null ||
    echo "pgvector is missing in $name (see README, setup script)"
done

[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt && echo "Ready. Use .venv/bin/python"
exit 0

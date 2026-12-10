#!/usr/bin/env bash
# Dogfood probe 2: does the documented denylist contract (exit 4, rule+offset, no token echo)
# fire on a content hit among PLANNED records? The registry is SYNTHETIC (three columns the
# seeder reads: name, workdir, enabled) because the live scheduler.db is 19 GB and copying it
# is not a user action. CONTROL run proves the probe repo really participates in discovery,
# so a rc 4 in the treatment run is attributable to the planted content.
set -u
REPO=/home/kara/mfp-probe-dogfood
EV=/home/kara/memory-fabric-plugin/.coding-hermes/evidence/memory-fabric-dogfood-2026-12-10-04-01-38
PY=/home/kara/memory-fabric-plugin/.venv/bin/python
SCRIPT=/home/kara/memory-fabric-plugin/scripts/preload_projects.py
REG=$EV/registry-probe.db

rm -f "$REG"
"$PY" - "$REG" "$REPO" <<'EOF'
import sqlite3, sys
reg, repo = sys.argv[1], sys.argv[2]
con = sqlite3.connect(reg)
con.execute("CREATE TABLE projects (name TEXT PRIMARY KEY, workdir TEXT, enabled INTEGER)")
con.execute("INSERT INTO projects VALUES ('mfp-probe','%s',1)" % repo)
con.commit()
print('synthetic registry rows:', con.execute('SELECT count(*) FROM projects').fetchone()[0])
EOF

SHA=$(git -C "$REPO" rev-parse HEAD)
write_board() {  # $1 = title
  printf '%s\n' "{\"id\":\"GAP-001\",\"title\":\"$1\",\"status\":\"complete\",\"commit_hash\":\"$SHA\",\"updated_at\":\"2026-12-10T05:00:00Z\"}" > "$REPO/.coding-hermes/board/tasks.jsonl"
}

echo "=== CONTROL: clean title ==="
write_board "Add streaming rollup to the importer"
/usr/bin/time -f "wall=%es" "$PY" "$SCRIPT" --dry-run --registry "$REG" --manifest "$EV/manifest-probe-clean.json" > "$EV/probe-clean.out" 2> "$EV/probe-clean.err"
echo "rc=$?"; echo "OUT: $(cat "$EV/probe-clean.out")"; echo "ERR: $(cat "$EV/probe-clean.err")"

echo "=== TREATMENT: secret-shaped title (fake token, not a real credential) ==="
# the literal is CONSTRUCTED so no secret-shaped string is stored in this repo
FAKE="s""k-""PROBEDOGFOOD0000000000000000"
write_board "rotate ${FAKE} in the importer config"
/usr/bin/time -f "wall=%es" "$PY" "$SCRIPT" --dry-run --registry "$REG" --manifest "$EV/manifest-probe-secret.json" > "$EV/probe-secret.out" 2> "$EV/probe-secret.err"
echo "rc=$?"; echo "OUT: $(cat "$EV/probe-secret.out")"; echo "ERR: $(cat "$EV/probe-secret.err")"

echo "=== token echoed anywhere? ==="
grep -c -- "$FAKE" "$EV"/probe-secret.out "$EV"/probe-secret.err "$EV"/manifest-probe-secret.json || true

echo "=== CONTROL manifest: does the probe project appear? ==="
"$PY" - "$EV/manifest-probe-clean.json" <<'EOF'
import json, sys
m = json.load(open(sys.argv[1]))
for p in m['projects']:
    print('project', p['name'], p['namespace'], 'planned', [w['key'] for w in p['planned_writes']])
print('excluded probe:', [e for e in m['excluded'] if 'mfp-probe' in e.get('name', '')])
EOF

echo "=== TREATMENT manifest: denylist findings ==="
"$PY" - "$EV/manifest-probe-secret.json" <<'EOF'
import json, sys
m = json.load(open(sys.argv[1]))
print(json.dumps(m.get('denylist_findings'), indent=1)[:1200])
print('projects:', [p['name'] for p in m['projects']])
print('totals:', m['totals'])
EOF

# Safety: Snapshots, Restore, and Confirm-by-Content

## How protection works

Every write command takes a **gzipped snapshot** of the Things DB before mutating anything.
If the snapshot fails for any reason, the write is aborted — no changes are made.

This is the only safety layer. There is no per-operation undo or replay.

### Inverse-command correction (everyday mistakes)

For most mistakes, issuing the inverse command is faster than restoring the DB:

| Mistake | Fix |
|---------|-----|
| Accidentally completed | `reopen <UUID> --expect-title "..."` |
| Cancelled by mistake | `reopen <UUID> --expect-title "..."` |
| Filed to wrong project | `update <UUID> --expect-title "..." --move-to "Correct Project"` |
| Wrong title | `update <UUID> --expect-title "Old Title" --title "Correct Title"` |
| Trashed by mistake | Manual recovery in Things: Trash → right-click → Recover |

### Break-glass DB restore (corruption or bad batch)

Use the DB snapshot only when inverse commands can't help — e.g., after a bad bulk
operation or DB corruption.

## Backup

```bash
python3 "$SKILL_DIR/bin/things" backup
```

- Creates a consistent gzipped snapshot (`main.sqlite.gz`) using SQLite's online-backup API — **no app quit needed**.
- Saved to `~/.things3-claude/backups/<timestamp>/main.sqlite.gz`.
- Every write auto-triggers a snapshot. `backup` lets you take an explicit one any time.

```bash
python3 "$SKILL_DIR/bin/things" list-backups
```

Snapshots are retained for **at least 7 days, or the 50 most recent** — whichever set is larger.
Run `prune-backups [--keep N]` to prune manually.

## Restore (guided — do NOT skip steps)

```bash
python3 "$SKILL_DIR/bin/things" restore [<timestamp>]
```

This prints step-by-step instructions. The short version:

1. **Turn Things Cloud OFF** in Things → Settings → Things Cloud.
2. **Quit Things** (Cmd+Q).
3. **Decompress and copy** the backup file over `main.sqlite`:
   ```
   gunzip -c '~/.things3-claude/backups/<ts>/main.sqlite.gz' > '/path/to/main.sqlite'
   ```
4. **Reopen Things**. Verify your data.
5. If Things Cloud was ON: re-enable it. When prompted, choose
   **"Keep only the to-dos from this device"** — NOT "Keep to-dos from Things Cloud".
6. If the restore looks wrong: the current DB was backed up to `<db-path>.before-restore`.

**The most common mistake:** reconnecting to Things Cloud and choosing the wrong option,
which silently overwrites your restore with the cloud data.

## Confirm-by-content (`--expect-title`)

Every UUID-targeting write (`update`, `complete`, `cancel`, `reopen`, `trash`) requires:

```
--expect-title "Exact item title"
```

Before mutating, the CLI fetches the item and aborts if:
- The UUID doesn't exist, or
- The stored title doesn't match (compared trimmed, case-insensitive).

The error message prints the actual stored title so you can see the discrepancy:
```
error: Title mismatch: --expect-title 'Buy milk' but item 'abc...' is titled 'Buy groceries'.
Aborting; no changes made.
```

This makes every Claude Code permission prompt legible (the title appears in the command)
and guards against stale or wrong UUIDs.

## ~/.things3-claude/ layout

```
~/.things3-claude/
  backups/
    2026-06-12T14-30-00/
      main.sqlite.gz    ← gzipped DB snapshot
      meta.json         ← timestamp, reason, args, size
  history/
    2026-06-12.jsonl    ← append-only write log (one line per operation)
    2026-06-11.jsonl
```

This directory is never committed to the repo (it contains personal data).

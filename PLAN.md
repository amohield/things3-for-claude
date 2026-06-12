# Implementation Plan: things3-for-claude — safety rework + bug fixes

**Audience:** an agent executing this end-to-end. Work on branch `feat/initial-implementation`.
**Repo root:** the directory containing this file.
**Skill dir (referenced below as `$SKILL`):** `plugins/things3/skills/things3`

This plan does three things:
1. **Replaces the undo system with snapshot-based recovery** (break-glass restore).
2. **Locks the CLI to agentic use** — all safeguards on, always, no modes/flags.
3. **Fixes every known bug** from code review.

---

## Background & philosophy (read first)

- This is a Claude Code Skill + Python CLI that lets Claude read/write a user's Things 3 DB on macOS.
- **Reads** go through the vendored `things.py` against the local SQLite DB (read-only). These are fine and low-risk.
- **Writes** go through AppleScript (`osascript`); the `--checklist` case uses the Things URL scheme + UUID recovery. The write path is **untested** and is where the risk lives.
- The user's DB is small (~3.8 MB), so full snapshots are cheap.

**Safety model (new):**
- The old per-operation undo/replay was lossy and partly broken. **Delete it.**
- Recovery is now: **a gzipped SQLite snapshot taken before every write.** If the snapshot fails, the write is aborted. The snapshot *is* the pre-state.
- "Undo a mistake" in normal use is handled at the *conversation* level — Claude issues the inverse command (e.g. `reopen` to undo `complete`). Snapshot restore is the genuine **break-glass** path for corruption or a bad batch, and remains a guided/manual flow because Things Cloud will otherwise overwrite a naive DB swap.

**Use model (new):**
- The CLI is **agentic-only**. There is no human/interactive mode and no relaxation flag.
- Every safeguard is enforced on every action, unconditionally.

---

## Decisions (already made — implement as written, do not re-litigate)

- **Remove** all undo/journal-replay/`pre_state` code.
- **Snapshot before every mutating write.** Snapshot failure → abort the write with a clear error, no mutation.
- **Snapshots are gzipped.** Retention: keep snapshots from the **last 7 days OR the most recent 50, whichever is larger**; prune the rest. `--keep N` overrides.
- **`--expect-title "<title>"` is REQUIRED** on every UUID-targeting write: `update`, `complete`, `cancel`, `reopen`, `trash`.
  - The CLI fetches the item and **aborts before mutating** if the UUID is unknown or the stored title doesn't match (compare trimmed, case-insensitive). Error prints the stored title so the discrepancy is visible.
  - Rationale: makes the Claude Code permission prompt legible (the title is in the command) *and* guards against stale/wrong UUIDs now that there's no undo.
- **Validate `--list` / `--move-to` names before any mutation** (no silent no-op).
- **Pre-create missing tags** before assigning them.
- **Keep a lightweight append-only history log** (`history.jsonl`) for audit visibility only — no replay.
- **Version:** unify everything to `0.1.0`.

---

## Phase 1 — Write-mechanics bug fixes (`$SKILL/lib/applescript.py`)

**1a. Fix `esc()` for newlines/tabs/returns.** (highest-impact bug; multi-line notes currently break every AppleScript write)
```python
def esc(s: str) -> str:
    return (s.replace("\\", "\\\\").replace('"', '\\"')
             .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))
```

**1b. DRY the date builders.** Factor the duplicated month list + `fromisoformat` out of `as_date_expr` and `as_deadline_expr`:
```python
def _iso_to_as_date(iso: str) -> str:
    d = datetime.date.fromisoformat(iso)  # raises ValueError on bad input
    months = ["January","February","March","April","May","June",
              "July","August","September","October","November","December"]
    return f'date "{months[d.month-1]} {d.day}, {d.year}"'
```
Keep each caller's distinct error message (`--when` vs `--deadline`).

**1c. Validate `--list` / `--move-to` names before mutating.** Replace the silent nested try/on-error in `_move_to_list`. Resolve the name against existing projects then areas (use `reads.projects()` / `reads.areas()`); if no match, raise `ValueError(f"No project or area named {name!r}")` **before** creating/moving anything. (Prevents orphaning a freshly-created to-do in the Inbox.)

**1d. Pre-create missing tags before assigning.** Things' `set tag names` does *not* auto-create tags. Before setting/appending tags, emit AppleScript that creates any missing tag, e.g.:
```
if not (exists tag named "X") then make new tag with properties {name:"X"}
```
*(Confirm the exact `exists tag` / `make new tag` idiom against the live Things dictionary during Phase 5.)*

---

## Phase 2 — UUID recovery for `--checklist` (`$SKILL/lib/writes.py`)

**2a. Replace the fixed `time.sleep(2.0)`** in `_add_todo_via_url_scheme` with a poll: loop up to ~5 s, querying the DB every ~250 ms for the new UUID, return as soon as found; raise the existing "could not recover UUID" error if it times out. Keep the `before = time.time() - 1.0` filter.
- Note: `creationDate` is a Unix epoch (verified against `things.py` — it uses `datetime(creationDate,'unixepoch',...)`), so the `time.time()` comparison is correct.
- Keep the documented identical-titles-within-the-window caveat.

---

## Phase 3 — Replace undo with snapshot recovery

**3a. `$SKILL/lib/backup.py`:**
- Add `snapshot(reason: str, args: dict) -> dict`: online-backup (`mode=ro` source, `src.backup(dst)`) to `backups/<timestamp>/main.sqlite`, **then gzip** it to `main.sqlite.gz` and remove the uncompressed file. Write `meta.json` = `{timestamp, reason, args, source}`. Generalizes the current `create_backup`.
- Add `prune(keep=50, retention_days=7)`: delete snapshot dirs that are **both** older than `retention_days` **and** not among the most recent `keep`. Call at the end of `snapshot()`.
- `create_backup()` stays as the user-facing `backup` command → `snapshot(reason="manual", args={})`.
- Update `restore_instructions()`:
  - Add a `gunzip` step to the printed instructions (snapshots are now `.gz`).
  - Enrich `list_backups()` so each entry surfaces `reason`/`args`, and let `restore <timestamp>` target any snapshot (default = most recent).
  - Keep the guided/manual Cloud-aware flow as-is otherwise — it is correct.

**3b. `$SKILL/lib/writes.py`:**
- Rewrite `_pre_write(op, args)` to call `backup.snapshot(op, args)` and **propagate failure** as `RuntimeError(f"Aborting {op}: pre-write snapshot failed — {err}. No changes made.")`. No bare traceback.
- **Delete** `undo_session()`, `_read_item_state()`, and all `pre_state` capture/usage.
- Each write becomes: `_pre_write(op, args)` → perform AppleScript/URL-scheme → `history.log(op, uuid, args)`.

**3c. Rename `$SKILL/lib/journal.py` → `$SKILL/lib/history.py`:**
- Strip `load_session` and all replay logic.
- Keep an append-only `history.jsonl` (under `~/.things3-claude/sessions/` or rename to `history/` — your call, keep it consistent) with `log(op, uuid, args)` and `list(date=None)`. No `pre_state`.
- Update imports in `writes.py` and `bin/things`.

---

## Phase 4 — Required `--expect-title` verification

**4a. `$SKILL/lib/writes.py`:** add a helper used by all UUID-targeting writes:
```python
def _verify_title(uuid, expect_title):
    item = things.get(uuid, filepath=get_db_path())
    if not item:
        raise ValueError(f"No item found with uuid {uuid!r}.")
    actual = (item.get("title") or "").strip()
    if actual.lower() != expect_title.strip().lower():
        raise ValueError(
            f"Title mismatch: --expect-title {expect_title!r} but item {uuid} is titled {actual!r}. "
            "Aborting; no changes made."
        )
```
Call it at the top of `update`, `complete`, `cancel`, `reopen`, `trash` — **before** `_pre_write`.

**4b. `$SKILL/bin/things`:** add `--expect-title` as a **required** argument to the `update`, `complete`, `cancel`, `reopen`, and `trash` subparsers. (No global mode flag — agentic-only is the only behavior.) Pass it through to the `writes.*` functions.

---

## Phase 5 — CLI surface, manifests, docs

**5a. `$SKILL/bin/things`:**
- Remove `undo-session` and `list-sessions` subcommands.
- Add `history [--date YYYY-MM-DD]` → `history.list(...)`.
- Optional: `prune-backups [--keep N]` → `backup.prune(...)`.
- Keep `backup`, `list-backups`, `restore`. (The long if/elif dispatch is fine — leave its structure.)

**5b. Version:** set `$SKILL/SKILL.md` frontmatter to `0.1.0` (currently `1.0.0`); confirm `plugins/things3/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` already say `0.1.0`.

**5c. Docs:**
- `$SKILL/SKILL.md`:
  - Rewrite the SAFETY RULE around snapshot/restore (drop `undo-session`).
  - Update the command cheat-sheet: remove undo/list-sessions; add `history`; show `--expect-title` as required on the five writes.
  - Add an **agent protocol**: before any write, present a *title · current state · change* table and get conversational approval; always pass `--expect-title`.
- `$SKILL/reference/safety.md`: rewrite around gzipped snapshots + guided restore + confirm-by-content (`--expect-title`). Explain inverse-command correction vs break-glass restore.
- `$SKILL/reference/writes.md`: note the `esc()` escaping behavior and tag pre-creation.
- `README.md`: update safety/usage sections.
- Delete `REVIEW_HANDOFF.md` (obsolete, untracked).

---

## Phase 6 — Tests & live verification (DO NOT SKIP)

**6a. Unit tests (no Things needed)** under `tests/`, runnable with `python3 -m unittest` (or pytest). Assert exact output strings — these would have caught 1a:
- `esc()`: backslash, double-quote, newline, tab, return.
- `as_date_expr()`: `today`, `tomorrow`, `2026-06-15`, `evening`, `anytime`/`someday` (→ None), invalid → `ValueError`.
- `as_deadline_expr()`: valid + invalid.
- `as_list_literal()`.

**6b. Live smoke test on a throwaway item** — confirms the untested AppleScript idioms. Run and report actual output:
```
backup
add-todo --title "claude smoke [DELETE]" --notes $'line1\nline2' --tags newtag1,newtag2 --when tomorrow
get <uuid>                                   # verify notes newlines, tags created, schedule
update <uuid> --expect-title "claude smoke [DELETE]" --move-to "<a real project>"
update <uuid> --expect-title "WRONG TITLE" --notes "x"   # MUST abort, no change
complete <uuid> --expect-title "claude smoke [DELETE]"
reopen   <uuid> --expect-title "claude smoke [DELETE]"
trash    <uuid> --expect-title "claude smoke [DELETE]"
list-backups ; history                       # verify gzipped snapshots + audit log
```
Also verify: a write with `--expect-title` **omitted** fails as a hard argparse error. Fix any AppleScript idiom that doesn't work live (esp. `move … to list "Anytime"/"Someday"`, `schedule … for`, `exists tag`, status enums `open`/`completed`/`canceled`).

---

## Acceptance criteria

- No `undo` / `journal-replay` / `pre_state` code remains anywhere.
- Every write takes a gzipped snapshot first; a forced snapshot failure aborts the write with a clean message and makes no change.
- `--expect-title` is required on `update`/`complete`/`cancel`/`reopen`/`trash`; a mismatch or unknown UUID aborts before mutating; omission is a hard error.
- Multi-line notes round-trip correctly (created note matches input).
- Unknown `--list`/`--move-to` names error before any mutation; new tags get created.
- Snapshot retention prunes to 7 days OR last 50 (whichever larger); files are `.gz`.
- Builder unit tests pass; live smoke test passes end-to-end with output shown.
- All manifests + `SKILL.md` read `0.1.0`; docs describe snapshot/restore + agentic `--expect-title`, not undo.

## Out of scope (do not do)
- No human/interactive mode, no `--human`/`--manual`/`--force`/`--no-backup` flags.
- No consolidation of the `sys.path.insert` bootstrap (cosmetic; leave it).
- No change to the `bin/things` if/elif dispatch structure.

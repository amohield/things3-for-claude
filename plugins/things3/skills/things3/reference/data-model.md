# Things 3 Data Model Reference

## Task (to-do) fields

| Field           | Type     | Notes |
|----------------|----------|-------|
| `uuid`         | string   | Unique ID — use this for all write operations |
| `type`         | string   | `"to-do"`, `"project"`, `"heading"` |
| `title`        | string   | The task name |
| `status`       | string   | `"incomplete"`, `"completed"`, `"canceled"` |
| `notes`        | string   | Free-form notes (markdown supported in Things UI) |
| `start`        | string   | `"Inbox"`, `"Anytime"`, `"Someday"` |
| `start_date`   | string   | ISO date `YYYY-MM-DD` — when scheduled to start |
| `deadline`     | string   | ISO date `YYYY-MM-DD` |
| `stop_date`    | string   | ISO datetime — when completed/canceled |
| `created`      | string   | ISO datetime |
| `modified`     | string   | ISO datetime |
| `tags`         | list     | List of tag name strings (omitted if none) |
| `checklist`    | bool/list| `true` if checklist exists; `list` when fetched via `get <UUID>` |
| `area`         | string   | UUID of parent area (omitted if none) |
| `area_title`   | string   | Title of parent area |
| `project`      | string   | UUID of parent project (omitted if none) |
| `project_title`| string   | Title of parent project |
| `heading`      | string   | UUID of parent heading (omitted if none) |
| `heading_title`| string   | Title of parent heading |
| `today_index`  | int      | Sort order within Today |
| `index`        | int      | Sort order within its list |

## Area fields

| Field   | Type   | Notes |
|---------|--------|-------|
| `uuid`  | string | |
| `type`  | string | `"area"` |
| `title` | string | |
| `tags`  | list   | (omitted if none) |

## Tag fields

| Field      | Type   | Notes |
|-----------|--------|-------|
| `uuid`    | string | |
| `type`    | string | `"tag"` |
| `title`   | string | |
| `shortcut`| string | Keyboard shortcut (if set) |

## Checklist item fields (from `get <UUID>`)

| Field      | Type   | Notes |
|-----------|--------|-------|
| `uuid`    | string | |
| `type`    | string | `"checklist-item"` |
| `title`   | string | |
| `status`  | string | `"incomplete"`, `"completed"`, `"canceled"` |
| `stop_date` | string | When completed |

## `start` vs `start_date`

These are two separate concepts:

- **`start`** (bucket): `"Inbox"` (0), `"Anytime"` (1), `"Someday"` (2)
- **`start_date`** (schedule date): The date the item is scheduled to appear. Items in Anytime with a `start_date` set appear in Upcoming until that date, then move to Today.

The `--when` CLI parameter controls both: `today`/`tomorrow`/date set `start_date`; `someday` moves to the Someday bucket; `anytime` moves to Anytime and clears the schedule.

## `--when` values

| Value       | Effect |
|------------|--------|
| `today`    | Schedules for current date; appears in Today |
| `tomorrow` | Schedules for tomorrow |
| `evening`  | Schedules for today (Evening is a UI concept not settable via AppleScript) |
| `anytime`  | Moves to Anytime bucket, clears schedule date |
| `someday`  | Moves to Someday bucket |
| `YYYY-MM-DD` | Schedules for a specific date |

## Status codes in the DB

The SQLite DB stores status as integers: 0=incomplete, 2=canceled, 3=completed.
The `things.py` library translates these to strings in the JSON output.

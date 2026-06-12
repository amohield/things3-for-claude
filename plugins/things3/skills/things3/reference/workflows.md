# Workflow Playbooks

## Inbox Grooming

Goal: empty the inbox by filing or clarifying each item.

```
1. python3 "$SKILL_DIR/bin/things" inbox
   → Read all items. For each:

2. python3 "$SKILL_DIR/bin/things" get <UUID>
   → Full detail (notes, tags, dates).

3. For each item, determine (via conversation if needed):
   - Is it actionable? (If not: trash or someday)
   - Does the title clearly describe the next action?
   - Which project or area does it belong to?
   - Does it need a due date or scheduled date?
   - Does it need tags?

4. python3 "$SKILL_DIR/bin/things" areas
   python3 "$SKILL_DIR/bin/things" projects
   → Use these to pick existing targets. Create new ones only after confirming with user.

5. python3 "$SKILL_DIR/bin/things" update <UUID> \
     --title "Clearer next action" \
     --notes "Context..." \
     --move-to "Project Name" \
     --when today \
     --add-tags "waiting,@home"

6. Repeat until inbox count reaches 0.
   python3 "$SKILL_DIR/bin/things" counts   # check progress
```

**Tips:**
- For items that need fleshing out, ask the user 1-2 focused questions per item rather than a large batch.
- Prefer moving to an existing project/area over creating new ones.
- Items that are vague and not immediately actionable → someday (not trash).
- Items that are clearly obsolete → trash (confirm first).

---

## Weekly GTD Review

Goal: ensure all projects are moving, schedule the week's work, and choose your focus.

```
1. python3 "$SKILL_DIR/bin/things" counts
   → Frame the landscape. Note inbox > 0, today count, someday backlog.

2. python3 "$SKILL_DIR/bin/things" inbox
   → Process any remaining inbox items first (see Inbox Grooming).

3. python3 "$SKILL_DIR/bin/things" projects
   → Scan all active projects. For each:
     - Does it have a next action? (search todos --project <UUID>)
     - Is it stale (no recent activity)?
     - Should it be on hold (someday) or canceled?

4. python3 "$SKILL_DIR/bin/things" today
   python3 "$SKILL_DIR/bin/things" upcoming
   → Review what's already scheduled. Reschedule or remove items that won't happen.

5. python3 "$SKILL_DIR/bin/things" someday
   → Scan for items to promote to anytime or today this week.

6. For the week ahead, use update with --when to schedule chosen items:
   python3 "$SKILL_DIR/bin/things" update <UUID> --when 2026-06-15

7. Confirm your weekly focus: what are the 1-3 most important outcomes for the week?
   Mark those items with a tag (e.g. "focus") or schedule them for today/tomorrow.
```

---

## Ideas Archive (read-first, compose-to-export)

Goal: drain the Ideas area into an organized markdown archive outside Things.

This workflow is intentionally composed from primitives — no rigid export command.

```
1. python3 "$SKILL_DIR/bin/things" areas
   → Find the UUID for the "Ideas" area.

2. python3 "$SKILL_DIR/bin/things" todos --area <IDEAS_UUID> --status incomplete
   → List all ideas.

3. For each idea, python3 "$SKILL_DIR/bin/things" get <UUID>
   → Full text including notes.

4. Claude writes the organized markdown to a file using the Write tool.
   Suggested structure:
     ~/Documents/ideas-archive-YYYY-MM-DD.md
   with sections by theme, and each idea as a heading + body.

5. Review the draft with the user. Once approved:
   python3 "$SKILL_DIR/bin/things" trash <UUID>   # one at a time, with confirmation

6. Optionally, also get completed ideas from logbook:
   python3 "$SKILL_DIR/bin/things" todos --area <IDEAS_UUID> --status completed
```

**Convention:** Never trash ideas in bulk without per-item user confirmation.

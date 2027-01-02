---
paths:
  - "cogs/admin_commands.py"
  - "utils/datetime_helpers.py"
  - "tests/test_admin_commands.py"
---

# Discord events for discussions

Each discussion gets a Discord scheduled event. The only link between them is a `discussion_id:<id>` line in the event's description, which `_DISC_ID_RE` finds. Keep that line if you change the description, and never touch events without it.

- **Anything that changes or deletes discussions must do the same to their events.** Use `_change_events` and `_remove_events`. Today that's `/discussion_update`, `/discussion_delete`, `/session_delete`, `/club_delete`, and `/session_update` when the book changes.
- Change the events only after the API call succeeds, using the discussion IDs from before it (`_discussion_ids`).
- If Discord refuses or fails, keep the Kluvs change and add a warning to the reply. The bot needs the **Manage Events** permission.
- `/discussion_sync` only creates missing events. It doesn't move or remove any.
- `/session_finish` keeps its discussions and events.
- The bot isn't told about changes made on web or mobile, so those don't reach the events.

Times are stored and sent in UTC. Convert what people type with `parse_scheduled_at(date, time, timezone_name)`.

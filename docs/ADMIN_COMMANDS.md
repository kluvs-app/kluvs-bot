# Admin Commands Guide

All admin commands are **slash commands** (use `/` prefix).

## Permission Model

- **Server commands**: Guild owner only
- **Club/Member/Session/Discussion commands**: Guild owner OR club admin/owner in the target club

Guild owners have unrestricted access to all commands in their server. This allows bootstrapping:
register server → create first club → add members → promote an admin.

## Using an Admin Channel

All club/member/session/discussion commands accept an optional `channel` parameter so they can be
issued from a dedicated `#admin` channel without needing to navigate to the club channel.

```
# From #admin channel, targeting #book-club (id: 123456789)
/member_add user: alice channel: 123456789
/session_update due_date: 2026-06-15 channel: 123456789
/club_delete channel: 123456789
```

Omitting the `channel` parameter targets the current channel as usual.

---

## Server Commands

These are server-wide operations and do **not** support the `channel` parameter.

### `/server_register`

Registers the Discord server with the bot.

**Permission**: Guild owner only  
**Usage**: `/server_register`

### `/server_update`

Updates the server's registered name.

**Permission**: Guild owner only  
**Usage**: `/server_update name: <new_name>`

**Example**: `/server_update name: "My Book Club Server"`

### `/server_delete`

Removes the server's registration. Delete its clubs with `/club_delete` first.

**Permission**: Guild owner only  
**Usage**: `/server_delete`  
**Confirmation**: Requires `y`

---

## Club Commands

### `/club_create`

Creates a new book club. The caller is **automatically assigned as club owner**.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/club_create name: <name> [channel: <channel_id>]`

**Examples**:
```
/club_create name: "Classic Literature"
/club_create name: "Sci-Fi Club" channel: 123456789
```

### `/club_update`

Updates club details. Use `new_channel` to move the club to a different Discord channel.
Use `channel` to target a specific club from another channel (e.g. `#admin`).

**Permission**: Guild owner OR club admin in the target channel  
**At least one of** `name` or `new_channel` required

**Examples**:
```
/club_update name: "Sci-Fi Readers"
/club_update new_channel: 987654321
/club_update name: "Updated" new_channel: 987654321 channel: 123456789
```

### `/club_delete`

Deletes the book club and all its data.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/club_delete [channel: <channel_id>]`  
**Confirmation**: Requires `y`

**Example**: `/club_delete channel: 123456789`

---

## Member Commands

### `/member_add`

Adds a Discord user to a club. If the user already has a member record (from another club),
they are linked to this club without creating a duplicate.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/member_add user: @Username [channel: <channel_id>]`

**Examples**:
```
/member_add user: alice
/member_add user: alice channel: 123456789
```

### `/member_remove`

Removes a member by their ID.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/member_remove member_id: <member_id> [channel: <channel_id>]`  
**Confirmation**: Requires `y`

**Example**: `/member_remove member_id: 42 channel: 123456789`

### `/member_role`

Updates a member's role in the club.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/member_role member_id: <member_id> role: <admin|member> [channel: <channel_id>]`

**Roles**:
- `admin` — Can manage club/members/sessions/discussions
- `member` — Standard membership, read-only access to club commands

**Examples**:
```
/member_role member_id: 42 role: admin
/member_role member_id: 42 role: member channel: 123456789
```

---

## Session Commands

### `/session_create`

Creates a new reading session for the club in the current channel. The club can't already have an active session.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/session_create book: <book, selected from autocomplete> [due_date: <YYYY-MM-DD>]`

**Examples**:
```
/session_create book: "Dune" due_date: 2026-06-30
```

### `/session_update`

Updates the active session. At least one of `due_date` or `book` required.

**Permission**: Guild owner OR club admin in the target channel  

**Parameters**:
- `due_date` — Session due date in YYYY-MM-DD format
- `book` — The new book, selected from autocomplete. Changing the book replaces the session: its discussions and history are deleted, and members marked as reading carry over. The due date carries over unless you give a new one.
- `channel` — Optional target channel ID

**Confirmation**: Changing the book requires clicking **Confirm**

**Examples**:
```
/session_update due_date: 2026-06-15
/session_update book: "Dune" channel: 123456789
/session_update due_date: 2026-06-15 book: "Dune" channel: 123456789
```

### `/session_delete`

Deletes the active reading session.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/session_delete [channel: <channel_id>]`  
**Confirmation**: Requires `y`

**Example**: `/session_delete channel: 123456789`

---

## Discussion Commands

Discussion commands manage discussion topics for reading sessions. Discussions can be synced to Discord events for calendar integration.

### `/discussion_add`

Adds a discussion to the active session and creates a Discord event for it.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/discussion_add title: <title> date: <YYYY-MM-DD> time: <HH:MM> timezone: <time zone> [duration: <hours>] [location: <location>] [channel: <channel_id>]`

**Note**: `timezone` is your own time zone. Search for a city, such as New York

**Examples**:
```
/discussion_add title: "Character Analysis" date: 2026-05-15 time: 18:00 timezone: America/New_York
/discussion_add title: "Plot Summary" date: 2026-05-20 time: 18:00 timezone: America/New_York channel: 123456789
```

### `/discussion_update`

Updates an existing discussion in the active session, and its Discord event.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/discussion_update discussion_id: <discussion> [title: <title>] [date: <YYYY-MM-DD>] [time: <HH:MM>] [timezone: <time zone>] [location: <location>] [channel: <channel_id>]`

**Note**: Use autocomplete to select from available discussions. A new date or time also needs a `timezone`

**Examples**:
```
/discussion_update discussion_id: "Character Analysis — 2026-05-15" title: "Character Deep Dive" date: 2026-05-22 timezone: America/New_York
/discussion_update discussion_id: "Theme Discussion — 2026-05-25" title: "Major Themes" channel: 123456789
```

### `/discussion_delete`

Deletes a discussion from the active session, and its Discord event.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/discussion_delete discussion: <discussion_id> [channel: <channel_id>]`  
**Confirmation**: Requires `y`

**Example**: `/discussion_delete discussion: "Character Analysis — 2026-05-15"`

### `/discussion_sync`

Creates Discord events (calendar entries) for any discussions that don't have one yet.
Automatically syncs discussion date and title to the Discord event.

**Permission**: Guild owner OR club admin in the target channel  
**Usage**: `/discussion_sync [channel: <channel_id>]`

**Example**: `/discussion_sync channel: 123456789`

---

## Utility Commands

### `/version`

Shows the current version of the bot.

**Usage**: `/version`

### `/admin_help`

Shows detailed admin command reference (in-Discord).

**Usage**: `/admin_help`

### `/setup`

First-run wizard: registers the server and creates a book club in one command.

**Permission**: Guild owner only  
**Usage**: `/setup`

---

## Error Reference

| Error | Cause | Solution |
|-------|-------|----------|
| `❌ Only the server owner can use this command` | Non-owner running a server command | Ask the guild owner |
| `You need to be a club admin or owner to do that.` | Insufficient permissions | Ask a club admin or the guild owner |
| `There's no book club in that channel.` | No club linked to the target channel | Create one with `/club_create` |
| `There's no active session in that channel.` | No reading session in progress | Create one with `/session_create` |
| `❌ Role must be 'admin' or 'member'` | Invalid role in `/member_role` | Use `admin` or `member` |
| `⏰ Confirmation timed out` | No response within 30 seconds | Re-run the command |

---

## Bootstrap Workflow

Fresh server setup from an `#admin` channel (channel ID: `123456`):

```
1. /server_register
   ✅ Server registered

2. /club_create name: "My Book Club" channel: 123456
   ✅ Club created — caller assigned as owner

3. /member_add user: alice channel: 123456
   ✅ Alice added

4. /member_role member_id: <alice_id> role: admin channel: 123456
   ✅ Alice is now admin

5. /session_create book: "Dune" due_date: 2026-06-30 (run it in the club's channel)
   ✅ Session created

6. /session_update due_date: 2026-06-15 channel: 123456
   ✅ Due date set

7. /discussion_add title: "Character Analysis" date: 2026-05-15 time: 18:00 timezone: America/New_York channel: 123456
   ✅ Discussion added

8. /discussion_sync channel: 123456
   ✅ Discord events created for discussions
```

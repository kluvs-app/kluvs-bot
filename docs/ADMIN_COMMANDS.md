# Admin Commands Guide

All admin commands are **slash commands**. Type `/` and a command's name to see its options.

In the examples, `<option>` is required and `[option]` is optional. Discord shows optional ones behind "+ more".

## Who can use them

Discord only shows admin commands to people with the **Manage Server** permission. A server can change that for each command in **Server Settings > Integrations**.

The bot then checks:

| Commands | Who can run them |
|---|---|
| Changes to a club, its members, sessions or discussions | Server managers, and the club's owner and admins |
| `/club_create` | Server managers |
| `/link_club` | The club's owner and admins |
| `/setup`, `/server_*`, `/admin_tutorial` | Anyone Discord shows them to |
| `/admin_help` | Server managers, and the owner and admins of the channel's club |

**Server managers** are the server's owner and anyone with the Administrator or Manage Server permission.

A club admin without Manage Server won't see these commands until the server allows it in Integrations.

## Using an admin channel

Most commands work on the club in the current channel. Use their `channel` option to run them from somewhere else, such as an `#admin` channel:

```
/member_add member: @alice channel: #book-club
/session_update due_date: 2026-06-15 channel: #book-club
```

These have no `channel` option:
- `/setup`, `/link_club` and `/session_create` always use the current channel.
- `/server_*` commands apply to the whole server.

## Replies and confirmation

Replies are only shown to the person who ran the command, except for `/setup` and `/version`.

Commands that delete something ask first, with **Confirm** and **Cancel** buttons. So do `/session_finish` and changing a session's book. Nothing changes if you don't answer within 60 seconds.

---

## Getting started

### `/setup`

Registers the server and creates a book club in the current channel. You become the club's owner.

**Usage**: `/setup <club_name>`

### `/admin_tutorial`

Walks through running a book club, one page at a time.

**Usage**: `/admin_tutorial`

### `/admin_help`

Lists the admin commands.

**Usage**: `/admin_help`

### `/version`

Shows the bot's version. Anyone can use it.

**Usage**: `/version`

---

## Server commands

### `/server_register`

Registers the server with Kluvs. `/setup` and `/link_club` do this for you.

**Usage**: `/server_register`

### `/server_update`

Changes the server's registered name.

**Usage**: `/server_update <name>`

### `/server_delete`

Removes the server's registration. Delete its clubs with `/club_delete` first.

**Usage**: `/server_delete`  
**Asks to confirm**: Yes

---

## Club commands

Each channel can have one club.

### `/club_create`

Creates a book club in a channel. You become its owner. The server must already be registered.

**Usage**: `/club_create <name> [channel]`

### `/link_club`

Links a club you created on the Kluvs dashboard to the current channel. Your Discord account must be linked to your Kluvs account, and the club can't already be linked to a channel.

**Usage**: `/link_club <club_id>`

`club_id` is the club's ID from the dashboard.

### `/club_update`

Renames a club or moves it to another channel. Enter at least one of `name` and `new_channel`.

**Usage**: `/club_update [name] [new_channel] [channel]`

`channel` is where the club is now, and `new_channel` is where it's going.

### `/club_delete`

Deletes a club and all its data, along with the Discord events for its active session's discussions.

**Usage**: `/club_delete [channel]`  
**Asks to confirm**: Yes

---

## Member commands

Anyone who can use a club's channel can `/join` it. To limit who joins, limit who can use the channel.

### `/member_add`

Adds someone from the server to a club.

**Usage**: `/member_add <member> [channel]`

### `/member_remove`

Removes someone from a club. They can `/join` again while they have access to its channel. The club's owner can't be removed.

**Usage**: `/member_remove <member> [channel]`  
**Asks to confirm**: Yes

### `/member_role`

Changes someone's role in a club.

**Usage**: `/member_role <member> <role> [channel]`

- `admin` can manage the club, its members, sessions and discussions.
- `member` can take part, but not manage the club.

---

## Session commands

A club has one active session at a time.

### `/session_create`

Starts a reading session for the club in the current channel. Search for the book and pick it from the list.

**Usage**: `/session_create <book> [due_date]`

**Example**: `/session_create book: Dune due_date: 2026-06-30`

### `/session_update`

Changes the active session's due date or book. Enter at least one of them.

**Usage**: `/session_update [due_date] [book] [channel]`  
**Asks to confirm**: When the book changes

Changing the book replaces the session. Its discussions, their Discord events and its history are deleted. Members marked as reading carry over, and so does the due date unless you enter a new one.

### `/session_finish`

Finishes the active session and gives credit to the members marked as reading. Its discussions and their Discord events are kept.

**Usage**: `/session_finish [channel]`  
**Asks to confirm**: Yes

### `/session_delete`

Deletes the active session, its discussions and their Discord events.

**Usage**: `/session_delete [channel]`  
**Asks to confirm**: Yes

---

## Discussion commands

Discussions belong to the active session. Each one gets a Discord event, which needs the bot to have the **Manage Events** permission.

Enter dates as `YYYY-MM-DD` and times in 24-hour format, such as `18:00`. `timezone` is your own time zone: search for a city and pick one from the list.

### `/discussion_add`

Adds a discussion and creates its Discord event.

**Usage**: `/discussion_add <title> <date> <time> <timezone> [duration] [location] [channel]`

- `duration` is in hours. The default is 1.
- `location` is "Discord" unless you enter one.

**Example**: `/discussion_add title: Chapters 1-5 date: 2026-05-15 time: 18:00 timezone: America/New_York`

### `/discussion_update`

Changes a discussion and its Discord event. Pick the discussion from the list and enter at least one change. A new date or time also needs a `timezone`.

**Usage**: `/discussion_update <discussion_id> [title] [date] [time] [timezone] [location] [channel]`

### `/discussion_delete`

Deletes a discussion and its Discord event. Pick the discussion from the list.

**Usage**: `/discussion_delete <discussion_id> [channel]`  
**Asks to confirm**: Yes

### `/discussion_sync`

Creates Discord events for discussions that don't have one. It doesn't change or remove existing events.

**Usage**: `/discussion_sync [default_duration] [channel]`

`default_duration` is how long the new events last, in hours. The default is 1.

---

## Common messages

| Message | What to do |
|---|---|
| "You need to be a club admin or owner to do that." | Ask a server manager, or the club's owner or an admin |
| "There's no book club in that channel." | Check the channel, or create a club with `/setup` or `/club_create` |
| "This channel already has a book club." | Use another channel, or delete the existing club first |
| "There's no active session in that channel." | Start one with `/session_create` |
| "This club already has an active session." | Change it with `/session_update`, or finish it with `/session_finish` |
| "The bot needs the **Manage Events** permission." | Give the bot that permission, then run `/discussion_sync` to create any missing events |

---

## Example: a new server

Run these in the channel where you want the club:

```
1. /setup club_name: My Book Club
2. /member_add member: @alice
3. /member_role member: @alice role: admin
4. /session_create book: Dune due_date: 2026-06-30
5. /discussion_add title: Chapters 1-5 date: 2026-05-15 time: 18:00 timezone: America/New_York
```

Everyone else can use `/join` in the same channel.

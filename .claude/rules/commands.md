---
paths:
  - "cogs/**"
  - "bot.py"
  - "docs/ADMIN_COMMANDS.md"
---

# Slash commands

## Options
- **Make an option required if leaving it out gives a wrong result.** Discord hides optional ones behind "+ more", so people don't see them.
- Discord doesn't tell bots a user's time zone. Ask for it, and never fall back to UTC. `/discussion_add` requires `timezone`, and `/discussion_update` asks for it when the date or time changes.
- Use autocomplete for books, discussions and time zones. People can still type anything, so check the value.
- Book choices hold the ID's type and the ID (`kluvs:42`, `hardcover:7`, `google:abc`). Books that aren't in Kluvs yet go through `import_book` first.

## Replies
- Discord allows 3 seconds for the first reply. Call `interaction.response.defer()` before any API call, then reply with `interaction.followup.send()`.
- Admin replies are only shown to the person who ran the command (`send_ephemeral`).
- Ask with `_confirm` before deleting anything, and name what will be deleted.
- Show times with `to_discord_timestamp`, which each reader sees in their own time zone. Autocomplete labels can't render it, so they use `format_human_readable`.

## Who can do what
- Admin commands have `@app_commands.default_permissions(manage_guild=True)`. Commands that change a club also check `_can_manage_clubs`, which allows server managers and the club's owner and admins.
- **Anyone who can use a club's channel can `/join` it**, whatever the club's `join_policy`. On Discord, channel access is the invitation. This is deliberate.
- A club's owner can't leave it or be removed from it.
- A club has one active session at a time. `/session_create` refuses when there is one.

## When you add or change a command
- Add it to `CASES` in `tests/test_api_contract.py`.
- Update `/usage` or `/admin_help`, `docs/ADMIN_COMMANDS.md` and the README's command list.
- Commands sync when the bot starts. If Discord still shows the old options, reload the app.

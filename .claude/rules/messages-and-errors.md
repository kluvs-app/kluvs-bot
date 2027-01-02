---
paths:
  - "cogs/**"
  - "events/**"
  - "utils/**"
---

# Messages, errors and logging

## Messages
- Short, plain sentences in sentence case, with no emoji or exclamation marks. This matches the mobile app.
- Say what happened, then what to do next: "We can't reach Kluvs right now. Please try again in a few minutes."
- Error messages used by several commands live in `utils/constants.py`, with the FAQ links. FAQ anchors are a contract with `src/content/faq.ts` in `kluvs-frontend`.
- In plain messages, put link addresses in angle brackets, `[Learn more](<https://...>)`, so Discord doesn't add a preview.
- Build embeds with `create_embed()` and its `color_key`.

## Errors
- Let exceptions reach the global handler, or call `handle_command_error(interaction, error, "delete the club")`. Both tell the user what went wrong, log it, and report unexpected errors to Sentry.
- **Never show an exception's text to users.** Add new kinds of error to `_REASONS` in `utils/errors.py`, subclasses before their parents.
- For an unexpected error caught anywhere else, log it and call `report_error(error, **tags)`.

## Logging and Sentry
- Use `logging.getLogger("book_club_bot")`, never `print`. Logs are in `logs/bot.log`.
- Add IDs for context, as in `[guild=%s club=%s]`.
- **Never log message text, names or API responses.** Never put names or message text in Sentry tags.

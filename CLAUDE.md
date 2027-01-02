# CLAUDE.md

## What this repo is

The Kluvs Discord bot: Python and `discord.py`, using slash commands. It has no database of its own. Everything goes through the Kluvs API (Supabase Edge Functions in `kluvs-backend`), whose contract lives in `kluvs-api`.

The bot uses a small part of that API, on purpose. Discuss it before using new endpoints.

## Absolute rules

- **Never run the bot or the tests.** The user runs `make run`, `make test` and `make test-integration`. CI runs the tests on every PR to `develop` or `main`.
- **Never read `.env` files or print secret values.** Refer to settings by name only.
- **Never bump `version.py`.** The release script does it.
- **Never edit `api/openapi.json` by hand.** See `.claude/rules/api-client.md`.
- **Base branch is `develop`.** `main` only receives release merges.

## Commands

```bash
make install     # create .venv and install dependencies
make test        # user-run: all tests
make test-integration  # user-run: commands against a local Supabase from kluvs-backend
make coverage    # user-run: tests with a coverage report
make run         # user-run: starts the bot with ENV=dev
make api-spec    # update the saved API spec from kluvs-api (REF=<sha|branch>, default main)
```

## Repo map

| Path | What's there |
|---|---|
| `main.py`, `bot.py`, `config.py` | Entry point, bot setup and command sync, settings |
| `cogs/` | Commands: `admin_commands.py` (servers, clubs, members, sessions, discussions), `session_commands.py`, `member_commands.py` (`/join`, `/leave`), `general_commands.py` |
| `api/bookclub_api.py` | `BookClubAPI`, the only place that calls the Kluvs API, and its exceptions |
| `api/openapi.json` | Saved copy of the `kluvs-api` spec |
| `events/message_handler.py` | Mentions, and welcome messages for new servers and members |
| `utils/` | `errors.py` (what users see when something fails), `monitoring.py` (Sentry), `constants.py` (shared messages, FAQ links, colors), `datetime_helpers.py`, `embeds.py`, `schedulers.py`, `tutorial.py` (tutorial pages and their buttons) |
| `tests/` | `unittest` tests, including `test_api_contract.py`. `integration/` runs the commands against a local backend |
| `tools/` | Release script and changelog |
| `docs/` | `ADMIN_COMMANDS.md`, `TESTING.md`, `RELEASE_PROCESS.md` |

Details for each area are in `.claude/rules/`. They load when you work on matching files.

## Settings

| Name | Notes |
|---|---|
| `TOKEN`, `SUPABASE_URL`, `SUPABASE_KEY` | Production |
| `DEV_TOKEN`, `DEV_SUPABASE_URL`, `DEV_SUPABASE_KEY` | Used instead of the three above when `ENV=dev` |
| `TEST_GUILD_ID` | With `ENV=dev`, commands sync to this server only, and right away |
| `BUG_WEBHOOK_URL`, `FEEDBACK_WEBHOOK_URL` | Where `/bug` and `/feedback` post. Each fails without its own |
| `BUG_CHANNEL_URL`, `FEEDBACK_CHANNEL_URL` | Optional. Add a button to the channel in the reply |
| `SENTRY_DSN` | Optional. Errors are only reported when it's set |

**Both Supabase keys must be the service role key.** That's how the backend recognizes the bot. With any other key, commands fail with 401 "Authentication required".

Errors from `ENV=dev` show up as `development` in Sentry. Everything else is `production`.

## Releasing

The user runs `./tools/release-process.sh <version>` (see `docs/RELEASE_PROCESS.md`). The tag creates the GitHub Release but doesn't deploy it: the user deploys to Sparkedhost by hand.

Release the backend first when the bot needs a new or changed API operation.

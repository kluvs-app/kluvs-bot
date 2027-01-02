# CLAUDE.md - Kluvs Discord Bot

## Quick Start

**Core files:**
- `bot.py::BookClubBot` — Main bot
- `cogs/` — Commands (general, session, admin)
- `api/bookclub_api.py` — Supabase API client
- `config.py::BotConfig` — Configuration
- `tests/` — Unit tests

**Commands:**
```bash
make test          # Run tests
make coverage      # Coverage report
make run           # Run bot
make api-spec      # Update the saved API spec from kluvs-api
```

**Environment Variables (for development):**
```
ENV=dev
TEST_GUILD_ID=test_guild_snowflake_id
DEV_TOKEN=your_discord_bot_token
DEV_SUPABASE_URL=http://localhost:54321
DEV_SUPABASE_KEY=your_supabase_anon_key
KEY_OPEN_AI=your_openai_api_key
GOOGLE_BOOKS_API_KEY=your_google_books_api_key
SENTRY_DSN=your_sentry_dsn  # Optional: errors are only reported when set
```

**Environment Variables (for production):**
```
TOKEN=your_discord_bot_token
SUPABASE_URL=your_supabase_url
SUPABASE_KEY=your_supabase_anon_key
KEY_OPEN_AI=your_openai_api_key
GOOGLE_BOOKS_API_KEY=your_google_books_api_key
SENTRY_DSN=your_sentry_dsn  # Optional: errors are only reported when set
```

## Architecture

**Cog pattern:** Slash commands organized by functional area:
- `general_commands.py` — Help, usage, support, donate, feedback, vote, version
- `session_commands.py` — Reading sessions (view details, due dates, discussions)
- `member_commands.py` — Join/leave book clubs
- `admin_commands.py` — Server/club/member/session/discussion management (slash commands)

**Service layer:** `OpenAIService` (GPT summaries and chat), `BookClubAPI` (REST client)

**API client:** Custom exceptions, retry logic, guild-aware ops, book search autocomplete

**Database (Supabase):** Servers, Clubs, Members, Sessions, Books, Discussions with Discord event sync

## Project Structure

```
kluvs-bot/
├── api/              # Supabase API client
├── cogs/             # Commands (general, session, member, admin)
├── events/           # Message handlers
├── services/         # OpenAI integration
├── tests/            # Unit tests
├── utils/            # Utilities
├── bot.py            # Main bot
├── config.py         # Config
└── main.py           # Entry point
```

## Code Patterns

**Error handling:** Custom exceptions from `api.bookclub_api` (APIError, ResourceNotFoundError). Let them reach the global handler, or call `utils.errors.handle_command_error(interaction, error, "delete the club")`: both tell the user what went wrong and log it. Never show an exception's text to users

**API contract:** `api/openapi.json` is a saved copy of the spec in `kluvs-api`. Never edit it by hand. `tests/test_api_contract.py` runs the commands against it, so add new commands to its `CASES`

**Messages:** Short, plain sentences in sentence case. No emoji or exclamation marks. Say what happened, then what to do next, as in `utils/errors.py`

**Embeds:** Use `utils.embeds.create_embed()` with colors from `utils.constants.COLORS`, include user context in messages

**Slash commands:** Use `@bot.tree.command()` decorator, support autocomplete for book search and discussion selection

**Async:** All commands/interactions are async; use `AsyncMock` in tests for async methods. Most `BookClubAPI` methods are synchronous, so call them with `await asyncio.to_thread(bot.api.get_club, ...)`; a direct call freezes the whole bot

**Logging:** `logging.getLogger("book_club_bot")`, never `print`. Daily rotating logs in `logs/bot.log` with context (guild_id, user_id, member_id). Never log message text, names, or API responses

**Sentry:** `utils.monitoring.report_error(error, **tags)` for unexpected errors that are caught outside `handle_command_error`

## Testing

```bash
python tests/run_tests.py              # Run all
coverage run --source=. tests/run_tests.py && coverage report  # With coverage
python -m unittest tests.test_bookclub_api  # Specific module
```

## When Working Here

1. **Always run tests** before changes
2. **Add tests** for new features
3. **Follow existing patterns** (cogs, services, API structure)
4. **Use user-friendly messages** from constants
5. **Log with context** (guild_id, user_id)
6. **Update CLAUDE.md** for architecture changes

## Releasing

`./tools/release-process.sh <version>`, run by the user (see `docs/RELEASE_PROCESS.md`). Never bump `version.py` in a PR

## External Services

- **Discord API** — Bot interface
- **Supabase** — PostgreSQL + Edge Functions
- **OpenAI GPT-3.5** — Summaries & chat

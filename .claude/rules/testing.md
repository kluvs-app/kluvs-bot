---
paths:
  - "tests/**"
  - ".github/workflows/run-tests.yml"
  - "requirements.txt"
  - ".coveragerc"
  - "Makefile"
---

# Testing & CI

- The user runs the tests locally. To check a change yourself, push it and read `gh pr checks <pr>`.
- CI (`run-tests.yml`) runs on PRs to `develop` and `main`, on the Python version in `.python-version`. Production runs the same one.
- Codecov also checks the coverage of the lines a PR changes.
- Tests use `unittest`. Use `IsolatedAsyncioTestCase` and `AsyncMock` for commands.

## Writing tests
- **Every command needs an entry in `CASES` in `test_api_contract.py`**, or in `SKIPPED` if there's nothing of its own to check. This test catches requests the API would reject, calls that freeze the bot, and missing timeouts. Tests with a mocked API can't.
- In `test_admin_commands.py`, start from `_make_bot`, `_make_interaction`, `_club_with_admin`, `_make_event` and `_auto_confirm`.
- Check what the user reads, not only that something was sent.
- Cover the failures too: no club in the channel, no active session, not an admin, and the API failing.

The full guide is `docs/TESTING.md`.

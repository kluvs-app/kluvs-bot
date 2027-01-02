---
paths:
  - "api/**"
  - "cogs/**"
  - "events/**"
  - "tests/test_api_contract.py"
  - "tests/test_bookclub_api.py"
  - ".github/workflows/regenerate-api-spec.yml"
---

# Kluvs API

## Calling it
- All calls go through `BookClubAPI`. Commands never call the API any other way.
- **Most methods are synchronous. Call them with `await asyncio.to_thread(bot.api.get_club, ...)`.** A direct call freezes the whole bot until the API answers. `search_books` and `import_book` are already async.
- Every request passes `timeout=REQUEST_TIMEOUT`. There are no retries.
- Failures raise an exception from `bookclub_api.py`: `ResourceNotFoundError`, `ValidationError`, `AuthenticationError`, `ServiceUnavailableError`, or `APIError` for the rest.

## The contract
- `api/openapi.json` is a saved copy of the spec in `kluvs-api`. The **Regenerate API Spec** workflow opens a PR when the spec changes. Never edit the file by hand, and never commit to `chore/regenerate-api-spec`: stack a fix PR on it instead.
- There are no generated types. `tests/test_api_contract.py` runs the real commands and checks their requests, and the sample replies, against the spec.
- If the spec is wrong, fix it in `kluvs-api`.

## Members
People on Discord may also use the web or mobile app, with one member record for all of them. The bot must not damage it:
- **Leaving or being removed from a club** sends `remove_from_club`. Never delete the member.
- **Joining** with an existing member sends only `add_to_club`, so their name stays as it is.
- **Never send a `handle`.** The API generates one, and Discord usernames aren't always valid handles.
- The API replaces `platform_metadata` as a whole. Read it and merge before writing.

## Clubs and servers
- Creating a club sends `owner_member_id`, not `members`.
- Registering a server twice is an error. Use `_ensure_server_registered`.

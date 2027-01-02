"""
Checks the bot against the saved API spec (api/openapi.json, updated with `make api-spec`).

Runs the real commands with a fake API that checks every request, and its own replies, against the spec.
"""
import json
import threading
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import requests
from discord.ext import commands

from api.bookclub_api import BookClubAPI
from cogs.admin_commands import book_autocomplete, setup_admin_commands
from cogs.member_commands import setup_member_commands
from cogs.session_commands import setup_session_commands

SPEC = json.loads((Path(__file__).parent.parent / "api" / "openapi.json").read_text(encoding="utf-8"))
TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def _resolve(node):
    while "$ref" in node:
        target = SPEC
        for key in node["$ref"].split("/")[1:]:
            target = target[key]
        node = target
    return node


def _flatten(schema):
    """Merges allOf parts into one schema."""
    schema = _resolve(schema)
    if "allOf" not in schema:
        return schema
    parts = [_flatten(part) for part in schema["allOf"]] + [schema]
    return {
        "type": "object",
        "nullable": schema.get("nullable", False),
        "properties": {k: v for part in parts for k, v in part.get("properties", {}).items()},
        "required": [k for part in parts for k in part.get("required", [])],
    }


def find_problems(schema, value, where):
    """Lists the ways `value` breaks the schema, including fields the schema doesn't have."""
    schema = _flatten(schema)
    if value is None:
        return [] if schema.get("nullable") else [f"{where} can't be null"]
    options = schema.get("oneOf") or schema.get("anyOf")
    if options:
        results = [find_problems(option, value, where) for option in options]
        return min(results, key=len)
    expected = schema.get("type")
    if expected and (not isinstance(value, TYPES[expected]) or (expected == "integer" and isinstance(value, bool))):
        return [f"{where} should be {expected}, not {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{where} can't be {value!r}"]
    if isinstance(value, list):
        return [p for i, item in enumerate(value) for p in find_problems(schema["items"], item, f"{where}[{i}]")]
    if isinstance(value, dict) and "properties" in schema:
        properties = schema["properties"]
        problems = [f"{where}.{k} is missing" for k in schema.get("required", []) if k not in value]
        problems += [f"{where}.{k} isn't in the spec" for k in value if k not in properties]
        for key in value.keys() & properties.keys():
            problems += find_problems(properties[key], value[key], f"{where}.{key}")
        return problems
    return []


NOW = "2026-06-01T18:00:00+00:00"
BOOK = {"id": 42, "title": "Dune", "author": "Frank Herbert", "external_google_id": "gid-1", "year": 1965}
DISCUSSION = {"id": "disc-1", "session_id": "sess-1", "title": "Part 1", "scheduled_at": NOW, "location": "Discord"}
SESSION = {
    "id": "sess-1", "club_id": "club-1", "book": BOOK, "due_date": "2026-06-30", "status": "active",
    "started_at": NOW, "ended_at": None, "discussions": [DISCUSSION],
    "members": [{"member_id": 1, "member_name": "Reader", "is_reading": True, "joined_at": NOW}],
}
CLUB_SUMMARY = {"id": "club-1", "name": "Test Club", "discord_channel": "999", "join_policy": "PRIVATE"}
CLUB = {
    **CLUB_SUMMARY, "server_id": "888", "founded_date": None, "invite_token": None,
    "active_session": SESSION, "past_sessions": [],
    "members": [{
        "id": 1, "name": "Reader", "role": "owner", "joined_at": NOW, "books_read": 0,
        "handle": "reader", "avatar_path": None, "created_at": NOW, "clubs": ["club-1"],
    }],
}
MEMBER_BASE = {
    "id": 1, "name": "Reader", "books_read": 0, "handle": "reader", "avatar_path": None,
    "user_id": None, "discord_id": "111", "platform_metadata": {}, "created_at": NOW,
}
SERVER = {"id": "888", "name": "Test Server"}
OK = {"success": True, "message": "Done"}
SEARCH_RESULT = {
    "source": "hardcover", "book_id": None, "hardcover_book_id": 7, "google_volume_id": None, "title": "Dune",
    "subtitle": None, "authors": ["Frank Herbert"], "release_year": 1965, "pages": None, "cover_url": None,
}
BOOK_DETAIL = {
    "book": BOOK, "authors": [], "genres": [], "default_edition": None,
    "default_editions": {"physical": None, "audio": None, "ebook": None}, "editions_count": 0, "hardcover_url": None,
}


def _member(*club_ids, role="owner"):
    clubs = [{**CLUB_SUMMARY, "id": club_id, "role": role, "joined_at": NOW} for club_id in club_ids]
    return {**MEMBER_BASE, "clubs": clubs, "shame_clubs": []}


REPLIES = {
    "GET /server": {**SERVER, "clubs": []},
    "POST /server": {**OK, "server": SERVER},
    "PUT /server": {**OK, "server": SERVER},
    "DELETE /server": OK,
    "GET /club": CLUB,
    "POST /club": {**OK, "club": CLUB_SUMMARY},
    "PUT /club": {**OK, "club": CLUB_SUMMARY, "club_updated": True, "shame_list_updated": False},
    "DELETE /club": OK,
    "GET /member": _member("club-1"),
    "POST /member": {**OK, "member": {**MEMBER_BASE, "clubs": ["club-1"]}},
    "PUT /member": {**OK, "member": MEMBER_BASE},
    "GET /session": SESSION,
    "POST /session": {**OK, "session": SESSION},
    "PUT /session": {**OK, "members_credited": 1},
    "DELETE /session": OK,
    "GET /book-search": {"results": [SEARCH_RESULT], "next_cursor": None},
    "POST /book-import": BOOK_DETAIL,
    "POST /discussion": DISCUSSION,
    "PUT /discussion": DISCUSSION,
    "DELETE /discussion": None,
}


class FakeAPI:
    """Stands in for `requests`. A reply of None for a GET means the API answers 404."""

    def __init__(self, replies):
        self.replies = {**REPLIES, **replies}
        self.calls = []
        self.problems = []

    def request(self, method, url, params=None, json=None, **kwargs):
        path = url.split("/functions/v1")[1]
        call = f"{method.upper()} {path}"
        self.calls.append(call)
        if threading.current_thread() is threading.main_thread():
            self.problems.append(f"{call} blocks the bot. Call it with asyncio.to_thread")
        if not kwargs.get("timeout"):
            self.problems.append(f"{call} has no timeout")
        operation = SPEC["paths"].get(path, {}).get(method)
        if not operation:
            raise AssertionError(f"{call} isn't in the spec")
        self._check_request(call, operation, params or {}, json)
        return self._reply(call, operation)

    def _check_request(self, call, operation, params, body):
        known = {p["name"]: p for p in map(_resolve, operation.get("parameters", [])) if p["in"] == "query"}
        self.problems += [f"{call}?{name} isn't in the spec" for name in params if name not in known]
        self.problems += [f"{call}?{n} is missing" for n, p in known.items() if p.get("required") and n not in params]
        if "requestBody" in operation:
            schema = _resolve(operation["requestBody"])["content"]["application/json"]["schema"]
            self.problems += find_problems(schema, body, call)
        elif body is not None:
            self.problems.append(f"{call} doesn't take a body")

    def _reply(self, call, operation):
        response = requests.Response()
        body = self.replies[call]
        if body is None and call.startswith("GET"):
            response.status_code = 404
            return response
        status = next(code for code in operation["responses"] if code.startswith("2"))
        response.status_code = int(status)
        if body is not None:
            schema = _resolve(operation["responses"][status])["content"]["application/json"]["schema"]
            self.problems += find_problems(schema, body, f"{call} reply")
            response._content = json.dumps(body).encode()
        return response


def _make_user(user_id=111):
    user = MagicMock(id=user_id, display_name="Reader")
    user.name = "reader"
    user.guild_permissions.administrator = user.guild_permissions.manage_guild = False
    return user


def _make_interaction(is_server_owner=True):
    interaction = MagicMock(guild_id=888, channel_id=999, user=_make_user())
    interaction.channel.id = 999
    interaction.guild.id = 888
    interaction.guild.name = "Test Server"
    interaction.guild.owner = interaction.user if is_server_owner else _make_user(222)
    interaction.guild.create_scheduled_event = AsyncMock()
    interaction.guild.fetch_scheduled_events = AsyncMock(return_value=[])
    interaction.response = AsyncMock()
    interaction.followup = AsyncMock()
    return interaction


NO_CLUB = {"GET /club": None}
NO_MEMBER = {"GET /member": None}
NO_SESSION = {"GET /club": {**CLUB, "active_session": None}}
ADDED_TO_CLUB = {"PUT /member": {"success": True, "member_id": 1, "club_id": "club-1"}}

# Command, arguments, replies that differ from REPLIES, and the last call it should make
CASES = [
    ("setup", {"club_name": "New"}, {**NO_CLUB, **NO_MEMBER, "GET /server": None}, "POST /club"),
    ("setup", {"club_name": "New"}, {**NO_CLUB, "GET /server": None}, "POST /club"),
    ("server_register", {}, {"GET /server": None}, "POST /server"),
    ("server_update", {"name": "New"}, {}, "PUT /server"),
    ("server_delete", {}, {}, "DELETE /server"),
    ("club_create", {"name": "New"}, {**NO_CLUB, **NO_MEMBER}, "POST /club"),
    ("club_update", {"name": "New"}, {}, "PUT /club"),
    ("club_delete", {}, {}, "DELETE /club"),
    ("link_club", {"club_id": "club-1"}, {"GET /club": {**CLUB, "discord_channel": None}}, "PUT /club"),
    ("member_add", {"member": _make_user(333)}, NO_MEMBER, "POST /member"),
    ("member_add", {"member": _make_user(333)}, {"GET /member": _member("club-2"), **ADDED_TO_CLUB}, "PUT /member"),
    ("member_remove", {"member": _make_user(333)}, {"GET /member": _member("club-1", role="member")}, "PUT /member"),
    ("member_role", {"member": _make_user(333), "role": "admin"}, {}, "PUT /member"),
    ("session_create", {"book": "kluvs:42", "due_date": "2026-06-30"}, NO_SESSION, "POST /session"),
    ("session_create", {"book": "kluvs:42"}, NO_SESSION, "POST /session"),
    ("session_create", {"book": "hardcover:7", "due_date": "2026-06-30"}, NO_SESSION, "POST /session"),
    ("session_create", {"book": "google:gid-1", "due_date": "2026-06-30"}, NO_SESSION, "POST /session"),
    ("session_update", {"due_date": "2026-07-30"}, {}, "PUT /session"),
    ("session_update", {"book": "kluvs:43"}, {}, "POST /session"),
    ("session_delete", {}, {}, "DELETE /session"),
    ("session_finish", {}, {}, "PUT /session"),
    ("discussion_add", {"title": "Part 2", "date": "2026-06-15", "time": "18:00", "timezone": "America/New_York"}, {}, "POST /discussion"),
    ("discussion_update", {"discussion_id": "disc-1", "time": "19:00", "timezone": "America/New_York"}, {}, "PUT /discussion"),
    ("discussion_delete", {"discussion_id": "disc-1"}, {}, "DELETE /discussion"),
    ("discussion_sync", {}, {}, "GET /session"),
    ("join", {}, NO_MEMBER, "POST /member"),
    ("join", {}, {"GET /member": _member("club-2"), **ADDED_TO_CLUB}, "PUT /member"),
    ("leave", {}, {"GET /member": _member("club-1", role="member")}, "PUT /member"),
    ("session", {}, {}, "GET /club"),
    ("book", {}, {}, "GET /club"),
    ("due_date", {}, {}, "GET /club"),
    ("discussions", {}, {}, "GET /club"),
]
# Commands with nothing of their own to check
SKIPPED = {"version", "admin_help"}


async def _confirm(view):
    view.confirmed = True


@patch.object(discord.ui.View, "wait", _confirm)
class TestAPIContract(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
        self.bot.api = BookClubAPI("http://test", "key")
        setup_admin_commands(self.bot)
        setup_member_commands(self.bot)
        setup_session_commands(self.bot)

    async def _run(self, name, arguments, replies, interaction=None):
        api = FakeAPI(replies)
        with patch("requests.api.request", api.request):
            await self.bot.tree.get_command(name).callback(interaction or _make_interaction(), **arguments)
        return api

    async def test_commands_follow_the_spec(self):
        for name, arguments, replies, last_call in CASES:
            with self.subTest(command=name, last_call=last_call):
                api = await self._run(name, arguments, replies)
                self.assertEqual(api.problems, [])
                self.assertEqual(api.calls[-1], last_call)

    async def test_book_search_follows_the_spec(self):
        api = FakeAPI({})
        interaction = _make_interaction()
        interaction.client = self.bot
        with patch("requests.api.request", api.request):
            choices = await book_autocomplete(interaction, "dune")
        self.assertEqual(api.problems, [])
        self.assertEqual([(c.name, c.value) for c in choices], [("Dune — Frank Herbert", "hardcover:7")])

    async def test_club_admin_without_server_permissions(self):
        """A club admin is recognized from what the API returns"""
        api = await self._run("club_update", {"name": "New"}, {}, _make_interaction(is_server_owner=False))
        self.assertEqual(api.calls[-1], "PUT /club")

    def test_every_command_is_covered(self):
        names = {command.name for command in self.bot.tree.get_commands()}
        self.assertEqual(names, {case[0] for case in CASES} | SKIPPED)


if __name__ == "__main__":
    unittest.main()

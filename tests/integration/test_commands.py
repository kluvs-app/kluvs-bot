"""
Runs the real commands against a local Kluvs backend. Only Discord is faked.

Needs Supabase running locally from kluvs-backend, with its seed data. Run with `make test-integration`.
`make test` doesn't find these tests, because this folder has no __init__.py.

Each test makes its own server, channel and people, and removes them at the end. The only seed data
used is two books.
"""
import asyncio
import os
import random
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlparse

import discord
import requests
from discord.ext import commands

from api.bookclub_api import BookClubAPI, ResourceNotFoundError
from cogs.admin_commands import setup_admin_commands
from cogs.member_commands import setup_member_commands
from cogs.session_commands import setup_session_commands
from tests.discord_fakes import confirm, make_interaction, make_user
from utils.errors import handle_command_error

# Every local Supabase uses these same public keys, so they aren't secrets
LOCAL_SERVICE_ROLE_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImV4cCI6"
    "MTk4MzgxMjk5Nn0.EGIM96RAZx35lJzdJsyH-qQwv8Hdp7fsn3W0YpN81IU"
)
LOCAL_ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5"
    "OTZ9.CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0"
)
URL = os.getenv("TEST_SUPABASE_URL") or "http://127.0.0.1:54321"
KEY = os.getenv("TEST_SUPABASE_KEY") or LOCAL_SERVICE_ROLE_KEY

# IDs of two books in kluvs-backend's supabase/seed.sql
BOOK_ID, OTHER_BOOK_ID = 4, 5


def setUpModule():
    # These tests write and delete data, so they must never reach a shared environment
    if urlparse(URL).hostname not in ("127.0.0.1", "localhost"):
        raise RuntimeError("TEST_SUPABASE_URL must be a local Supabase.")
    try:
        status = requests.get(f"{URL}/functions/v1/club", timeout=30).status_code
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Nothing answers at {URL}. Run `supabase start` in kluvs-backend first.") from e
    # Supabase can be up without its Edge Functions. When they're up, this request gets a 401
    if status >= 500:
        raise RuntimeError(f"The Edge Functions aren't running ({status}). Run `deno task serve` in kluvs-backend.")


def _new_id():
    return random.randrange(10**17, 10**18)


class FakeEvents:
    """The scheduled events of a Discord server."""

    def __init__(self):
        self.all = []

    async def fetch(self):
        return list(self.all)

    async def create(self, **details):
        event = SimpleNamespace(**details)

        async def edit(**changes):
            vars(event).update(changes)

        async def delete():
            self.all.remove(event)

        event.edit, event.delete = edit, delete
        self.all.append(event)


class TestCommands(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.api = BookClubAPI(URL, KEY)
        self.bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
        self.bot.api = self.api
        setup_admin_commands(self.bot)
        setup_member_commands(self.bot)
        setup_session_commands(self.bot)

        self.guild_id, self.channel_id = _new_id(), _new_id()
        self.events = FakeEvents()
        self.owner = make_user(_new_id(), "Test Owner")
        self.reader = make_user(_new_id(), "Test Reader")
        self.addCleanup(self._remove_data)

        always_confirm = patch.object(discord.ui.View, "wait", confirm)
        always_confirm.start()
        self.addCleanup(always_confirm.stop)

    async def asyncSetUp(self):
        # Debug mode warns about slow calls, and the checks below call the API directly
        asyncio.get_running_loop().set_debug(False)

    def _remove_data(self):
        try:
            for club in self.api.get_server_clubs(str(self.guild_id)):
                self.api.delete_club(club["id"], str(self.guild_id))
            self.api.delete_server(str(self.guild_id))
        except ResourceNotFoundError:
            pass  # The test didn't register the server, or already deleted it
        for user in (self.owner, self.reader):
            member = self._member(user)
            if member:
                # The bot never deletes members, so its API client has no method for it
                requests.delete(
                    f"{self.api.functions_url}/member", headers=self.api.headers,
                    params={"id": member["id"]}, timeout=30,
                ).raise_for_status()

    async def _run(self, name, user=None, /, **arguments):
        """Runs a command, as the server's owner unless told otherwise. Returns the last reply's text."""
        user = user or self.owner
        interaction = make_interaction(user is self.owner, user, self.guild_id, self.channel_id)
        interaction.guild.create_scheduled_event = self.events.create
        interaction.guild.fetch_scheduled_events = self.events.fetch
        try:
            await self.bot.tree.get_command(name).callback(interaction, **arguments)
        except Exception as e:
            await handle_command_error(interaction, e)  # As bot.py does

        reply = interaction.followup.send.call_args or interaction.response.send_message.call_args
        embed = reply.kwargs.get("embed")
        if not embed:
            return reply.args[0]
        fields = [text for field in embed.fields for text in (field.name, field.value)]
        return "\n".join(filter(None, [embed.title, embed.description, *fields]))

    def _club(self):
        return self.api.find_club_in_channel(str(self.channel_id), str(self.guild_id))

    def _member(self, user):
        return self.api.get_member_by_discord_id(str(user.id))

    def _role(self, user):
        """The user's role in the channel's club, or None if they aren't in it."""
        club_id = self._club()["id"]
        return next((club["role"] for club in self._member(user)["clubs"] if club["id"] == club_id), None)

    async def test_setup_and_delete(self):
        self.assertIn("Your book club is ready", await self._run("setup", club_name="Test Club"))
        self.assertEqual(self._club()["name"], "Test Club")
        self.assertEqual(self._role(self.owner), "owner")

        self.assertIn("This server still has clubs", await self._run("server_delete"))

        self.assertIn("Club deleted", await self._run("club_delete"))
        self.assertIsNone(self._club())
        self.assertIn("Server removed", await self._run("server_delete"))
        with self.assertRaises(ResourceNotFoundError):
            self.api.get_server(str(self.guild_id))

    async def test_link_club(self):
        """A club made on the web gets a channel"""
        member = self.api.create_member({"name": "Test Owner", "discord_id": str(self.owner.id)})["member"]
        club = self.api.create_club({"name": "Web Club", "owner_member_id": member["id"]}, None)["club"]

        self.assertIn("Club linked", await self._run("link_club", club_id=club["id"]))
        self.assertEqual(self._club()["id"], club["id"])
        self.assertIn("already linked", await self._run("link_club", club_id=club["id"]))

    async def test_join_and_leave(self):
        await self._run("setup", club_name="Test Club")

        self.assertIn("Welcome to the club", await self._run("join", self.reader))
        self.assertEqual(self._role(self.reader), "member")
        self.assertIn("already a member", await self._run("join", self.reader))

        self.assertIn("You've left", await self._run("leave", self.reader))
        member = self._member(self.reader)
        self.assertEqual(member["clubs"], [])

        self.assertIn("Welcome to the club", await self._run("join", self.reader))
        self.assertEqual(self._member(self.reader)["id"], member["id"])
        self.assertEqual(self._role(self.reader), "member")

        self.assertIn("you can't leave it", await self._run("leave"))
        self.assertEqual(self._role(self.owner), "owner")

    async def test_member_roles(self):
        await self._run("setup", club_name="Test Club")
        self.assertIn("Member added", await self._run("member_add", member=self.reader))

        self.assertIn("You need to be a club admin", await self._run("club_update", self.reader, name="New Name"))
        self.assertEqual(self._club()["name"], "Test Club")

        self.assertIn("Role updated", await self._run("member_role", member=self.reader, role="admin"))
        self.assertIn("Club updated", await self._run("club_update", self.reader, name="New Name"))
        self.assertEqual(self._club()["name"], "New Name")

        self.assertIn("Member removed", await self._run("member_remove", member=self.reader))
        self.assertIsNone(self._role(self.reader))

    async def test_session(self):
        await self._run("setup", club_name="Test Club")
        await self._run("join", self.reader)

        self.assertIn("Session created", await self._run("session_create", book=f"kluvs:{BOOK_ID}"))
        session = self._club()["active_session"]
        self.assertEqual(session["book"]["id"], BOOK_ID)
        self.assertIn(session["book"]["title"], await self._run("book", self.reader))
        self.assertIn("already has an active session", await self._run("session_create", book=f"kluvs:{BOOK_ID}"))

        self.assertIn("Session updated", await self._run("session_update", due_date="2030-06-30"))
        self.assertIn("2030-06-30", await self._run("due_date", self.reader))

        # A new book replaces the session, but keeps its due date and readers
        self.assertIn("Session updated", await self._run("session_update", book=f"kluvs:{OTHER_BOOK_ID}"))
        replaced = self._club()["active_session"]
        self.assertNotEqual(replaced["id"], session["id"])
        self.assertEqual(replaced["book"]["id"], OTHER_BOOK_ID)
        self.assertEqual(replaced["due_date"], "2030-06-30")

        self.assertIn("2 member(s) got credit", await self._run("session_finish"))
        club = self._club()
        self.assertIsNone(club["active_session"])
        self.assertEqual([past["id"] for past in club["past_sessions"]], [replaced["id"]])
        self.assertEqual(self._member(self.reader)["books_read"], 1)

    async def test_discussions(self):
        await self._run("setup", club_name="Test Club")
        await self._run("session_create", book=f"kluvs:{BOOK_ID}")

        reply = await self._run(
            "discussion_add", title="Part 1", date="2030-06-15", time="18:00", timezone="America/New_York"
        )
        self.assertIn("Discussion added", reply)
        self._check_discussion("Part 1", datetime(2030, 6, 15, 22, tzinfo=timezone.utc))
        self.assertIn("Part 1", await self._run("discussions", self.reader))

        discussion_id = self._club()["active_session"]["discussions"][0]["id"]
        reply = await self._run(
            "discussion_update", discussion_id=discussion_id, title="Chapters 1-5", time="19:30",
            timezone="America/New_York",
        )
        self.assertIn("Discussion updated", reply)
        self._check_discussion("Chapters 1-5", datetime(2030, 6, 15, 23, 30, tzinfo=timezone.utc))

        self.assertIn("Discussion deleted", await self._run("discussion_delete", discussion_id=discussion_id))
        self.assertEqual(self._club()["active_session"]["discussions"], [])
        self.assertEqual(self.events.all, [])

    def _check_discussion(self, title, when):
        """Checks the only discussion, and that its Discord event matches."""
        [discussion] = self._club()["active_session"]["discussions"]
        [event] = self.events.all
        self.assertEqual(discussion["title"], title)
        self.assertEqual(datetime.fromisoformat(discussion["scheduled_at"]), when)
        self.assertIn(f"discussion_id:{discussion['id']}", event.description)
        self.assertEqual((event.name, event.start_time), (title, when))

    async def test_wrong_key(self):
        """The anon key is the easy one to mix up with the service role key"""
        self.bot.api = BookClubAPI(URL, LOCAL_ANON_KEY)
        with self.assertLogs("book_club_bot", "ERROR") as logs:
            reply = await self._run("join", self.reader)
        self.assertIn("Kluvs doesn't have permission to do that.", reply)
        self.assertIn("Authentication required", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()

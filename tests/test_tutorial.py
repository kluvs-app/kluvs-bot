"""
Tests for /tutorial, /admin_tutorial and the view they share
"""
import unittest
from unittest.mock import AsyncMock, MagicMock

import discord
from discord.ext import commands

from cogs.admin_commands import setup_admin_commands
from cogs.general_commands import setup_general_commands
from tests.discord_fakes import make_interaction
from utils.tutorial import ADMIN_PAGES, MEMBER_PAGES, TutorialView

PAGES = [("One", "First page"), ("Two", "Second page"), ("Three", "Third page")]


class TestTutorialView(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.command_interaction = make_interaction()
        self.view = TutorialView(self.command_interaction, PAGES)

    async def _click(self, button):
        interaction = make_interaction()
        await button.callback(interaction)
        return interaction

    def _assert_page(self, title, footer, prev_disabled, next_disabled):
        self.assertEqual(self.view.embed.title, title)
        self.assertEqual(self.view.embed.footer.text, footer)
        self.assertEqual(self.view.prev_button.disabled, prev_disabled)
        self.assertEqual(self.view.next_button.disabled, next_disabled)

    async def test_starts_on_the_first_page(self):
        self._assert_page("One", "Page 1 of 3", prev_disabled=True, next_disabled=False)
        self.assertEqual(self.view.embed.description, "First page")
        self.assertEqual(self.view.embed.color, discord.Color(0xD16D30))

    async def test_next_and_prev_turn_the_pages(self):
        await self._click(self.view.next_button)
        self._assert_page("Two", "Page 2 of 3", prev_disabled=False, next_disabled=False)
        await self._click(self.view.next_button)
        self._assert_page("Three", "Page 3 of 3", prev_disabled=False, next_disabled=True)
        await self._click(self.view.prev_button)
        self._assert_page("Two", "Page 2 of 3", prev_disabled=False, next_disabled=False)
        await self._click(self.view.prev_button)
        self._assert_page("One", "Page 1 of 3", prev_disabled=True, next_disabled=False)

    async def test_a_click_edits_the_message(self):
        interaction = await self._click(self.view.next_button)
        reply = interaction.response.edit_message.call_args.kwargs
        self.assertEqual(reply["embed"].title, "Two")
        self.assertIs(reply["view"], self.view)

    async def test_extra_clicks_stay_in_range(self):
        await self._click(self.view.prev_button)
        self.assertEqual(self.view.index, 0)
        for _ in range(5):
            await self._click(self.view.next_button)
        self.assertEqual(self.view.index, 2)

    async def test_timeout_disables_the_buttons(self):
        self.command_interaction.edit_original_response = AsyncMock()
        await self.view.on_timeout()
        self.assertTrue(self.view.prev_button.disabled)
        self.assertTrue(self.view.next_button.disabled)
        self.command_interaction.edit_original_response.assert_awaited_once_with(view=self.view)

    async def test_timeout_uses_the_latest_click(self):
        """Discord only accepts edits for 15 minutes after an interaction"""
        self.command_interaction.edit_original_response = AsyncMock()
        click = await self._click(self.view.next_button)
        click.edit_original_response = AsyncMock()
        await self.view.on_timeout()
        click.edit_original_response.assert_awaited_once_with(view=self.view)
        self.command_interaction.edit_original_response.assert_not_called()

    async def test_timeout_after_the_message_is_dismissed(self):
        error = discord.NotFound(MagicMock(status=404, reason="Not Found"), "Unknown Message")
        self.command_interaction.edit_original_response = AsyncMock(side_effect=error)
        await self.view.on_timeout()
        self.command_interaction.edit_original_response.assert_awaited_once()


class TestTutorialCommands(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.bot = commands.Bot(command_prefix="!", intents=discord.Intents.none())
        setup_general_commands(self.bot)
        setup_admin_commands(self.bot)

    async def _run(self, name):
        interaction = make_interaction()
        await self.bot.tree.get_command(name).callback(interaction)
        interaction.response.send_message.assert_awaited_once()
        return interaction.response.send_message.call_args.kwargs

    async def test_tutorial(self):
        reply = await self._run("tutorial")
        self.assertTrue(reply["ephemeral"])
        self.assertEqual(reply["embed"].title, "Welcome to Kluvs")
        self.assertEqual(reply["embed"].footer.text, "Page 1 of 5")
        self.assertIs(reply["view"].pages, MEMBER_PAGES)

    async def test_admin_tutorial(self):
        reply = await self._run("admin_tutorial")
        self.assertTrue(reply["ephemeral"])
        self.assertEqual(reply["embed"].title, "Welcome, admin")
        self.assertEqual(reply["embed"].footer.text, "Page 1 of 7")
        self.assertIs(reply["view"].pages, ADMIN_PAGES)


if __name__ == "__main__":
    unittest.main()

"""
Tests for the bot's own setup: loading commands, syncing them, logging and error handling
"""
import logging
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from bot import BookClubBot
from tests.discord_fakes import make_interaction


def _use_plain_logger(self):
    """Replaces setup_logging, which would write to logs/bot.log."""
    self.logger = logging.getLogger("book_club_bot")


def _make_bot(env="dev"):
    """Creates the real bot, without reading .env, writing logs or turning on Sentry."""
    config = MagicMock(
        ENV=env, TOKEN="test-token", SENTRY_DSN="test-dsn",
        SUPABASE_URL="http://test-url.supabase.co", SUPABASE_KEY="test-key",
    )
    with patch("bot.BotConfig", return_value=config), \
            patch("bot.init_sentry") as mock_init_sentry, \
            patch.object(BookClubBot, "setup_logging", _use_plain_logger):
        return BookClubBot(), mock_init_sentry


class TestBotSetup(unittest.IsolatedAsyncioTestCase):
    async def test_init(self):
        bot, mock_init_sentry = _make_bot()

        mock_init_sentry.assert_called_once_with("test-dsn", "dev")
        self.assertEqual(bot.api.functions_url, "http://test-url.supabase.co/functions/v1")
        self.assertEqual(bot.api.headers["Authorization"], "Bearer test-key")
        # One command from each cog
        names = {command.name for command in bot.tree.get_commands()}
        self.assertLessEqual({"support", "book", "setup", "join"}, names)

    async def _run_setup_hook(self, env, test_guild_id):
        bot, _ = _make_bot(env)
        bot.loop = MagicMock()
        bot.print_nickname = Mock()
        bot.tree.sync = AsyncMock()
        with patch("bot.setup_scheduled_tasks") as mock_schedule, patch.dict(os.environ):
            os.environ.pop("TEST_GUILD_ID", None)
            if test_guild_id:
                os.environ["TEST_GUILD_ID"] = test_guild_id
            await bot.setup_hook()

        mock_schedule.assert_called_once_with(bot)
        bot.loop.create_task.assert_called_once_with(bot.print_nickname.return_value)
        self.assertEqual(bot.tree.on_error, bot.on_command_error)
        return bot

    async def test_setup_hook_syncs_to_the_test_server_in_dev(self):
        bot = await self._run_setup_hook("dev", "123")

        bot.tree.sync.assert_awaited_once()
        guild = bot.tree.sync.call_args.kwargs["guild"]
        self.assertEqual(guild.id, 123)
        self.assertEqual(
            {command.name for command in bot.tree.get_commands(guild=guild)},
            {command.name for command in bot.tree.get_commands()},
        )

    async def test_setup_hook_syncs_everywhere(self):
        for env, test_guild_id in (("dev", None), (None, "123")):
            with self.subTest(env=env, test_guild_id=test_guild_id):
                bot = await self._run_setup_hook(env, test_guild_id)
                bot.tree.sync.assert_awaited_once_with()

    async def test_print_nickname(self):
        bot, _ = _make_bot()
        bot.wait_until_ready = AsyncMock()
        with_nickname, without_nickname = MagicMock(id=1), MagicMock(id=2)
        with_nickname.me.nick = "Bookworm"
        without_nickname.me.nick = None
        without_nickname.me.name = "Kluvs"

        with patch.object(BookClubBot, "guilds", [with_nickname, without_nickname]), \
                self.assertLogs("book_club_bot", level="INFO") as logs:
            await bot.print_nickname()

        bot.wait_until_ready.assert_awaited_once()
        self.assertEqual(
            [r.getMessage() for r in logs.records],
            ["Running as 'Bookworm'. [guild=1]", "Running as 'Kluvs'. [guild=2]"],
        )


class TestBotLogging(unittest.TestCase):
    def setUp(self):
        self.bot_logger = logging.getLogger("book_club_bot")
        self.discord_logger = logging.getLogger("discord")
        for logger in (self.bot_logger, self.discord_logger):
            self.addCleanup(setattr, logger, "handlers", logger.handlers[:])
            self.addCleanup(logger.setLevel, logger.level)

    def test_setup_logging(self):
        file_handler, console_handler = logging.NullHandler(), logging.NullHandler()
        bot = MagicMock()

        with patch("bot.os.makedirs") as mock_makedirs, \
                patch("bot.TimedRotatingFileHandler", return_value=file_handler) as mock_file_handler, \
                patch("bot.logging.StreamHandler", return_value=console_handler):
            BookClubBot.setup_logging(bot)

        mock_makedirs.assert_called_once_with("logs", exist_ok=True)
        mock_file_handler.assert_called_once_with(
            "logs/bot.log", when="midnight", backupCount=30, encoding="utf-8"
        )
        self.assertIs(bot.logger, self.bot_logger)
        self.assertEqual(self.bot_logger.level, logging.INFO)
        self.assertIn(file_handler, self.bot_logger.handlers)
        self.assertIn(console_handler, self.bot_logger.handlers)
        # discord.py already logs to the console, so only the file is added
        self.assertIn(file_handler, self.discord_logger.handlers)
        self.assertNotIn(console_handler, self.discord_logger.handlers)


class TestBotEvents(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.bot, _ = _make_bot()

    async def test_finished_commands_are_logged(self):
        with self.assertLogs("book_club_bot", level="INFO") as logs:
            await self.bot.on_app_command_completion(make_interaction(), MagicMock(qualified_name="book"))
        self.assertEqual(
            [r.getMessage() for r in logs.records],
            ["Command finished. [command=book guild=888 channel=999 user=111]"],
        )

    async def test_command_errors_are_handled(self):
        interaction, error = make_interaction(), ValueError("boom")
        with patch("bot.handle_command_error", new_callable=AsyncMock) as mock_handle:
            await self.bot.on_command_error(interaction, error)
        mock_handle.assert_awaited_once_with(interaction, error)

    async def test_event_errors_are_logged_and_reported(self):
        error = ValueError("boom")
        with patch("bot.report_error") as mock_report, \
                self.assertLogs("book_club_bot", level="ERROR") as logs:
            # discord.py calls on_error while it handles the exception
            try:
                raise error
            except ValueError:
                await self.bot.on_error("on_message")
        self.assertEqual(logs.records[0].getMessage(), "Event handler failed. [event=on_message]")
        mock_report.assert_called_once_with(error, event="on_message")


if __name__ == '__main__':
    unittest.main()

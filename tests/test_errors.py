"""
Tests for command error handling
"""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from discord import app_commands

from api.bookclub_api import (
    APIError,
    AuthenticationError,
    NoClubInChannelError,
    ResourceNotFoundError,
    ServiceUnavailableError,
    ValidationError,
)
from utils.errors import get_error_message, handle_command_error


def _make_interaction(responded=True):
    interaction = MagicMock()
    interaction.command.qualified_name = "session"
    interaction.guild_id = 888
    interaction.channel_id = 999
    interaction.user.id = 111
    interaction.response.is_done.return_value = responded
    interaction.response.send_message = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


class TestGetErrorMessage(unittest.TestCase):
    def test_each_error_has_its_own_message(self):
        cases = [
            (NoClubInChannelError("x"), "There's no book club in this channel yet."),
            (ResourceNotFoundError("x"), "We couldn't find that."),
            (ValidationError("x"), "Something about that request wasn't right."),
            (AuthenticationError("x"), "Kluvs doesn't have permission to do that."),
            (ServiceUnavailableError("x"), "We can't reach Kluvs right now."),
            (app_commands.CheckFailure("x"), "You can't use that command here."),
            (APIError("x"), "Something went wrong on our end."),
            (KeyError("x"), "Something went wrong on our end."),
        ]
        for error, expected in cases:
            with self.subTest(error=type(error).__name__):
                self.assertTrue(get_error_message(error).startswith(expected))

    def test_action(self):
        self.assertEqual(
            get_error_message(ServiceUnavailableError("x"), "delete the club"),
            "We couldn't delete the club. Please try again in a few minutes."
        )


@patch("utils.errors.report_error")
class TestHandleCommandError(unittest.IsolatedAsyncioTestCase):
    async def test_unwraps_the_error_discord_raises(self, mock_report):
        """Discord wraps errors, which used to hide their type and show a generic message."""
        interaction = _make_interaction()
        command = MagicMock()
        command.name = "session"
        error = app_commands.CommandInvokeError(command, NoClubInChannelError("No book club found"))

        with self.assertLogs("book_club_bot", level="INFO") as logs:
            await handle_command_error(interaction, error)

        interaction.followup.send.assert_awaited_once_with(
            "There's no book club in this channel yet. An admin can create one with `/setup`. "
            "[Learn more](<https://kluvs.com/faq#bot-no-club-in-channel>)",
            ephemeral=True
        )
        self.assertEqual(logs.records[0].levelname, "INFO")
        mock_report.assert_not_called()

    async def test_unexpected_error_is_logged_and_reported(self, mock_report):
        interaction = _make_interaction()
        error = APIError("API error (500): secret detail")

        with self.assertLogs("book_club_bot", level="INFO") as logs:
            await handle_command_error(interaction, error, "delete the club")

        self.assertEqual(logs.records[0].levelname, "ERROR")
        self.assertIs(logs.records[0].exc_info[1], error)
        self.assertIn("[command=session guild=888 channel=999 user=111]", logs.output[0])
        mock_report.assert_called_once_with(error, command="session", guild_id=888, channel_id=999)
        self.assertIs(interaction.command_failed, True)
        message = interaction.followup.send.call_args.args[0]
        self.assertTrue(message.startswith("We couldn't delete the club."))
        self.assertNotIn("secret detail", message)

    async def test_responds_when_nothing_was_sent_yet(self, mock_report):
        interaction = _make_interaction(responded=False)
        with self.assertLogs("book_club_bot", level="INFO"):
            await handle_command_error(interaction, ResourceNotFoundError("x"))
        interaction.response.send_message.assert_awaited_once()
        interaction.followup.send.assert_not_called()

    async def test_a_failed_reply_does_not_raise(self, mock_report):
        interaction = _make_interaction()
        interaction.followup.send.side_effect = RuntimeError("expired")
        with self.assertLogs("book_club_bot", level="ERROR") as logs:
            await handle_command_error(interaction, ResourceNotFoundError("x"))
        self.assertIn("Error message failed to send", logs.output[0])


if __name__ == "__main__":
    unittest.main()

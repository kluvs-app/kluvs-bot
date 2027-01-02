"""
What happens when a command fails: the user gets a clear message, and the error is logged.
Unexpected errors also go to Sentry.
"""
import logging

from discord import app_commands

from api.bookclub_api import (
    AuthenticationError,
    NoClubInChannelError,
    ResourceNotFoundError,
    ServiceUnavailableError,
    ValidationError,
)
from utils.constants import NO_CLUB_HERE, NO_CLUB_HERE_NEXT_STEP
from utils.monitoring import report_error

logger = logging.getLogger("book_club_bot")

# What went wrong, and what to do about it. The wording follows the mobile app's error messages.
# First match wins, so subclasses go before their parents.
_REASONS = [
    (NoClubInChannelError, NO_CLUB_HERE, NO_CLUB_HERE_NEXT_STEP),
    (ResourceNotFoundError, "We couldn't find that.", "It may have been deleted."),
    (ValidationError, "Something about that request wasn't right.", "Check the details and try again."),
    (AuthenticationError, "Kluvs doesn't have permission to do that.", "Use `/support` to let us know."),
    (ServiceUnavailableError, "We can't reach Kluvs right now.", "Please try again in a few minutes."),
    (app_commands.CheckFailure, "You can't use that command here.", "Check your permissions or try another channel."),
    (Exception, "Something went wrong on our end.", "Please try again, and use `/support` if it keeps happening."),
]

# Part of normal use, so they're logged as info and never sent to Sentry.
_EXPECTED = (ResourceNotFoundError, ValidationError, app_commands.CheckFailure)


def get_error_message(error, action=None):
    """The message for the user. `action` completes "We couldn't ...", such as "delete the club"."""
    problem, next_step = next((p, n) for kind, p, n in _REASONS if isinstance(error, kind))
    if action:
        problem = f"We couldn't {action}."
    return f"{problem} {next_step}"


async def handle_command_error(interaction, error, action=None):
    """Logs a command's error and tells the user what went wrong."""
    # Discord wraps whatever a command raises
    if isinstance(error, app_commands.CommandInvokeError):
        error = error.original

    # Stops discord.py from also announcing the command as completed
    interaction.command_failed = True

    command = interaction.command.qualified_name if interaction.command else "unknown"
    context = (
        f"[command={command} guild={interaction.guild_id} "
        f"channel={interaction.channel_id} user={interaction.user.id}]"
    )
    if isinstance(error, _EXPECTED):
        logger.info("Command couldn't finish. %s: %s %s", type(error).__name__, error, context)
    else:
        logger.error("Command failed unexpectedly. The user was shown an error. %s", context, exc_info=error)
        report_error(
            error,
            command=command,
            guild_id=interaction.guild_id,
            channel_id=interaction.channel_id,
        )

    message = get_error_message(error, action)
    try:
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)
    except Exception:
        logger.exception("Error message failed to send. The user saw no explanation.")

"""
Stand-ins for Discord, shared by the tests that run the real commands.
"""
from unittest.mock import AsyncMock, MagicMock


def make_user(user_id=111, name="Reader"):
    user = MagicMock(id=user_id, display_name=name)
    user.name = name.lower()
    user.guild_permissions.administrator = user.guild_permissions.manage_guild = False
    return user


def make_interaction(is_server_owner=True, user=None, guild_id=888, channel_id=999):
    interaction = MagicMock(guild_id=guild_id, channel_id=channel_id, user=user or make_user())
    interaction.channel.id = channel_id
    interaction.guild.id = guild_id
    interaction.guild.name = "Test Server"
    interaction.guild.owner = interaction.user if is_server_owner else make_user(222)
    interaction.guild.create_scheduled_event = AsyncMock()
    interaction.guild.fetch_scheduled_events = AsyncMock(return_value=[])
    interaction.response = AsyncMock()
    interaction.response.is_done = MagicMock(return_value=True)
    interaction.followup = AsyncMock()
    return interaction


async def confirm(view):
    """Replaces discord.ui.View.wait, as if the user pressed Confirm."""
    view.confirmed = True

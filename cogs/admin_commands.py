"""
Admin commands (version, server, club, member, session management)
"""
import asyncio
import logging
import re
import uuid
from datetime import datetime, timedelta
from typing import Literal
import discord
import pytz
from discord import app_commands

from utils.embeds import create_embed
from utils.datetime_helpers import (
    find_timezone,
    format_human_readable,
    parse_scheduled_at,
    search_timezones,
    to_discord_timestamp,
)
from utils.errors import handle_command_error
from utils.monitoring import report_error
from api.bookclub_api import APIError, NoClubInChannelError, ResourceNotFoundError
from version import __version__

logger = logging.getLogger("book_club_bot")

# Marker embedded in Discord event descriptions so discussion_sync can match them.
_DISC_ID_RE = re.compile(r"discussion_id:(\S+)")

# Value of a book autocomplete choice: the ID's type, then the ID.
_BOOK_CHOICE_RE = re.compile(r"(kluvs|hardcover):([0-9]+)|(google):([\w-]+)", re.ASCII)
_INVALID_BOOK = "❌ Invalid book selection. Please use the autocomplete dropdown."
_INVALID_TIMEZONE = "We don't know that time zone. Pick one from the list, such as `America/New_York`."


async def discussion_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """Autocomplete discussion IDs from the active session for update/delete commands."""
    try:
        channel_id = str(interaction.channel_id)
        guild_id = str(interaction.guild_id)
        club_data = await asyncio.to_thread(interaction.client.api.find_club_in_channel, channel_id, guild_id)
        if not club_data or not club_data.get("active_session"):
            return []
        session_id = club_data["active_session"]["id"]
        session = await asyncio.to_thread(interaction.client.api.get_session, session_id)
        discussions = session.get("discussions", [])
        choices = []
        for d in discussions:
            scheduled_at = d.get("scheduled_at", "")
            when = format_human_readable(scheduled_at) if scheduled_at else ""
            label = f"{d.get('title', 'Untitled')} — {when}"
            if not current or current.lower() in label.lower():
                choices.append(app_commands.Choice(name=label[:100], value=d["id"]))
        return choices[:25]
    except Exception as e:
        logger.exception("Discussion autocomplete failed. No suggestions shown.")
        report_error(e, command="discussion_autocomplete")
        return []


async def timezone_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    return [app_commands.Choice(name=name, value=name) for name in search_timezones(current)[:25]]


async def book_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    if len(current) < 2:
        return []
    try:
        books = await interaction.client.api.search_books(current)
        logger.info("Book autocomplete finished. [query=%r results=%d]", current, len(books))
    except Exception as e:
        logger.exception("Book autocomplete failed. No suggestions shown. [query=%r]", current)
        report_error(e, command="book_autocomplete")
        return []

    choices = []
    for book in books:
        title = book["title"]
        authors = ", ".join(book["authors"])

        # Display name shown to the user (max 100 chars)
        display = f"{title} — {authors}" if authors else title

        if book["book_id"] is not None:
            value = f"kluvs:{book['book_id']}"
        elif book["hardcover_book_id"] is not None:
            value = f"hardcover:{book['hardcover_book_id']}"
        else:
            value = f"google:{book['google_volume_id']}"

        choices.append(app_commands.Choice(name=display[:100], value=value))

    return choices[:25]


def setup_admin_commands(bot):
    """
    Setup admin slash commands

    Args:
        bot: The bot instance
    """

    async def send_ephemeral(interaction: discord.Interaction, *args, **kwargs):
        """Send an ephemeral followup (defaults to ephemeral=True)."""
        kwargs.setdefault('ephemeral', True)
        return await interaction.followup.send(*args, **kwargs)

    def _check_guild_admin(interaction: discord.Interaction):
        """Returns True if the user is the guild owner or has administrator/manage_guild permissions."""
        if interaction.user == interaction.guild.owner:
            return True
        perms = interaction.user.guild_permissions
        return perms.administrator or perms.manage_guild

    async def _can_manage_clubs(interaction: discord.Interaction, club_data: dict):
        """Returns True if user is guild admin OR club admin in club_data."""
        if _check_guild_admin(interaction):
            return True
        if not club_data:
            return False
        # The club's own member list has no Discord IDs, so look the user up
        member = await asyncio.to_thread(bot.api.get_member_by_discord_id, str(interaction.user.id)) or {}
        return any(
            club["id"] == club_data["id"] and club.get("role") in ("admin", "owner")
            for club in member.get("clubs", [])
        )

    async def _ensure_server_registered(guild: discord.Guild):
        """Registers the server unless it already is. Registering it twice is an API error."""
        try:
            await asyncio.to_thread(bot.api.get_server, str(guild.id))
        except ResourceNotFoundError:
            await asyncio.to_thread(bot.api.register_server, str(guild.id), guild.name)

    async def _confirm(interaction: discord.Interaction, prompt: str):
        """Shows confirm/cancel buttons; returns True if confirmed."""

        class ConfirmView(discord.ui.View):
            def __init__(self):
                super().__init__(timeout=60)
                self.confirmed = False

            @discord.ui.button(label="Confirm", style=discord.ButtonStyle.red)
            async def confirm_button(self, button_interaction: discord.Interaction, button: discord.ui.Button):
                if button_interaction.user.id != interaction.user.id:
                    await button_interaction.response.send_message("❌ You can't use this button.")
                    return
                self.confirmed = True
                for item in self.children:
                    item.disabled = True
                self.stop()
                await button_interaction.response.edit_message(view=self)

            @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
            async def cancel_button(self, button_interaction: discord.Interaction, button: discord.ui.Button):
                if button_interaction.user.id != interaction.user.id:
                    await button_interaction.response.send_message("❌ You can't use this button.")
                    return
                for item in self.children:
                    item.disabled = True
                self.stop()
                await button_interaction.response.edit_message(view=self)

        view = ConfirmView()
        await send_ephemeral(interaction,prompt, view=view)
        await view.wait()
        return view.confirmed

    async def _get_book_id(interaction: discord.Interaction, match: re.Match, outcome: str):
        """
        Returns the Kluvs ID of a book choice, importing the book if needed.
        If that fails, sends an error ending in `outcome` and returns None.
        """
        id_type = match[1] or match[3]
        source_id = match[2] or match[4]
        if id_type == "kluvs":
            return int(source_id)
        try:
            if id_type == "hardcover":
                detail = await bot.api.import_book(hardcover_book_id=int(source_id))
            else:
                detail = await bot.api.import_book(google_volume_id=source_id)
        except ResourceNotFoundError:
            await send_ephemeral(interaction, f"❌ That book couldn't be found, so {outcome}. Please pick another one.")
            return None
        except APIError as e:
            await handle_command_error(interaction, e, f"add that book, so {outcome}")
            return None
        return detail["book"]["id"]

    def _discussion_ids(club_data: dict):
        session = club_data.get("active_session") or {}
        return {discussion["id"] for discussion in session.get("discussions", [])}

    async def _change_events(interaction: discord.Interaction, discussion_ids: set, action: str, change):
        """
        Awaits change(event) for the Discord event of each discussion.
        Returns a warning to add to the reply, or "" if nothing went wrong.
        """
        if not discussion_ids:
            return ""
        try:
            for event in await interaction.guild.fetch_scheduled_events():
                match = _DISC_ID_RE.search(event.description or "")
                if match and match[1] in discussion_ids:
                    await change(event)
        except discord.Forbidden:
            return f"\n\nWe couldn't {action} the Discord event. The bot needs the **Manage Events** permission."
        except discord.HTTPException as e:
            logger.exception("Discord event change failed. Events may be out of date. [guild=%s]", interaction.guild_id)
            report_error(e, command=interaction.command.qualified_name, guild_id=interaction.guild_id)
            return f"\n\nWe couldn't {action} the Discord event. You can do it from the server's events."
        return ""

    async def _remove_events(interaction: discord.Interaction, discussion_ids: set):
        return await _change_events(interaction, discussion_ids, "remove", lambda event: event.delete())

    # ── Version ──────────────────────────────────────────────────────────────

    @bot.tree.command(name="version", description="Shows the current version of the bot")
    @app_commands.guild_only()
    async def version(interaction: discord.Interaction):
        """Displays the current bot version"""
        embed = create_embed(
            title=f"📚 Kluvs Bot version: v{__version__}",
            color_key="blank",
            timestamp=True
        )
        await interaction.response.send_message(embed=embed)

    # ── Admin Help (guild owner or club admin+) ──────────────────────────────

    @bot.tree.command(name="admin_help", description="Show admin command reference")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def admin_help(interaction: discord.Interaction):
        """Display admin command reference for guild owners and club admins."""
        if not _check_guild_admin(interaction):
            channel_id = str(interaction.channel_id)
            club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, str(interaction.guild_id))
            if not await _can_manage_clubs(interaction, club_data):
                await interaction.response.send_message(
                    "❌ You need to be a guild owner or club admin to use this command.",
                    ephemeral=True
                )
                return

        embed = create_embed(
            title="📖 Admin Commands Reference",
            description="Commands for managing your book club",
            color_key="info",
            fields=[
                {
                    "name": "🔧 Setup & Server",
                    "value": (
                        "`/setup` — First-run wizard: register server and create a club\n"
                        "`/server_register` — Register this Discord server\n"
                        "`/server_update` — Update server name\n"
                        "`/server_delete` — Remove this server's registration"
                    ),
                    "inline": False
                },
                {
                    "name": "📚 Club Management",
                    "value": (
                        "`/club_create` — Create a new book club\n"
                        "`/club_update` — Update club details\n"
                        "`/club_delete` — Delete the club in this channel"
                    ),
                    "inline": False
                },
                {
                    "name": "👥 Member Management",
                    "value": (
                        "`/member_add` — Add a member to the club\n"
                        "`/member_remove` — Remove a member\n"
                        "`/member_role` — Set member role"
                    ),
                    "inline": False
                },
                {
                    "name": "📖 Session Management",
                    "value": (
                        "`/session_create` — Create a reading session\n"
                        "`/session_update` — Update session\n"
                        "`/session_delete` — Delete the active session"
                    ),
                    "inline": False
                },
                {
                    "name": "💬 Discussion Management",
                    "value": (
                        "`/discussion_add` — Add a discussion and create a Discord event\n"
                        "`/discussion_update` — Update an existing discussion\n"
                        "`/discussion_delete` — Delete a discussion\n"
                        "`/discussion_sync` — Create Discord events for all discussions missing one"
                    ),
                    "inline": False
                },
                {
                    "name": "ℹ️ Other",
                    "value": "`/version` — Show bot version",
                    "inline": False
                }
            ],
            footer="Use a command name for more details via Discord's help menu"
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ── Setup wizard (manage_guild permission only) ──────────────────────────

    @bot.tree.command(name="setup", description="Create a new book club in this channel. Already have a club on the dashboard? Use /link_club.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(club_name="Name for your new book club")
    async def setup(interaction: discord.Interaction, club_name: str):
        """Guided onboarding for new servers."""
        guild_id = str(interaction.guild_id)
        channel_id = str(interaction.channel_id)

        # Fail fast: check if a club already exists in this channel before deferring
        if await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id):
            embed = create_embed(
                title="❌ Club Already Exists",
                description=(
                    "This channel is already hosting a book club. "
                    "Please use a different channel or delete the existing club first."
                ),
                color_key="error"
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        await interaction.response.defer(ephemeral=False)

        try:
            await _ensure_server_registered(interaction.guild)
        except APIError as e:
            await handle_command_error(interaction, e, "register this server")
            return

        try:
            existing = await asyncio.to_thread(bot.api.get_member_by_discord_id, str(interaction.user.id))
            if existing:
                owner_id = existing["id"]
            else:
                created = await asyncio.to_thread(bot.api.create_member, {
                    "name": interaction.user.display_name,
                    "discord_id": str(interaction.user.id),
                })
                owner_id = created.get("member", created)["id"]

            await asyncio.to_thread(
                bot.api.create_club,
                {
                    "name": club_name,
                    "discord_channel": channel_id,
                    "founded_date": datetime.now().strftime("%Y-%m-%d"),
                    "owner_member_id": owner_id,
                },
                guild_id
            )
        except APIError as e:
            await handle_command_error(interaction, e, "create the club")
            return

        embed = create_embed(
            title="🎉 Welcome to your book club!",
            description=(
                f"**{club_name}** has been created in {interaction.channel.mention}.\n\n"
                "Here's what to do next:"
            ),
            color_key="success",
            fields=[
                {
                    "name": "📖 Admin — pick your first book",
                    "value": "Use `/session_create` to start your first reading session and choose what the club reads.",
                    "inline": False,
                },
                {
                    "name": "👥 Everyone else — join the club",
                    "value": "Type `/join` to get on the roster so you can track progress and participate in discussions.",
                    "inline": False,
                },
                {
                    "name": "📚 Other useful commands",
                    "value": (
                        "`/session` — view the current session\n"
                        "`/book` — see the current book\n"
                        "`/due_date` — check the due date\n"
                        "`/discussions` — view scheduled discussions\n"
                        "`/usage` — view all other commands"
                    ),
                    "inline": False,
                },
            ],
            footer="Happy reading! 📖"
        )
        await interaction.followup.send(embed=embed, ephemeral=False)

    # ── Server commands (manage_guild permission only) ────────────────────────

    @bot.tree.command(name="server_register", description="Register this Discord server with the bot")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def server_register(interaction: discord.Interaction):
        """Registers the Discord server."""
        await interaction.response.defer(ephemeral=True)
        try:
            await _ensure_server_registered(interaction.guild)
            embed = create_embed(
                title="✅ Server Registered",
                description=f"**{interaction.guild.name}** has been registered.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "register this server")

    @bot.tree.command(name="server_update", description="Update this server's registered name")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(name="The new name for the server")
    async def server_update(interaction: discord.Interaction, name: str):
        """Updates the server's registered name."""
        await interaction.response.defer(ephemeral=True)
        try:
            await asyncio.to_thread(bot.api.update_server, str(interaction.guild_id), name)
            embed = create_embed(
                title="✅ Server Updated",
                description=f"Server name updated to **{name}**.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "update this server")

    @bot.tree.command(name="server_delete", description="Remove this server's registration. Delete its clubs first.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def server_delete(interaction: discord.Interaction):
        """Deletes the server registration. The API refuses while the server still has clubs."""
        await interaction.response.defer(ephemeral=True)
        confirmed = await _confirm(
            interaction,
            "⚠️ This will remove this server's registration from Kluvs. If it still has clubs, delete them first. "
            "Click **Confirm** to proceed or **Cancel** to abort."
        )
        if not confirmed:
            embed = create_embed(
                title="❌ Action Cancelled",
                description="No changes were made.",
                color_key="error"
            )
            await send_ephemeral(interaction,embed=embed)
            return
        try:
            await asyncio.to_thread(bot.api.delete_server, str(interaction.guild_id))
            embed = create_embed(
                title="✅ Server Deleted",
                description="This server is no longer registered with Kluvs.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            if "existing clubs" in str(e).lower():
                embed = create_embed(
                    title="❌ Cannot Delete Server",
                    description=(
                        "This server still contains active book clubs. "
                        "To prevent accidental data loss, please use `/club_delete` on each club individually "
                        "before removing the server registration."
                    ),
                    color_key="error"
                )
                await send_ephemeral(interaction,embed=embed)
            else:
                await handle_command_error(interaction, e, "delete this server")

    # ── Club commands (club admin+) ───────────────────────────────────────────

    @bot.tree.command(name="club_create", description="Create a new book club in a channel")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        name="The name of the new club",
        channel="The channel to create the club in (defaults to current channel)"
    )
    async def club_create(interaction: discord.Interaction, name: str, channel: discord.TextChannel = None):
        """Creates a new book club. Caller is automatically assigned as owner."""
        await interaction.response.defer(ephemeral=True)
        channel_id = str(channel.id) if channel else str(interaction.channel_id)
        guild_id = str(interaction.guild_id)

        if not name or not name.strip():
            await send_ephemeral(interaction,"❌ Please provide a club name.")
            return

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if club_data:
            await send_ephemeral(interaction,
                "❌ This channel is already hosting a book club. "
                "Please use a different channel or delete the existing club first."
            )
            return
        try:
            existing = await asyncio.to_thread(bot.api.get_member_by_discord_id, str(interaction.user.id))
            if existing:
                owner_id = existing["id"]
            else:
                created = await asyncio.to_thread(bot.api.create_member, {
                    "name": interaction.user.display_name,
                    "discord_id": str(interaction.user.id),
                })
                owner_id = created.get("member", created)["id"]

            await asyncio.to_thread(
                bot.api.create_club,
                {
                    "name": name,
                    "discord_channel": channel_id,
                    "founded_date": datetime.now().strftime("%Y-%m-%d"),
                    "owner_member_id": owner_id,
                },
                guild_id
            )
            embed = create_embed(
                title="✅ Club Created",
                description=f"Book club **{name}** created in <#{channel_id}>. You are the owner.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "create the club")

    @bot.tree.command(name="club_update", description="Update the club name or discord channel")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        name="The new club name",
        new_channel="The new channel to move the club to",
        channel="The channel containing the club to update (defaults to current channel)"
    )
    async def club_update(
        interaction: discord.Interaction,
        name: str = None,
        new_channel: discord.TextChannel = None,
        channel: discord.TextChannel = None
    ):
        """Updates club details."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data:
            await send_ephemeral(interaction,"❌ No book club found in that channel.")
            return

        update = {}
        if name and name.strip():
            update["name"] = name.strip()
        if new_channel:
            update["discord_channel"] = str(new_channel.id)
        if not update:
            await send_ephemeral(interaction,
                "❌ Provide at least a new name or new channel."
            )
            return
        try:
            await asyncio.to_thread(bot.api.update_club, club_data["id"], update, guild_id)
            embed = create_embed(
                title="✅ Club Updated",
                description="Club details updated successfully.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "update the club")

    @bot.tree.command(name="club_delete", description="Delete the book club in a channel")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        channel="The channel containing the club to delete (defaults to current channel)"
    )
    async def club_delete(interaction: discord.Interaction, channel: discord.TextChannel = None):
        """Deletes a book club and all its data."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data:
            await send_ephemeral(interaction,"❌ No book club found in that channel.")
            return

        confirmed = await _confirm(
            interaction,
            f"⚠️ This will delete **{club_data['name']}** and all its data. "
            "Click **Confirm** to proceed or **Cancel** to abort."
        )
        if not confirmed:
            embed = create_embed(
                title="❌ Action Cancelled",
                description="No changes were made.",
                color_key="error"
            )
            await send_ephemeral(interaction,embed=embed)
            return
        try:
            await asyncio.to_thread(bot.api.delete_club, club_data["id"], guild_id)
            event_warning = await _remove_events(interaction, _discussion_ids(club_data))
            embed = create_embed(
                title="✅ Club Deleted",
                description=f"**{club_data['name']}** has been deleted." + event_warning,
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "delete the club")

    # ── Link club command (manage_guild permission + Kluvs club admin) ───────

    @bot.tree.command(name="link_club", description="Link a club you created on the Kluvs dashboard to this Discord channel")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(club_id="The UUID of the club from the Kluvs dashboard")
    async def link_club(interaction: discord.Interaction, club_id: str):
        await interaction.response.defer(ephemeral=True)

        try:
            club_data = await asyncio.to_thread(bot.api.get_club_by_uuid, club_id)
        except ResourceNotFoundError:
            await send_ephemeral(interaction, "❌ Club not found. Check the UUID and try again.")
            return
        except APIError as e:
            await handle_command_error(interaction, e, "look up the club")
            return

        if club_data.get("discord_channel"):
            await send_ephemeral(interaction, "❌ This club is already linked to a Discord channel.")
            return

        caller = await asyncio.to_thread(bot.api.get_member_by_discord_id, str(interaction.user.id))
        if not caller:
            await send_ephemeral(interaction,
                "❌ Your Discord account isn't linked to a Kluvs account. "
                "Please sign in on the Kluvs dashboard and link your Discord account first."
            )
            return

        caller_role = next(
            (c.get("role") for c in caller.get("clubs", []) if c.get("id") == club_id),
            None
        )
        if caller_role not in ("admin", "owner"):
            await send_ephemeral(interaction, "❌ You must be a club admin or owner to link it to Discord.")
            return

        try:
            await _ensure_server_registered(interaction.guild)
        except APIError as e:
            await handle_command_error(interaction, e, "register this server")
            return

        try:
            await asyncio.to_thread(
                bot.api.update_club,
                club_id,
                {"discord_channel": str(interaction.channel.id)},
                str(interaction.guild.id)
            )
        except APIError as e:
            await handle_command_error(interaction, e, "link the club")
            return

        club_name = club_data.get("name", club_id)
        embed = create_embed(
            title="✅ Club Linked",
            description=f"Club **{club_name}** is now linked to {interaction.channel.mention}.",
            color_key="success"
        )
        await send_ephemeral(interaction, embed=embed)

    # ── Member commands (club admin+) ─────────────────────────────────────────

    @bot.tree.command(name="member_add", description="Add a Discord user to a book club")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        member="The member to add to the club",
        channel="The channel containing the club (defaults to current channel)"
    )
    async def member_add(interaction: discord.Interaction, member: discord.Member, channel: discord.TextChannel = None):
        """Adds a mentioned Discord user to a club. Creates member record if needed."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data:
            await send_ephemeral(interaction,"❌ No book club found in that channel.")
            return
        try:
            existing = await asyncio.to_thread(bot.api.get_member_by_discord_id, str(member.id))
            if existing:
                if club_data["id"] in [c["id"] for c in existing.get("clubs", [])]:
                    await send_ephemeral(interaction,f"**{member.display_name}** is already a member of this club.")
                    return
                await asyncio.to_thread(bot.api.update_member, existing["id"], {"add_to_club": club_data["id"]})
            else:
                await asyncio.to_thread(bot.api.create_member, {
                    "name": member.display_name,
                    "discord_id": str(member.id),
                    "clubs": [club_data["id"]]
                })
            embed = create_embed(
                title="✅ Member Added",
                description=f"**{member.display_name}** has been added to the club.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "add that member")

    @bot.tree.command(name="member_remove", description="Remove a member from a book club")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        member="The Discord member to remove",
        channel="The channel containing the club (defaults to current channel)"
    )
    async def member_remove(interaction: discord.Interaction, member: discord.Member, channel: discord.TextChannel = None):
        """Removes a member from a club."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data:
            await send_ephemeral(interaction,"❌ No book club found in that channel.")
            return

        try:
            member_data = await asyncio.to_thread(bot.api.get_member_by_discord_id, str(member.id))
            if not member_data:
                await send_ephemeral(interaction,
                    f"❌ **{member.display_name}** is not registered in the bot.",
                    ephemeral=True
                )
                return
            membership = next((c for c in member_data.get("clubs", []) if c["id"] == club_data["id"]), None)
            if not membership:
                await send_ephemeral(interaction,f"❌ **{member.display_name}** is not in this club.")
                return
            if membership.get("role") == "owner":
                await send_ephemeral(interaction, f"❌ **{member.display_name}** owns this club and can't be removed.")
                return
        except APIError as e:
            await handle_command_error(interaction, e, "look up that member")
            return

        confirmed = await _confirm(
            interaction,
            f"⚠️ Remove **{member.display_name}** from the club? "
            "Click **Confirm** to proceed or **Cancel** to abort."
        )
        if not confirmed:
            embed = create_embed(
                title="❌ Action Cancelled",
                description="No changes were made.",
                color_key="error"
            )
            await send_ephemeral(interaction,embed=embed)
            return
        try:
            await asyncio.to_thread(bot.api.update_member, member_data["id"], {"remove_from_club": club_data["id"]})
            embed = create_embed(
                title="✅ Member Removed",
                description=f"**{member.display_name}** has been removed.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "remove that member")

    @bot.tree.command(name="member_role", description="Update a member's role in a club")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        member="The Discord member to update",
        role="The new role (admin or member)",
        channel="The channel containing the club (defaults to current channel)"
    )
    async def member_role(
        interaction: discord.Interaction,
        member: discord.Member,
        role: Literal["admin", "member"],
        channel: discord.TextChannel = None
    ):
        """Sets a member's role to admin or member."""
        await interaction.response.defer(ephemeral=True)

        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data:
            await send_ephemeral(interaction,"❌ No book club found in that channel.")
            return
        try:
            member_data = await asyncio.to_thread(bot.api.get_member_by_discord_id, str(member.id))
            if not member_data:
                await send_ephemeral(interaction,
                    f"❌ **{member.display_name}** is not registered in the bot.",
                    ephemeral=True
                )
                return
            await asyncio.to_thread(bot.api.update_member, member_data["id"], {"club_roles": {club_data["id"]: role}})
            embed = create_embed(
                title="✅ Role Updated",
                description=f"**{member.display_name}** is now **{role}**.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "update that role")

    # ── Session commands (club admin+) ────────────────────────────────────────

    @bot.tree.command(name="session_create", description="Start a new reading session for the club.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.autocomplete(book=book_autocomplete)
    @app_commands.describe(
        book="Search and select a book",
        due_date="Reading deadline (YYYY-MM-DD, e.g. 2026-06-01)"
    )
    async def session_create_command(
        interaction: discord.Interaction,
        book: str,
        due_date: str
    ):
        await interaction.response.defer(ephemeral=True)

        guild_id = str(interaction.guild_id)
        channel_id = str(interaction.channel_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not club_data:
            raise NoClubInChannelError(f"No book club found in channel {channel_id}")

        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be an Admin to create a session.",
                ephemeral=True
            )
            return

        if club_data.get("active_session"):
            await send_ephemeral(interaction,
                "This club already has an active session. Use `/session_update` to change it, "
                "or `/session_finish` to finish it first."
            )
            return

        # Validate due_date format (YYYY-MM-DD)
        try:
            datetime.strptime(due_date, "%Y-%m-%d")
        except ValueError:
            await send_ephemeral(interaction,
                "❌ Due date must be in **YYYY-MM-DD** format (e.g., `2026-06-01`).",
                ephemeral=True
            )
            return

        match = _BOOK_CHOICE_RE.fullmatch(book)
        if not match:
            await send_ephemeral(interaction, _INVALID_BOOK)
            return
        book_id = await _get_book_id(interaction, match, "no session was created")
        if book_id is None:
            return

        session_data = {
            "club_id": club_data["id"],
            "book_id": book_id,
            "due_date": due_date,
        }

        await asyncio.to_thread(bot.api.create_session, session_data)

        embed = create_embed(
            title="📚 Session Created",
            description=f"✅ Successfully created a new reading session with deadline {due_date}.",
            color_key="success"
        )
        await send_ephemeral(interaction,embed=embed)
        logger.info("Session created. [guild=%s club=%s book=%s]", guild_id, club_data["id"], book_id)

    @bot.tree.command(name="session_update", description="Update the active reading session")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.autocomplete(book=book_autocomplete)
    @app_commands.describe(
        due_date="The new due date (YYYY-MM-DD format)",
        book="Search and select a new book (replaces the session)",
        channel="The channel containing the club (defaults to current channel)"
    )
    async def session_update(
        interaction: discord.Interaction,
        due_date: str = None,
        book: str = None,
        channel: discord.TextChannel = None
    ):
        """Updates the active session."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data or not club_data.get("active_session"):
            await send_ephemeral(interaction,"❌ No active session found in that channel.")
            return

        active_session = club_data["active_session"]
        session_id = active_session["id"]
        due_date = due_date.strip() if due_date else None
        if not due_date and not book:
            await send_ephemeral(interaction, "❌ Provide at least a due date or a book.")
            return

        if book:
            match = _BOOK_CHOICE_RE.fullmatch(book)
            if not match:
                await send_ephemeral(interaction, _INVALID_BOOK)
                return
            current_book = active_session["book"]
            if book != f"kluvs:{current_book['id']}":
                confirmed = await _confirm(
                    interaction,
                    f"⚠️ Changing the book replaces the current session for **{current_book['title']}** and "
                    "permanently deletes its discussions and history. Members marked as reading carry over. "
                    "Click **Confirm** to proceed or **Cancel** to abort."
                )
                if not confirmed:
                    embed = create_embed(
                        title="❌ Action Cancelled",
                        description="No changes were made.",
                        color_key="error"
                    )
                    await send_ephemeral(interaction, embed=embed)
                    return
                book_id = await _get_book_id(interaction, match, "the session wasn't changed")
                if book_id is None:
                    return
            else:
                book_id = current_book["id"]

            if book_id != current_book["id"]:
                session_data = {
                    "id": str(uuid.uuid4()),
                    "club_id": club_data["id"],
                    "book_id": book_id,
                    "replaces_session_id": session_id,
                }
                new_due_date = due_date or active_session.get("due_date")
                if new_due_date:
                    session_data["due_date"] = new_due_date
                try:
                    await asyncio.to_thread(bot.api.create_session, session_data)
                except APIError as e:
                    await handle_command_error(interaction, e, "update the session")
                    return
                event_warning = await _remove_events(interaction, _discussion_ids(club_data))
                embed = create_embed(
                    title="✅ Session Updated",
                    description="The session now has a new book." + event_warning,
                    color_key="success"
                )
                await send_ephemeral(interaction, embed=embed)
                return

            if not due_date:
                await send_ephemeral(interaction, "❌ That's already the current book. No changes were made.")
                return

        try:
            await asyncio.to_thread(bot.api.update_session, session_id, {"due_date": due_date})
            embed = create_embed(
                title="✅ Session Updated",
                description="Session details updated successfully.",
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "update the session")

    @bot.tree.command(name="session_delete", description="Delete the active reading session")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        channel="The channel containing the club (defaults to current channel)"
    )
    async def session_delete(interaction: discord.Interaction, channel: discord.TextChannel = None):
        """Deletes the active session for a club."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data or not club_data.get("active_session"):
            await send_ephemeral(interaction,"❌ No active session found in that channel.")
            return

        session_id = club_data["active_session"]["id"]
        confirmed = await _confirm(
            interaction,
            "⚠️ This will permanently delete the active reading session. "
            "Click **Confirm** to proceed or **Cancel** to abort."
        )
        if not confirmed:
            embed = create_embed(
                title="❌ Action Cancelled",
                description="No changes were made.",
                color_key="error"
            )
            await send_ephemeral(interaction,embed=embed)
            return
        try:
            await asyncio.to_thread(bot.api.delete_session, session_id)
            event_warning = await _remove_events(interaction, _discussion_ids(club_data))
            embed = create_embed(
                title="✅ Session Deleted",
                description="The active reading session has been deleted." + event_warning,
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "delete the session")

    @bot.tree.command(name="session_finish", description="Finish the active reading session and credit all participating members")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        channel="The channel containing the club (defaults to current channel)"
    )
    async def session_finish(interaction: discord.Interaction, channel: discord.TextChannel = None):
        """Marks the active session as finished and increments books_read for all is_reading members."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        try:
            club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        except APIError as e:
            await handle_command_error(interaction, e, "look up the club")
            return
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data or not club_data.get("active_session"):
            await send_ephemeral(interaction, "❌ No active session found in that channel.")
            return

        active_session = club_data["active_session"]
        session_id = active_session["id"]
        book_title = active_session.get("book", {}).get("title", "the current book")
        reading_count = sum(1 for m in active_session.get("members", []) if m.get("is_reading", True))

        confirmed = await _confirm(
            interaction,
            f"⚠️ Finish **{book_title}**? {reading_count} member(s) will receive credit. "
            "Click **Confirm** to proceed or **Cancel** to abort."
        )
        if not confirmed:
            embed = create_embed(
                title="❌ Action Cancelled",
                description="No changes were made.",
                color_key="error"
            )
            await send_ephemeral(interaction, embed=embed)
            return

        try:
            result = await asyncio.to_thread(bot.api.finish_session, session_id)
            members_credited = result.get("members_credited", 0)
            embed = create_embed(
                title="✅ Session Finished",
                description=f"**{book_title}** has been marked as finished. {members_credited} member(s) received credit for reading.",
                color_key="success"
            )
            await send_ephemeral(interaction, embed=embed)
        except APIError as e:
            err = str(e)
            if "already finished" in err.lower():
                await send_ephemeral(interaction, "❌ This session is already finished.")
            else:
                await handle_command_error(interaction, e, "finish the session")

    # ── Discussion commands (club admin+) ─────────────────────────────────────

    @bot.tree.command(name="discussion_add", description="Add a discussion to the active session")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.autocomplete(timezone=timezone_autocomplete)
    @app_commands.describe(
        title="Discussion title (e.g. 'Chapters 1-5')",
        date="Discussion date (YYYY-MM-DD)",
        time="Discussion start time in 24h format (HH:MM, e.g. 18:00)",
        timezone="Time zone for the date and time (default: UTC). Search for a city, e.g. New York",
        duration="Duration in hours (default: 1)",
        location="Location (default: Discord)",
        channel="The channel containing the club (defaults to current channel)"
    )
    async def discussion_add(
        interaction: discord.Interaction,
        title: str,
        date: str,
        time: str,
        timezone: str = "UTC",
        duration: float = 1.0,
        location: str = "Discord",
        channel: discord.TextChannel = None
    ):
        """Adds a new discussion to the active reading session and creates a Discord scheduled event."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data or not club_data.get("active_session"):
            await send_ephemeral(interaction,"❌ No active session found in that channel.")
            return

        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            await send_ephemeral(interaction,
                "❌ Date must be in **YYYY-MM-DD** format (e.g., `2026-05-15`).",
                ephemeral=True
            )
            return

        try:
            datetime.strptime(time, "%H:%M")
        except ValueError:
            await send_ephemeral(interaction,
                "❌ Time must be in **HH:MM** 24h format (e.g., `18:00`).",
                ephemeral=True
            )
            return

        timezone_name = find_timezone(timezone)
        if not timezone_name:
            await send_ephemeral(interaction, _INVALID_TIMEZONE)
            return

        if duration <= 0:
            await send_ephemeral(interaction,
                "❌ Duration must be greater than 0.",
                ephemeral=True
            )
            return

        session_id = club_data["active_session"]["id"]
        resolved_location = location.strip() if location and location.strip() else "Discord"
        scheduled_at = parse_scheduled_at(date, time, timezone_name)
        new_discussion = {"title": title.strip(), "scheduled_at": scheduled_at, "location": resolved_location}

        try:
            created_discussion = await asyncio.to_thread(bot.api.create_discussion, {"session_id": session_id, **new_discussion})
        except APIError as e:
            await handle_command_error(interaction, e, "add the discussion")
            return

        disc_id = created_discussion.get("id")

        # Build timezone-aware datetimes for the Discord event (explicitly UTC)
        start_dt = datetime.fromisoformat(scheduled_at)
        end_dt = start_dt + timedelta(hours=duration)

        event_description = f"Book club discussion: {title.strip()}"
        if disc_id:
            event_description += f"\ndiscussion_id:{disc_id}"

        event_warning = ""
        try:
            await interaction.guild.create_scheduled_event(
                name=title.strip(),
                start_time=start_dt,
                end_time=end_dt,
                entity_type=discord.EntityType.external,
                privacy_level=discord.PrivacyLevel.guild_only,
                location=resolved_location,
                description=event_description,
            )
        except discord.Forbidden:
            event_warning = "\n⚠️ Discussion saved, but couldn't create a Discord event — the bot is missing **Manage Events** permission."
        except discord.HTTPException as e:
            logger.exception("Discord event creation failed. The discussion has no event. [guild=%s discussion=%s]", guild_id, disc_id)
            report_error(e, command="discussion_add", guild_id=guild_id)
            event_warning = "\n⚠️ Discussion saved, but Discord couldn't create the event. Try `/discussion_sync` in a few minutes."

        description = f"Added **{title}** for {to_discord_timestamp(scheduled_at)}, your local time ({resolved_location})"
        embed = create_embed(
            title="✅ Discussion Added",
            description=description + "." + event_warning,
            color_key="success"
        )
        await send_ephemeral(interaction,embed=embed)

    @bot.tree.command(name="discussion_update", description="Update an existing discussion in the active session")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.autocomplete(discussion_id=discussion_autocomplete, timezone=timezone_autocomplete)
    @app_commands.describe(
        discussion_id="The discussion to update (select from autocomplete)",
        title="New title",
        date="New date (YYYY-MM-DD)",
        time="New start time in 24h format (HH:MM, e.g. 18:00)",
        timezone="Time zone for the new date or time (default: UTC). Search for a city, e.g. New York",
        location="New location",
        channel="The channel containing the club (defaults to current channel)"
    )
    async def discussion_update_command(
        interaction: discord.Interaction,
        discussion_id: str,
        title: str = None,
        date: str = None,
        time: str = None,
        timezone: str = "UTC",
        location: str = None,
        channel: discord.TextChannel = None
    ):
        """Updates an existing discussion in the active reading session."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data or not club_data.get("active_session"):
            await send_ephemeral(interaction,"❌ No active session found in that channel.")
            return

        if not any([title, date, time, location]):
            await send_ephemeral(interaction,
                "❌ Provide at least one field to update (title, date, time, or location)."
            )
            return

        if date:
            try:
                datetime.strptime(date, "%Y-%m-%d")
            except ValueError:
                await send_ephemeral(interaction,
                    "❌ Date must be in **YYYY-MM-DD** format (e.g., `2026-05-15`).",
                    ephemeral=True
                )
                return

        if time:
            try:
                datetime.strptime(time, "%H:%M")
            except ValueError:
                await send_ephemeral(interaction,
                    "❌ Time must be in **HH:MM** 24h format (e.g., `18:00`).",
                    ephemeral=True
                )
                return

        timezone_name = find_timezone(timezone)
        if not timezone_name:
            await send_ephemeral(interaction, _INVALID_TIMEZONE)
            return

        session_id = club_data["active_session"]["id"]
        try:
            session = await asyncio.to_thread(bot.api.get_session, session_id)
        except APIError as e:
            await handle_command_error(interaction, e, "load the session")
            return

        discussions = session.get("discussions", [])
        current = next((d for d in discussions if d["id"] == discussion_id), None)
        if not current:
            await send_ephemeral(interaction,"❌ Discussion not found in the active session.")
            return

        if date or time:
            current_dt = datetime.fromisoformat(current["scheduled_at"]).astimezone(pytz.timezone(timezone_name))
            new_date = date.strip() if date else current_dt.strftime("%Y-%m-%d")
            new_time = time.strip() if time else current_dt.strftime("%H:%M")
            scheduled_at = parse_scheduled_at(new_date, new_time, timezone_name)
        else:
            scheduled_at = current["scheduled_at"]

        updated = {
            "id": discussion_id,
            "title": title.strip() if title else current["title"],
            "scheduled_at": scheduled_at,
        }
        resolved_location = location.strip() if location else current.get("location")
        if resolved_location:
            updated["location"] = resolved_location

        def update_event(event):
            changes = {"name": updated["title"]}
            if date or time:
                start_dt = datetime.fromisoformat(scheduled_at)
                changes["start_time"] = start_dt
                if event.end_time:
                    changes["end_time"] = start_dt + (event.end_time - event.start_time)
            if location and event.entity_type is discord.EntityType.external:
                changes["location"] = updated["location"]
            return event.edit(**changes)

        try:
            await asyncio.to_thread(bot.api.update_discussion, discussion_id, {k: v for k, v in updated.items() if k != "id"})
            event_warning = await _change_events(interaction, {discussion_id}, "update", update_event)
            description = f"Updated **{updated['title']}** for {to_discord_timestamp(scheduled_at)}, your local time"
            if updated.get("location"):
                description += f" ({updated['location']})"
            embed = create_embed(
                title="✅ Discussion Updated",
                description=description + "." + event_warning,
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "update the discussion")

    @bot.tree.command(name="discussion_delete", description="Delete a discussion from the active session")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.autocomplete(discussion_id=discussion_autocomplete)
    @app_commands.describe(
        discussion_id="The discussion to delete (select from autocomplete)",
        channel="The channel containing the club (defaults to current channel)"
    )
    async def discussion_delete_command(
        interaction: discord.Interaction,
        discussion_id: str,
        channel: discord.TextChannel = None
    ):
        """Deletes a discussion from the active reading session."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data or not club_data.get("active_session"):
            await send_ephemeral(interaction,"❌ No active session found in that channel.")
            return

        confirmed = await _confirm(
            interaction,
            "⚠️ This will permanently delete the selected discussion. "
            "Click **Confirm** to proceed or **Cancel** to abort."
        )
        if not confirmed:
            embed = create_embed(
                title="❌ Action Cancelled",
                description="No changes were made.",
                color_key="error"
            )
            await send_ephemeral(interaction,embed=embed)
            return

        try:
            await asyncio.to_thread(bot.api.delete_discussion, discussion_id)
            event_warning = await _remove_events(interaction, {discussion_id})
            embed = create_embed(
                title="✅ Discussion Deleted",
                description="The discussion has been removed from the session." + event_warning,
                color_key="success"
            )
            await send_ephemeral(interaction,embed=embed)
        except APIError as e:
            await handle_command_error(interaction, e, "delete the discussion")

    @bot.tree.command(name="discussion_sync", description="Create Discord events for any discussions that don't have one")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    @app_commands.describe(
        default_duration="Duration in hours for created events (default: 1.0)",
        channel="The channel containing the club (defaults to current channel)"
    )
    async def discussion_sync(
        interaction: discord.Interaction,
        default_duration: float = 1.0,
        channel: discord.TextChannel = None
    ):
        """Ensures every discussion in the active session has a corresponding Discord scheduled event."""
        await interaction.response.defer(ephemeral=True)
        target_channel = channel or interaction.channel
        channel_id = str(target_channel.id)
        guild_id = str(interaction.guild_id)

        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        if not await _can_manage_clubs(interaction, club_data):
            await send_ephemeral(interaction,
                "❌ You need to be a club admin or owner to use this command.",
                ephemeral=True
            )
            return
        if not club_data or not club_data.get("active_session"):
            await send_ephemeral(interaction,"❌ No active session found in that channel.")
            return

        if default_duration <= 0:
            await send_ephemeral(interaction,
                "❌ default_duration must be greater than 0.",
                ephemeral=True
            )
            return

        session_id = club_data["active_session"]["id"]
        try:
            session = await asyncio.to_thread(bot.api.get_session, session_id)
        except APIError as e:
            await handle_command_error(interaction, e, "load the session")
            return

        discussions = session.get("discussions", [])
        if not discussions:
            await send_ephemeral(interaction,"ℹ️ No discussions found in the active session.")
            return

        # Build the set of discussion IDs already covered by an existing guild event.
        try:
            existing_events = await interaction.guild.fetch_scheduled_events()
        except discord.Forbidden:
            await send_ephemeral(interaction,
                "❌ Couldn't fetch guild events — the bot is missing **Manage Events** permission."
            )
            return

        covered_ids = set()
        for event in existing_events:
            m = _DISC_ID_RE.search(event.description or "")
            if m:
                covered_ids.add(m.group(1))

        created, skipped, failed = [], [], []

        for disc in discussions:
            disc_id = disc.get("id")
            disc_title = disc.get("title", "Untitled")

            if disc_id in covered_ids:
                skipped.append(disc_title)
                continue

            # Parse scheduled_at; skip gracefully if it's not in the expected format.
            raw_scheduled_at = disc.get("scheduled_at", "")
            try:
                start_dt = datetime.fromisoformat(raw_scheduled_at)
            except ValueError:
                failed.append(f"{disc_title} (unparseable scheduled_at: {raw_scheduled_at!r})")
                continue

            end_dt = start_dt + timedelta(hours=default_duration)
            event_description = f"Book club discussion: {disc_title}"
            if disc_id:
                event_description += f"\ndiscussion_id:{disc_id}"

            try:
                await interaction.guild.create_scheduled_event(
                    name=disc_title,
                    start_time=start_dt,
                    end_time=end_dt,
                    entity_type=discord.EntityType.external,
                    privacy_level=discord.PrivacyLevel.guild_only,
                    location=disc.get("location") or "Discord",
                    description=event_description,
                )
                created.append(disc_title)
            except discord.Forbidden:
                failed.append(f"{disc_title} (the bot is missing **Manage Events** permission)")
            except discord.HTTPException as e:
                logger.exception("Discord event creation failed. The discussion has no event. [guild=%s discussion=%s]", guild_id, disc_id)
                report_error(e, command="discussion_sync", guild_id=guild_id)
                failed.append(f"{disc_title} (Discord couldn't create the event)")

        lines = []
        if created:
            lines.append(f"✅ Created {len(created)} event(s): {', '.join(f'**{t}**' for t in created)}")
        if skipped:
            lines.append(f"⏭️ Already had events: {', '.join(f'**{t}**' for t in skipped)}")
        if failed:
            lines.append(f"⚠️ Failed to create: {', '.join(failed)}")
        if not lines:
            lines.append("ℹ️ Nothing to sync.")

        embed = create_embed(
            title="🔄 Discussion Sync Complete",
            description="\n".join(lines),
            color_key="info"
        )
        await send_ephemeral(interaction,embed=embed)

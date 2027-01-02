"""
Member-related commands (join, leave)
"""
import asyncio
import logging

import discord
from discord import app_commands

from utils.embeds import create_embed

logger = logging.getLogger("book_club_bot")

def setup_member_commands(bot):
    """
    Setup member-related commands for the bot

    Args:
        bot: The bot instance
    """

    @bot.tree.command(name="join", description="Join the book club in this channel")
    @app_commands.guild_only()
    async def join_command(interaction: discord.Interaction):
        """Join the book club linked to the current channel."""
        if not interaction.guild_id:
            await interaction.response.send_message(
                "❌ This command can only be used in a Discord server, not in DMs.",
                ephemeral=True
            )
            return

        await interaction.response.defer()

        guild_id = str(interaction.guild_id)
        channel_id = str(interaction.channel_id)
        discord_id = str(interaction.user.id)

        # Find the club associated with this Discord channel
        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)

        if not club_data:
            await interaction.followup.send(
                f"❌ No book club found in this channel. Please ask an admin to link a club here."
            )
            return

        club_id = club_data['id']
        club_name = club_data['name']

        # Check if the user is already a member
        existing_member = await asyncio.to_thread(bot.api.get_member_by_discord_id, discord_id)
        if existing_member and club_id in [club['id'] for club in existing_member.get('clubs', [])]:
            await interaction.followup.send(
                f"ℹ️ You're already a member of **{club_name}**!"
            )
            return

        if existing_member:
            await asyncio.to_thread(bot.api.update_member, existing_member['id'], {"add_to_club": club_id})
        else:
            # The API generates a handle. Discord usernames aren't always valid ones
            await asyncio.to_thread(bot.api.create_member, {
                "name": interaction.user.display_name,
                "discord_id": discord_id,
                "clubs": [club_id]
            })

        embed = create_embed(
            title="📚 Welcome to the Club!",
            description=f"You've successfully joined **{club_name}**!",
            color_key="success",
            footer="Happy reading! 📖"
        )
        await interaction.followup.send(embed=embed)
        logger.info("Member joined. [user=%s club=%s]", discord_id, club_id)

    @bot.tree.command(name="leave", description="Leave the book club in this channel")
    @app_commands.guild_only()
    async def leave_command(interaction: discord.Interaction):
        """Leave the book club linked to the current channel."""
        if not interaction.guild_id:
            await interaction.response.send_message(
                "❌ This command can only be used in a Discord server, not in DMs.",
                ephemeral=True
            )
            return

        await interaction.response.defer()

        guild_id = str(interaction.guild_id)
        channel_id = str(interaction.channel_id)
        discord_id = str(interaction.user.id)

        # Find the club associated with this Discord channel
        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)

        if not club_data:
            await interaction.followup.send(
                f"❌ No book club found in this channel. Please ask an admin to link a club here."
            )
            return

        club_id = club_data['id']
        club_name = club_data['name']

        # Get the member by Discord ID
        member = await asyncio.to_thread(bot.api.get_member_by_discord_id, discord_id)

        if not member:
            await interaction.followup.send(
                f"ℹ️ You're not a member of **{club_name}**."
            )
            return

        # Check if the user is in this club
        membership = next((club for club in member.get('clubs', []) if club['id'] == club_id), None)
        if not membership:
            await interaction.followup.send(
                f"ℹ️ You're not a member of **{club_name}**."
            )
            return

        if membership.get('role') == 'owner':
            await interaction.followup.send(
                f"❌ You own **{club_name}**, so you can't leave it. "
                "You can transfer ownership to another member in the Kluvs app first."
            )
            return

        await asyncio.to_thread(bot.api.update_member, member['id'], {"remove_from_club": club_id})

        embed = create_embed(
            title="👋 See You Later!",
            description=f"You've left **{club_name}**.",
            color_key="info",
            footer="We hope to see you again! 📖"
        )
        await interaction.followup.send(embed=embed)
        logger.info("Member left. [user=%s club=%s]", discord_id, club_id)

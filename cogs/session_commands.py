"""
Session-related commands (club, book, due_date, session, discussions)
"""
import asyncio
from datetime import datetime, timezone

import discord
from discord import app_commands

from utils.datetime_helpers import to_discord_timestamp

from utils.embeds import create_embed
from api.bookclub_api import NoClubInChannelError

def setup_session_commands(bot):
    """
    Setup session-related commands for the bot
    
    Args:
        bot: The bot instance
    """
    async def _get_active_session(interaction):
        """
        Helper function to get active session data
        """
        guild_id = str(interaction.guild_id)
        channel_id = str(interaction.channel_id)
        
        # Find the club associated with this Discord channel
        club_data = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, guild_id)
        
        if not club_data:
            # Raise an exception that the bot's error handler will catch
            raise NoClubInChannelError(f"No book club found in channel {channel_id}")
        
        # Check if there's an active session
        if not club_data.get('active_session'):
            # This isn't really an error, so we'll handle it directly with a friendly message
            await interaction.followup.send(
                f"There is no active reading session for **{club_data['name']}** right now."
            )
            return None, None
            
        return club_data, club_data['active_session']

    @bot.tree.command(name="club", description="Show the book club at a glance")
    @app_commands.guild_only()
    async def club_command(interaction: discord.Interaction):
        if not interaction.guild_id:
            await interaction.response.send_message(
                "This command only works in a Discord server, not in DMs.",
                ephemeral=True
            )
            return
        await interaction.response.defer()

        channel_id = str(interaction.channel_id)
        club = await asyncio.to_thread(bot.api.find_club_in_channel, channel_id, str(interaction.guild_id))
        if not club:
            raise NoClubInChannelError(f"No book club found in channel {channel_id}")

        session = club.get('active_session')
        if session:
            book = session['book']
            fields = [
                {"name": "Reading now", "value": f"{book['title']}, by {book['author']}"},
                {"name": "Due", "value": session['due_date'] or "Not set"},
            ]
        else:
            fields = [{"name": "Reading now", "value": "Nothing right now"}]

        now = datetime.now(timezone.utc)
        upcoming = [
            discussion for discussion in (session or {}).get('discussions', [])
            if datetime.fromisoformat(discussion['scheduled_at']) >= now
        ]
        if upcoming:
            discussion = min(upcoming, key=lambda d: datetime.fromisoformat(d['scheduled_at']))
            meetup = (
                f"{discussion['title']}, {to_discord_timestamp(discussion['scheduled_at'])}, "
                f"{discussion.get('location') or 'TBD'}"
            )
        else:
            meetup = "None scheduled"
        fields.append({"name": "Next meetup", "value": meetup})

        members = club.get('members', [])
        runners = [f"{m['name']} (owner)" for m in members if m.get('role') == 'owner']
        runners += [m['name'] for m in members if m.get('role') == 'admin']
        if runners:
            fields.append({"name": "Run by", "value": ", ".join(runners)})

        fields.append({"name": "Members", "value": str(len(members))})
        fields.append({"name": "Books read", "value": str(len(club.get('past_sessions', [])))})
        if club.get('founded_date'):
            fields.append({"name": "Founded", "value": club['founded_date'][:4]})

        await interaction.followup.send(embed=create_embed(title=club['name'], color_key="info", fields=fields))

    @bot.tree.command(name="book", description="Show current book details")
    @app_commands.guild_only()
    async def book_command(interaction: discord.Interaction):
        if not interaction.guild_id:
            await interaction.response.send_message(
                "This command only works in a Discord server, not in DMs.",
                ephemeral=True
            )
            return
        
        await interaction.response.defer()
        
        # Get active session data - let exceptions bubble up to bot's error handler
        club_data, session = await _get_active_session(interaction)
        if not session:  # This handles the "no active session" case gracefully
            return
            
        book = session['book']
        
        embed = create_embed(
            title="Current book",
            description=f"**{book['title']}**",
            color_key="info",
            fields=[
                {"name": "Author", "value": f"{book['author']}"}
            ],
            footer="Happy reading."
        )
        
        # Add extra book details if available
        if book.get('year'):
            embed.add_field(name="Year", value=str(book['year']), inline=True)
        if book.get('edition'):
            embed.add_field(name="Edition", value=book['edition'], inline=True)
            
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="due_date", description="Show the session's due date")
    @app_commands.guild_only()
    async def due_date_command(interaction: discord.Interaction):
        if not interaction.guild_id:
            await interaction.response.send_message(
                "This command only works in a Discord server, not in DMs.",
                ephemeral=True
            )
            return
        await interaction.response.defer()
        
        # Get active session data
        club_data, session = await _get_active_session(interaction)
        if not session:
            return
            
        due_date = session['due_date']
        
        embed = create_embed(
            title="Due date",
            description=f"This session is due on **{due_date}**." if due_date else "This session has no due date.",
            color_key="warning"
        )
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="session", description="Show current session details")
    @app_commands.guild_only()
    async def session_command(interaction: discord.Interaction):
        if not interaction.guild_id:
            await interaction.response.send_message(
                "This command only works in a Discord server, not in DMs.",
                ephemeral=True
            )
            return
        await interaction.response.defer()
        
        # Get active session data
        club_data, session = await _get_active_session(interaction)
        if not session:
            return
            
        book = session['book']
        
        fields = [
            {
                "name": "Book",
                "value": f"{book['title']}",
                "inline": True
            },
            {
                "name": "Author",
                "value": f"{book['author']}",
                "inline": True
            },
            {
                "name": "Due date",
                "value": session['due_date'] or "Not set",
                "inline": False
            }
        ]
        
        # Add discussion count if available
        if session.get('discussions') and len(session['discussions']) > 0:
            fields.append({
                "name": "Discussions",
                "value": f"{len(session['discussions'])} scheduled",
                "inline": True
            })
        
        embed = create_embed(
            title="Current session",
            color_key="info",
            fields=fields,
            footer="Happy reading."
        )
        await interaction.followup.send(embed=embed)

    @bot.tree.command(name="discussions", description="Show the session's discussion details")
    @app_commands.guild_only()
    async def discussions_command(interaction: discord.Interaction):
        if not interaction.guild_id:
            await interaction.response.send_message(
                "This command only works in a Discord server, not in DMs.",
                ephemeral=True
            )
            return
        await interaction.response.defer()
        
        # Get active session data
        club_data, session = await _get_active_session(interaction)
        if not session:
            return
            
        # Check if there are any discussions
        if not session.get('discussions') or len(session['discussions']) == 0:
            await interaction.followup.send("There are no discussions scheduled for this session.")
            return
            
        discussions = session['discussions']

        # Sort discussions by scheduled time
        discussions.sort(key=lambda x: x['scheduled_at'])

        # Create fields for each discussion
        fields = []
        for i, discussion in enumerate(discussions):
            formatted_when = to_discord_timestamp(discussion['scheduled_at'])
            fields.append({
                "name": f"Discussion {i+1}: {discussion['title']}",
                "value": f"**When**: {formatted_when}\n**Location**: {discussion.get('location') or 'TBD'}",
                "inline": False
            })
        
        embed = create_embed(
            title="Discussions",
            color_key="info",
            fields=fields,
            footer="Happy reading."
        )
        await interaction.followup.send(embed=embed)

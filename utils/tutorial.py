"""
Tutorial pages for /tutorial and /admin_tutorial, and the view that shows them
"""
import logging

import discord

from utils.constants import FAQ_URL
from utils.embeds import create_embed

logger = logging.getLogger("book_club_bot")

# Discord allows edits to a private reply for 15 minutes after the last click.
# A shorter timeout leaves time to disable the buttons.
TUTORIAL_TIMEOUT = 600

# Each page is a title and its text
MEMBER_PAGES = [
    (
        "Welcome to Kluvs",
        "Kluvs helps your book club keep track of its books, members and discussions. "
        "This short tour covers the basics.",
    ),
    (
        "Join a club",
        "Each club lives in its own channel. Go to your club's channel and use `/join` to become a member.\n\n"
        "You can use `/leave` there if you change your mind.",
    ),
    (
        "Follow the reading session",
        "A session is the book your club is reading now. Use these in your club's channel:\n"
        "• `/club` - Show the book club at a glance\n"
        "• `/session` - Show all session details\n"
        "• `/book` - Show current book details\n"
        "• `/due_date` - Show the session's due date",
    ),
    (
        "Take part in discussions",
        "Use `/discussions` to see when and where your club is meeting "
        "(times are shown in your own time zone).\n\n"
        "Discussions can also appear in this server's Discord events.",
    ),
    (
        "Need help?",
        "• `/usage` - See all the commands\n"
        "• `/support` - Ask in our community server\n"
        "• `/bug` - Report a problem\n"
        "• `/feedback` - Share an idea\n\n"
        f"You can also find answers in our [FAQ]({FAQ_URL}).",
    ),
]

ADMIN_PAGES = [
    (
        "Welcome, admin",
        "This tour takes you from an empty server to your club's first discussion. "
        "Use `/admin_help` to see all the admin commands.",
    ),
    (
        "Set up your server",
        "Go to the channel where you want your club and use `/setup`. "
        "It registers this server and creates the club, with you as its owner.\n\n"
        "To add discussions to Discord's events, the bot needs the **Manage Events** permission.",
    ),
    (
        "Add more clubs",
        "Each channel can have one club.\n"
        "• `/club_create` - Create a club in another channel\n"
        "• `/link_club` - Link a club you created on the Kluvs dashboard\n"
        "• `/club_update` - Rename a club or move it to another channel",
    ),
    (
        "Manage members",
        "Anyone who can use the club's channel can `/join`. To limit who joins, limit who can use the channel.\n"
        "• `/member_add` - Add someone yourself\n"
        "• `/member_remove` - Remove a member\n"
        "• `/member_role` - Make someone an admin, or a member again\n\n"
        "By default, Discord only shows admin commands to people with the **Manage Server** permission.",
    ),
    (
        "Run a reading session",
        "A club has one active session at a time.\n"
        "• `/session_create` - Pick a book and, if you like, a due date\n"
        "• `/session_update` - Change the due date or book\n"
        "• `/session_finish` - Finish the book and give readers credit\n\n"
        "Changing the book deletes the session's discussions.",
    ),
    (
        "Schedule discussions",
        "Use `/discussion_add` to schedule a discussion in the active session. It also creates a Discord event.\n"
        "• `/discussion_update` - Change a discussion\n"
        "• `/discussion_delete` - Delete a discussion\n"
        "• `/discussion_sync` - Create any missing Discord events",
    ),
    (
        "What members see",
        "Members use `/join`, `/session`, `/book`, `/due_date` and `/discussions` in the club's channel. "
        "They can take their own tour with `/tutorial`.",
    ),
]


class TutorialView(discord.ui.View):
    """Shows tutorial pages one at a time, with Prev and Next buttons."""

    def __init__(self, interaction: discord.Interaction, pages: list[tuple[str, str]]):
        super().__init__(timeout=TUTORIAL_TIMEOUT)
        self.interaction = interaction  # The latest one, used to edit the message on timeout
        self.pages = pages
        self.index = 0
        self._update_buttons()

    @property
    def embed(self) -> discord.Embed:
        title, text = self.pages[self.index]
        return create_embed(
            title=title,
            description=text,
            color_key="copper",
            footer=f"Page {self.index + 1} of {len(self.pages)}"
        )

    def _update_buttons(self):
        self.prev_button.disabled = self.index == 0
        self.next_button.disabled = self.index == len(self.pages) - 1

    async def _turn_page(self, interaction: discord.Interaction, step: int):
        self.interaction = interaction
        self.index = min(max(self.index + step, 0), len(self.pages) - 1)
        self._update_buttons()
        await interaction.response.edit_message(embed=self.embed, view=self)

    @discord.ui.button(label="Prev", style=discord.ButtonStyle.secondary)
    async def prev_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._turn_page(interaction, -1)

    @discord.ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def next_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._turn_page(interaction, 1)

    async def on_timeout(self):
        self.prev_button.disabled = self.next_button.disabled = True
        try:
            await self.interaction.edit_original_response(view=self)
        except discord.HTTPException:
            # Expected if the user dismissed the message
            logger.info("Tutorial buttons not disabled after the timeout.")


async def send_tutorial(interaction: discord.Interaction, pages: list[tuple[str, str]]):
    """Replies with the first page, shown only to the person who ran the command."""
    view = TutorialView(interaction, pages)
    await interaction.response.send_message(embed=view.embed, view=view, ephemeral=True)

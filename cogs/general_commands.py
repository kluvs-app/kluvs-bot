"""
General commands (help, tutorial, usage, support, donate, bug, feedback)
"""
import os

import aiohttp
import discord

from utils.constants import BOT_ID, FAQ_SETUP_URL, FAQ_URL
from utils.embeds import create_embed
from utils.tutorial import MEMBER_PAGES, send_tutorial


class BugReportModal(discord.ui.Modal, title='Report a bug'):
    issue_title = discord.ui.TextInput(
        label='Title',
        placeholder='Brief description of the bug',
        max_length=100
    )
    steps = discord.ui.TextInput(
        label='What happened?',
        style=discord.TextStyle.paragraph,
        placeholder='What you did, what you expected, and what happened instead',
        max_length=1000
    )

    async def on_submit(self, interaction: discord.Interaction):
        embed = create_embed(
            title=f"Bug report: {self.issue_title.value}",
            description=self.steps.value,
            color_key="error"
        )
        embed.add_field(
            name="Reported by",
            value=f"{interaction.user.name} (ID: {interaction.user.id})",
            inline=True
        )
        embed.add_field(
            name="Server",
            value=interaction.guild.name if interaction.guild else "DM",
            inline=True
        )

        webhook_url = os.getenv("BUG_WEBHOOK_URL")
        async with aiohttp.ClientSession() as session:
            webhook = discord.Webhook.from_url(webhook_url, session=session)
            await webhook.send(embed=embed, thread_name=self.issue_title.value)

        view = discord.ui.View()
        channel_url = os.getenv("BUG_CHANNEL_URL")
        if channel_url:
            view.add_item(discord.ui.Button(label="Go to #bug-reports", url=channel_url))

        await interaction.response.send_message(
            "Thanks for the bug report. You can follow up in the community server.",
            view=view,
            ephemeral=True
        )


class FeedbackModal(discord.ui.Modal, title='Send feedback'):
    topic = discord.ui.TextInput(
        label='Topic',
        placeholder='What is your feedback about?',
        max_length=100
    )
    feedback = discord.ui.TextInput(
        label='Your feedback',
        style=discord.TextStyle.paragraph,
        placeholder='Share your thoughts',
        max_length=1000
    )

    async def on_submit(self, interaction: discord.Interaction):
        embed = create_embed(
            title=f"Feedback: {self.topic.value}",
            description=self.feedback.value,
            color_key="info"
        )
        embed.add_field(
            name="Submitted by",
            value=f"{interaction.user.name} (ID: {interaction.user.id})",
            inline=True
        )
        embed.add_field(
            name="Server",
            value=interaction.guild.name if interaction.guild else "DM",
            inline=True
        )

        webhook_url = os.getenv("FEEDBACK_WEBHOOK_URL")
        async with aiohttp.ClientSession() as session:
            webhook = discord.Webhook.from_url(webhook_url, session=session)
            await webhook.send(embed=embed, thread_name=self.topic.value)

        view = discord.ui.View()
        channel_url = os.getenv("FEEDBACK_CHANNEL_URL")
        if channel_url:
            view.add_item(discord.ui.Button(label="Go to #feedback", url=channel_url))

        await interaction.response.send_message(
            "Thanks for the feedback. You can follow up in the community server.",
            view=view,
            ephemeral=True
        )


def setup_general_commands(bot):
    """
    Setup general commands for the bot

    Args:
        bot: The bot instance
    """
    @bot.tree.command(name="help", description="Show help prompt")
    async def help_command(interaction: discord.Interaction):
        embed = create_embed(
            title="Getting started with Kluvs",
            description="Welcome to Kluvs. Here's how to get going with your book club.",
            color_key="info"
        )

        embed.add_field(
            name="New to this server?",
            value="Use `/join` to join the book club, then `/session` to see the current book.\n\nTake a quick tour with `/tutorial`. `/usage` lists all the commands.",
            inline=False
        )

        embed.add_field(
            name="Server admin?",
            value=f"Use `/setup` to create a book club. `/admin_tutorial` shows you around, and here's a [setup guide]({FAQ_SETUP_URL}).",
            inline=False
        )

        embed.add_field(
            name="Questions?",
            value=f"Find answers in our [FAQ]({FAQ_URL}).",
            inline=False
        )

        embed.set_footer(text="Happy reading.")
        await interaction.response.send_message(embed=embed)

    @bot.tree.command(name="tutorial", description="Take a quick tour of Kluvs")
    async def tutorial_command(interaction: discord.Interaction):
        await send_tutorial(interaction, MEMBER_PAGES)

    @bot.tree.command(name="usage", description="Show all available commands")
    async def usage_command(interaction: discord.Interaction):
        embed = create_embed(
            title="Kluvs commands",
            description="Here are all the commands available to you.",
            color_key="info"
        )

        embed.add_field(
            name="Reading",
            value="• `/club` - Show the book club at a glance\n"
                  "• `/session` - Show all session details\n"
                  "• `/book` - Show current book details\n"
                  "• `/due_date` - Show the session's due date\n"
                  "• `/discussions` - Show the session's discussion details",
            inline=False
        )

        embed.add_field(
            name="Members",
            value="• `/join` - Join the book club in the current channel\n"
                  "• `/leave` - Leave the book club in the current channel",
            inline=False
        )

        embed.add_field(
            name="Help",
            value="• `/tutorial` - Take a quick tour of Kluvs",
            inline=False
        )

        embed.add_field(
            name="Admins",
            value="Use `/admin_help` to see the admin commands, or `/admin_tutorial` for a tour.",
            inline=False
        )

        embed.set_footer(text="Use / to access all commands")
        await interaction.response.send_message(embed=embed)

    @bot.tree.command(name="support", description="Get support for Kluvs")
    async def support_command(interaction: discord.Interaction):
        embed = create_embed(
            title="Community support",
            description="Need help? Ask in our community server.",
            color_key="info"
        )
        view = discord.ui.View()
        community_url = "https://discord.gg/rCvpNB5pft"
        view.add_item(discord.ui.Button(label="Join the community", url=community_url))
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @bot.tree.command(name="donate", description="Support the Kluvs project")
    async def donate_command(interaction: discord.Interaction):
        embed = create_embed(
            title="Support Kluvs",
            description="Kluvs is an indie project, and your support helps keep it running. Thank you.",
            color_key="royal"
        )
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Buy Me a Coffee", url="https://buymeacoffee.com/kluvs"))
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @bot.tree.command(name="vote", description="Vote for Kluvs on top.gg")
    async def vote_command(interaction: discord.Interaction):
        embed = create_embed(
            title="Vote for Kluvs",
            description="Your vote on top.gg helps more book clubs find Kluvs. Thank you.",
            color_key="royal"
        )
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Vote on top.gg", url=f"https://top.gg/bot/{BOT_ID}"))
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @bot.tree.command(name="bug", description="Report a bug to the Kluvs team")
    async def bug_command(interaction: discord.Interaction):
        await interaction.response.send_modal(BugReportModal())

    @bot.tree.command(name="feedback", description="Send feedback to the Kluvs team")
    async def feedback_command(interaction: discord.Interaction):
        await interaction.response.send_modal(FeedbackModal())

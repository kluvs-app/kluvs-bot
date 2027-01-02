"""
Core BookClubBot class, simplified to handle initialization and base setup
"""
import os
import sys
import discord
import logging
from logging.handlers import TimedRotatingFileHandler
from discord.ext import commands

from config import BotConfig
from api import BookClubAPI
from services.openai_service import OpenAIService
from utils.errors import handle_command_error
from utils.monitoring import init_sentry, report_error
from events.message_handler import setup_message_handlers
from utils.schedulers import setup_scheduled_tasks

class BookClubBot(commands.Bot):
    """Main bot class"""
    def __init__(self):
        intents = discord.Intents.all()
        super().__init__(command_prefix='!', intents=intents)

        # Setup logging
        self.setup_logging()
        self.logger.info("BookClubBot initialization started")
        
        # Load configuration
        self.config = BotConfig()
        init_sentry(self.config.SENTRY_DSN, self.config.ENV)
        
        # Initialize services
        self.api = BookClubAPI(self.config.SUPABASE_URL, self.config.SUPABASE_KEY)
        self.openai_service = OpenAIService(self.config.KEY_OPENAI)
        
        # Register cogs
        self.load_cogs()
        
        # Setup message handlers
        setup_message_handlers(self)

    async def setup_hook(self):
        """Setup hook called when bot is being prepared to connect"""
        # ============================================================
        # DEV ONLY - REMOVE BEFORE PRODUCTION
        # Syncs commands instantly to the test guild, bypassing the
        # 1-hour global command cache for rapid iteration.
        # Requires TEST_GUILD_ID in your .env file.
        # ============================================================
        test_guild_id = os.getenv("TEST_GUILD_ID")
        if self.config.ENV == "dev" and test_guild_id:
            test_guild = discord.Object(id=int(test_guild_id))
            self.tree.copy_global_to(guild=test_guild)
            await self.tree.sync(guild=test_guild)
            self.logger.info("Commands synced to the test server only. [guild=%s]", test_guild.id)
        else:
            await self.tree.sync()
        # ============================================================
        setup_scheduled_tasks(self)
        self.loop.create_task(self.print_nickname())
        self.tree.on_error = self.on_command_error # Set up global error handler
        self.logger.info("Command error handler registered")
    
    async def print_nickname(self):
        """Print nickname once bot is ready"""
        await self.wait_until_ready()
        for guild in self.guilds:
            nickname = guild.me.nick or guild.me.name
            self.logger.info("Running as '%s'. [guild=%s]", nickname, guild.id)

    def load_cogs(self):
        """Load all command cogs"""
        from cogs.general_commands import setup_general_commands
        from cogs.session_commands import setup_session_commands
        from cogs.admin_commands import setup_admin_commands
        from cogs.member_commands import setup_member_commands

        # Setup commands directly on the command tree
        setup_general_commands(self)
        setup_session_commands(self)
        setup_admin_commands(self)
        setup_member_commands(self)

        self.logger.info("All commands loaded")

    def setup_logging(self):
        """Log to the console and to logs/bot.log, which starts a new file every day"""
        os.makedirs('logs', exist_ok=True)
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

        file_handler = TimedRotatingFileHandler('logs/bot.log', when='midnight', backupCount=30, encoding='utf-8')
        file_handler.setFormatter(formatter)
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)

        self.logger = logging.getLogger('book_club_bot')
        self.logger.setLevel(logging.INFO)
        self.logger.addHandler(file_handler)
        self.logger.addHandler(console_handler)
        # discord.py already logs to the console
        logging.getLogger('discord').addHandler(file_handler)
        self.logger.info("Logging system initialized")

    async def on_app_command_completion(self, interaction, command):
        """Log every command that ran"""
        self.logger.info(
            "Command finished. [command=%s guild=%s channel=%s user=%s]",
            command.qualified_name, interaction.guild_id, interaction.channel_id, interaction.user.id
        )

    async def on_command_error(self, interaction, error):
        """Handle errors that application commands didn't handle themselves"""
        await handle_command_error(interaction, error)

    async def on_error(self, event, *args, **kwargs):
        """Handle errors in events"""
        self.logger.exception("Event handler failed. [event=%s]", event)
        report_error(sys.exc_info()[1], event=event)

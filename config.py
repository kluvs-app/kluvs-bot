"""
Configuration module for the bot
"""
import logging
import os
from dotenv import load_dotenv

logger = logging.getLogger("book_club_bot")

class BotConfig:
    """Configuration class to handle environment variables and settings"""
    def __init__(self):
        load_dotenv(override=True)
        
        # Environment detection
        self.ENV = os.getenv("ENV")
        if self.ENV == "dev":
            logger.info("Running in development mode")
            self.TOKEN = os.getenv("DEV_TOKEN")
            self.SUPABASE_URL = os.getenv("DEV_SUPABASE_URL")
            self.SUPABASE_KEY = os.getenv("DEV_SUPABASE_KEY")
        else:
            self.TOKEN = os.getenv("TOKEN")
            self.SUPABASE_URL = os.getenv("SUPABASE_URL")
            self.SUPABASE_KEY = os.getenv("SUPABASE_KEY")
        
        # API Keys
        self.KEY_OPENAI = os.getenv("KEY_OPEN_AI")
        self.SENTRY_DSN = os.getenv("SENTRY_DSN")
        
        # Print debug information
        self._log_settings()
        
        # Validate configuration
        self._validate()
    
    def _log_settings(self):
        """Log which settings are present"""
        logger.info("TOKEN: %s", "SET" if self.TOKEN else "NOT SET")
        logger.info("KEY_OPENAI: %s", "SET" if self.KEY_OPENAI else "NOT SET")
        logger.info("SENTRY_DSN: %s", "SET" if self.SENTRY_DSN else "NOT SET")
    
    def _validate(self):
        """Validate that required configuration is present"""
        if not self.TOKEN:
            raise ValueError("[ERROR] TOKEN environment variable is not set.")
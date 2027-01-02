"""
Tests for configuration module
"""
import unittest
from unittest.mock import patch, MagicMock
import os

from config import BotConfig

class TestBotConfig(unittest.TestCase):
    """Test cases for BotConfig class"""

    def setUp(self):
        """Set up test environment variables"""
        # Save original environment
        self.original_env = os.environ.copy()
        
    def tearDown(self):
        """Restore original environment"""
        # Restore original environment
        os.environ.clear()
        os.environ.update(self.original_env)

    @patch('config.load_dotenv')  # Prevents .env file loading
    @patch.dict(os.environ, {     # Sets mock environment variables
        "ENV": "dev",
        "DEV_TOKEN": "dev_test_token",
        "TOKEN": "prod_test_token",
        "DEV_SUPABASE_URL": "dev_test_url",
        "DEV_SUPABASE_KEY": "dev_test_key",
        "SUPABASE_URL": "prod_test_url",
        "SUPABASE_KEY": "prod_test_key"
    }, clear=True)
    def test_init_development_mode(self, mock_load_dotenv):
        """Test complete development mode configuration"""
        # Prevent .env file loading
        mock_load_dotenv.return_value = True

        with self.assertLogs("book_club_bot", level="INFO") as logs:
            config = BotConfig()

        # Verify dev mode settings
        self.assertEqual(config.ENV, "dev")
        self.assertEqual(config.TOKEN, "dev_test_token")
        self.assertEqual(config.SUPABASE_URL, "dev_test_url")
        self.assertEqual(config.SUPABASE_KEY, "dev_test_key")

        # Verify debug output was printed
        self.assertIn("Running in development mode", [r.getMessage() for r in logs.records])

    @patch('config.load_dotenv')
    @patch.dict(os.environ, {
        "ENV": "dev",
        "DEV_TOKEN": "dev_test_token"
    }, clear=True)
    def test_init_development_mode_duplicate(self, mock_load_dotenv):
        """Test configuration initialization in development mode (second variant)"""
        # Prevent .env file loading
        mock_load_dotenv.return_value = True

        with self.assertLogs("book_club_bot", level="INFO") as logs:
            config = BotConfig()

        # Verify dev mode settings
        self.assertEqual(config.ENV, "dev")
        self.assertEqual(config.TOKEN, "dev_test_token")

        # Verify debug output
        self.assertIn("Running in development mode", [r.getMessage() for r in logs.records])

    @patch('config.load_dotenv')
    def test_init_missing_token(self, mock_load_dotenv):
        """Test that the bot won't start without the token for its environment"""
        for env in ({"DEV_TOKEN": "dev_test_token"}, {"ENV": "dev", "TOKEN": "prod_test_token"}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                with self.assertRaises(ValueError) as context:
                    BotConfig()
                self.assertIn("TOKEN environment variable is not set", str(context.exception))

    @patch('config.load_dotenv')
    @patch.dict(os.environ, {
        "TOKEN": "test_token",
        "SUPABASE_URL": "test_url",
        "SUPABASE_KEY": "test_key"
    }, clear=True)
    def test_log_settings(self, mock_load_dotenv):
        """Test which settings are reported as present, without their values"""
        with self.assertLogs("book_club_bot", level="INFO") as logs:
            BotConfig()

        self.assertEqual(
            [r.getMessage() for r in logs.records],
            ["TOKEN: SET", "SENTRY_DSN: NOT SET"]
        )

if __name__ == '__main__':
    unittest.main()
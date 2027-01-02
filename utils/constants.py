"""
Constants used throughout the bot
"""
from discord import Color

# Bot identity
BOT_ID = "1327360422294192199"

# Config variables
SCHEDULED_MESSAGE_HOUR = 17  # Hour to send sceheduled message
SCHEDULED_MESSAGE_PERCENTAGE = 0.25  # Chance to send scheduled messages
GREETING_MESSAGE_PERCENTAGE = 0.4  # Chance to send greeting on mention
REACT_TO_MENTION_PERCENTAGE = 0.5  # Chance to react to messages
REACT_TO_RANDOM_PERCENTAGE = 0.3  # Chance to react to random messages

# Color schemes for different embed types
COLORS = {
    "success": Color.green(),
    "info": Color.blue(),
    "warning": Color.yellow(),
    "error": Color.red(),
    "purp": Color.purple(),
    "royal": Color.gold(),
    "misc": Color.teal(),
    "blank": Color.dark_grey()
}

# Message templates
GREETINGS = ['I am Kluvs', '👀', 'Let\'s get reading!']
REACTIONS = ['⚡️', '👽', '🍄', '🌙', '🔥', '👾', '🦉', '🐺', '🍁']

# Daily reading reminders
READING_REMINDERS = [
    'Try to read a minimum of 10 pages per day!',
    'Have you read today?',
    'How many pages have you read today?',
    'If you read 20 minutes a day, you would have read 1.8 million words in a year.',
    'Have you been reading? I\'m watching 🦉',
    'Books are portals to new worlds—have you stepped through one today? 🌍',
    'A chapter a day keeps the boredom away!',
    'Remember, even one page is progress! 📖',
    'Reading expands your mind. What did you learn today?',
    'Take a moment to escape reality with a book!',
    'A few pages a day builds a lifetime of knowledge.',
    'Consistency is key! 💪 Keep turning those pages.',
    'Your book is waiting for you—don\'t keep it lonely!',
    'Reading is self-care. ☯️ Take some time for yourself today!',
    'Every page you read brings you closer to your goal. 🎯'
]

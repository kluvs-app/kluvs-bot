"""
Constants used throughout the bot
"""
from discord import Color

# Bot identity
BOT_ID = "1327360422294192199"

# Public FAQ. The anchors are kept stable in kluvs-frontend's faq.ts
FAQ_URL = "https://kluvs.com/faq"
FAQ_SETUP_URL = f"{FAQ_URL}#discord-get-started"
# The <> stops Discord from adding a link preview
_NO_CLUB_LINK = f"[Learn more](<{FAQ_URL}#bot-no-club-in-channel>)"
_NOT_ADMIN_LINK = f"[Learn more](<{FAQ_URL}#cant-use-admin-commands>)"

# Error messages used by several commands
NO_CLUB_HERE = "There's no book club in this channel yet."
NO_CLUB_HERE_NEXT_STEP = f"An admin can create one with `/setup`. {_NO_CLUB_LINK}"
NO_CLUB_IN_THAT_CHANNEL = f"There's no book club in that channel. {_NO_CLUB_LINK}"
NOT_CLUB_ADMIN = f"You need to be a club admin or owner to do that. {_NOT_ADMIN_LINK}"

# Config variables
SCHEDULED_MESSAGE_HOUR = 17  # Hour to send sceheduled message
SCHEDULED_MESSAGE_PERCENTAGE = 0.25  # Chance to send scheduled messages
GREETING_MESSAGE_PERCENTAGE = 0.4  # Chance to send greeting on mention
REACT_TO_MENTION_PERCENTAGE = 0.5  # Chance to react to messages

# Color schemes for different embed types
COLORS = {
    "success": Color.green(),
    "info": Color.blue(),
    "warning": Color.yellow(),
    "error": Color.red(),
    "purp": Color.purple(),
    "royal": Color.gold(),
    "misc": Color.teal(),
    "copper": Color(0xD16D30),  # --kluvs-primary in the design system
    "blank": Color.dark_grey()
}

# Message templates
GREETINGS = ["Hi, I'm Kluvs.", "Let's get reading."]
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

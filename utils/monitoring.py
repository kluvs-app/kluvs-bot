"""
Sentry error reporting. Everything here is a no-op when SENTRY_DSN isn't set.
"""
import re

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration

from version import __version__

# Request errors quote the URL they called, and its query can hold Discord IDs or search text.
_URL_QUERY_RE = re.compile(r"\?[^\s'\")]+")


def _scrub(event, hint):
    """Removes URL queries from the error messages."""
    for exception in event.get("exception", {}).get("values", []):
        if exception.get("value"):
            exception["value"] = _URL_QUERY_RE.sub("?[removed]", exception["value"])
    return event


def init_sentry(dsn, env):
    """Turns on error reporting. Only errors passed to report_error, and crashes, are sent."""
    if not dsn:
        return
    sentry_sdk.init(
        dsn=dsn,
        environment="development" if env == "dev" else "production",
        release=f"kluvs-bot@{__version__}",
        server_name="kluvs-bot",
        before_send=_scrub,
        # Log lines hold user IDs, so they stay out of Sentry.
        disabled_integrations=[LoggingIntegration()],
        # Leaves out the OpenAI integration, which would record prompts and responses.
        auto_enabling_integrations=False,
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_headers": {"request": {"mode": "off"}},
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "stack_frame_variables": False,
        },
    )


def report_error(error, **tags):
    """Sends an unexpected error to Sentry. Tags must never hold names or message text."""
    with sentry_sdk.new_scope() as scope:
        for key, value in tags.items():
            scope.set_tag(key, value)
        scope.capture_exception(error)

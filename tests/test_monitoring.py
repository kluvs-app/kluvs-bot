"""
Tests for Sentry error reporting
"""
import json
import logging
import unittest
from unittest.mock import patch

import sentry_sdk
from sentry_sdk.transport import Transport

from utils.monitoring import init_sentry, report_error


class _FakeTransport(Transport):
    """Keeps events instead of sending them."""
    events = []

    def capture_envelope(self, envelope):
        event = envelope.get_event()
        if event:
            self.events.append(event)


class TestMonitoring(unittest.TestCase):
    def tearDown(self):
        sentry_sdk.get_global_scope().set_client(None)
        _FakeTransport.events.clear()

    def test_off_without_a_dsn(self):
        with patch("utils.monitoring.sentry_sdk.init") as mock_init:
            init_sentry(None, "dev")
        mock_init.assert_not_called()
        report_error(ValueError("x"))  # Must not raise

    def test_reports_without_personal_data(self):
        real_init = sentry_sdk.init
        with patch("utils.monitoring.sentry_sdk.init", lambda **kw: real_init(transport=_FakeTransport, **kw)):
            init_sentry("https://key@example.com/1", "dev")

        logging.getLogger("book_club_bot").warning("Member joined. [user=67890]")
        try:
            raise ValueError("failed for url: /functions/v1/member?discord_id=12345")
        except ValueError as e:
            report_error(e, command="join", guild_id=888)

        self.assertEqual(len(_FakeTransport.events), 1)
        event = _FakeTransport.events[0]
        self.assertEqual(event["environment"], "development")
        self.assertEqual(event["tags"]["command"], "join")
        self.assertNotIn("user", event)
        frames = event["exception"]["values"][0]["stacktrace"]["frames"]
        self.assertFalse(any("vars" in frame for frame in frames))
        self.assertEqual(
            event["exception"]["values"][0]["value"],
            "failed for url: /functions/v1/member?[removed]"
        )
        self.assertNotIn("67890", json.dumps(event.get("breadcrumbs", {})))


if __name__ == "__main__":
    unittest.main()

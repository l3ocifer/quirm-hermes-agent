"""No-network runtime acceptance for the pinned Hermes build and Homelab adapter."""

import json
import os
import sqlite3
from contextlib import closing
import unittest
from unittest.mock import patch

import httpx

from gateway.config import GatewayConfig, Platform, PlatformConfig
from hermes_cli.version_info import get_version_info
from plugins.platforms.bluebubbles.adapter import BlueBubblesAdapter
from plugins.platforms.bluebubbles.gateway_env import ENV_OVERRIDES

PROXY = "http://bluebubbles-proxy.agents-shared.svc.cluster.local:8080"
SYNTHETIC_AUTH = "mock-" + "transport-token"
TEST_ENV = {
    "AGENT_ID": "sancho",
    "BLUEBUBBLES_PROXY_URL": PROXY,
    "BLUEBUBBLES_API_KEY": SYNTHETIC_AUTH,
    "BLUEBUBBLES_PASSWORD": "mock-webhook-password",
    "BLUEBUBBLES_HOME_CHANNEL": "tester@example.invalid",
}


class HermesRelease(unittest.IsolatedAsyncioTestCase):
    def test_release_stamp_and_session_store(self):
        self.assertEqual(get_version_info().derived_version, "1.0.2")
        self.assertGreaterEqual(sqlite3.sqlite_version_info, (3, 51, 3))
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE smoke USING fts5(text)")

    def test_proxy_environment_selects_platform_without_direct_server(self):
        with patch.dict(os.environ, {**TEST_ENV, "BLUEBUBBLES_SERVER_URL": ""}):
            config = GatewayConfig()
            for step in ENV_OVERRIDES:
                step(config)
            platform = config.platforms[Platform.BLUEBUBBLES]
            self.assertTrue(platform.enabled)
            self.assertEqual(platform.extra.get("proxy_url"), PROXY)
            self.assertTrue(BlueBubblesAdapter(platform)._proxy_configured())
            self.assertEqual(platform.home_channel.chat_id, "tester@example.invalid")

    async def test_send_uses_proxy_and_does_not_report_a_filter_as_sent(self):
        seen = []

        def transport(request):
            seen.append(request)
            status = "sent" if len(seen) == 1 else "filtered"
            return httpx.Response(200, json={"status": status})

        with patch.dict(os.environ, TEST_ENV):
            adapter = BlueBubblesAdapter(PlatformConfig(extra={"server_url": "https://direct.invalid"}))
            async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as adapter.client:
                first = await adapter.send("operator-home", "Example first contact")
                second = await adapter.send("any;-;tester@example.invalid", "Example filtered")
                attachment = await adapter.send_document("operator-home", "/does-not-exist")
        self.assertTrue(first.success)
        self.assertFalse(second.success)
        self.assertIn("filtered", second.error)
        self.assertFalse(attachment.success)
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0].url, httpx.URL(PROXY + "/imessage/sancho/send"))
        self.assertEqual(seen[0].headers["Authorization"], f"Bearer {SYNTHETIC_AUTH}")
        self.assertEqual(json.loads(seen[0].content),
                         {"text": "Example first contact", "to": "tester@example.invalid"})

    async def test_proxy_missing_key_fails_closed_with_a_direct_endpoint_present(self):
        env = {**TEST_ENV, "BLUEBUBBLES_API_KEY": ""}
        with patch.dict(os.environ, env):
            adapter = BlueBubblesAdapter(PlatformConfig(extra={"server_url": "https://direct.invalid"}))
            with patch("plugins.platforms.bluebubbles.adapter.httpx.AsyncClient") as client:
                self.assertFalse(await adapter.connect())
                self.assertFalse((await adapter.send("operator-home", "Example")).success)
                client.assert_not_called()

    async def test_direct_compatibility_keeps_strict_matching_and_first_contact(self):
        no_proxy = {**TEST_ENV, "BLUEBUBBLES_PROXY_URL": "", "BLUEBUBBLES_API_KEY": ""}
        with patch.dict(os.environ, no_proxy):
            adapter = BlueBubblesAdapter(PlatformConfig())
            # The same handle belongs to a group but there is no exact DM chat identifier.
            with patch.object(adapter, "_api_post", return_value={"data": [
                {"chatIdentifier": "some-group", "guid": "any;+;wrong-group",
                 "participants": [{"address": "tester@example.invalid"}]},
            ]}):
                self.assertEqual(await adapter._resolve_chat_guid("tester@example.invalid"),
                                 "any;-;tester@example.invalid")
                self.assertEqual(await adapter._resolve_chat_guid("operator-home"),
                                 "any;-;tester@example.invalid")


if __name__ == "__main__":
    unittest.main()

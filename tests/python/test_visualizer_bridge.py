"""Check telemetry stream disconnect handling without a live simulator."""
import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from scripts import visualizer_server as bridge


class ReconnectTests(unittest.IsolatedAsyncioTestCase):
    async def test_eof_releases_writer_before_delayed_retry(self):
        reader = AsyncMock()
        reader.readline.return_value = b""
        writer = MagicMock()
        writer.wait_closed = AsyncMock()
        connect = AsyncMock(side_effect=[(reader, writer), asyncio.CancelledError])
        pause = AsyncMock()

        async def check_idle(delay):
            self.assertEqual(delay, 1.0)
            self.assertIsNone(bridge.ada_writer)
            writer.close.assert_called_once_with()
            writer.wait_closed.assert_awaited_once_with()

        pause.side_effect = check_idle
        with (
            patch.object(bridge, "ada_writer", None),
            patch.object(bridge.asyncio, "open_connection", connect),
            patch.object(bridge.asyncio, "sleep", pause),
            self.assertRaises(asyncio.CancelledError),
        ):
            await bridge.connect_to_ada()
        pause.assert_awaited_once_with(1.0)
        self.assertEqual(connect.await_count, 2)


class BrowserReadTests(unittest.IsolatedAsyncioTestCase):
    async def test_multiple_complete_messages_are_forwarded_in_read_order(self):
        reader = AsyncMock()
        reader.readline.side_effect = [
            b"GET / HTTP/1.1\r\n",
            b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n",
            b"\r\n",
        ]
        def browser_frame(message):
            body = message.encode()
            key = b"test"
            return bytes((0x81, 0x80 | len(body))) + key + bytes(
                byte ^ key[i % 4] for i, byte in enumerate(body)
            )

        payload = b"".join(browser_frame(message) for message in (
            "status one", "", "status two", "status three"
        ))
        reader.read.side_effect = [payload[:-3], payload[-3:], b""]
        browser = MagicMock()
        browser.drain = AsyncMock()
        ada = MagicMock()
        ada.drain = AsyncMock()
        ada.is_closing.return_value = False

        with patch.object(bridge, "ada_writer", ada), patch.object(bridge, "connected_clients", set()):
            await bridge.handle_ws_client(reader, browser)
            self.assertEqual(bridge.connected_clients, set())
        self.assertEqual(
            [call.args[0] for call in ada.write.call_args_list],
            [b"status one\n", b"status two\n", b"status three\n"],
        )

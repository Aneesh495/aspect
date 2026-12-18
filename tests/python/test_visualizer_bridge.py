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

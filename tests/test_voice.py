import asyncio
import io
import math
import struct
import unittest
import wave

from aiohttp import web
from aiohttp.test_utils import TestServer

from matador import Bot

try:
    from aiortc import RTCPeerConnection, RTCSessionDescription
    from aiortc.mediastreams import MediaStreamError
except ImportError:
    RTCPeerConnection = None


def tone(seconds, rate=22050):
    # A mono file at another rate, so that it has to be converted.
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        tenth = b"".join(
            struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * n / rate))) for n in range(rate // 10)
        )
        out.writeframes(tenth * round(seconds * 10))
    file.seek(0)
    return file


@unittest.skipUnless(RTCPeerConnection, "needs matador-chat[voice]")
class Voice(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.left, self.loud, self.frames, self.peers, self.tasks = [], 0, 0, [], []
        app = web.Application()
        app.router.add_put("/api/v1/voice/{channel}", self.join)
        app.router.add_delete("/api/v1/voice", self.leave)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.bot = Bot("secret", url=f"http://localhost:{server.port}")
        self.bot.dispatch({"t": "READY", "d": {"me": {"id": "1"}}})
        self.addAsyncCleanup(self.close_peers)
        self.addAsyncCleanup(self.bot.close)

    async def close_peers(self):
        for peer in self.peers:
            await peer.close()
        for task in self.tasks:
            task.cancel()  # a track that never connected does not end by itself
        await asyncio.gather(*self.tasks, return_exceptions=True)

    async def join(self, request):
        if request.match_info["channel"] == "refused":
            return web.json_response({"code": "forbidden"}, status=403)
        peer = RTCPeerConnection()
        self.peers.append(peer)
        peer.on("track", lambda track: self.tasks.append(asyncio.create_task(self.listen(track))))
        await peer.setRemoteDescription(RTCSessionDescription((await request.json())["offer"], "offer"))
        await peer.setLocalDescription(await peer.createAnswer())
        return web.json_response({"answer": peer.localDescription.sdp, "state": {"seat": len(self.peers)}})

    async def leave(self, request):
        self.left.append(request.query.get("seat"))
        return web.Response(status=204)

    async def listen(self, track):
        try:
            while True:
                frame = await track.recv()
                self.frames += 1
                samples = memoryview(bytes(frame.planes[0])).cast("h")
                self.loud += max(samples) > 6000
        except MediaStreamError:
            pass

    async def test_play_is_heard_and_takes_as_long_as_the_sound(self):
        async with await self.bot.voice.connect("5") as call:
            await asyncio.sleep(0.3)
            self.assertEqual(self.loud, 0)
            start = asyncio.get_running_loop().time()
            await call.play(tone(1))
            self.assertAlmostEqual(asyncio.get_running_loop().time() - start, 1, delta=0.3)
            self.assertFalse(call.playing)
            await asyncio.sleep(0.3)
            self.assertAlmostEqual(self.loud, 50, delta=8)
        self.assertTrue(call.ended)
        self.assertEqual(self.left, ["1"])
        with self.assertRaises(RuntimeError):
            await call.play(tone(1))

    async def test_stop_replace_and_cancel(self):
        call = await self.bot.voice.connect("5")
        first = asyncio.create_task(call.play(tone(30)))
        await asyncio.sleep(0.2)
        second = asyncio.create_task(call.play(tone(30)))
        await asyncio.wait_for(first, 2)
        self.assertTrue(call.playing)
        call.stop()
        await asyncio.wait_for(second, 2)
        third = asyncio.create_task(call.play(tone(30)))
        await asyncio.sleep(0.2)
        third.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await third
        self.assertFalse(call.playing or call.ended)

    async def test_a_bad_file_does_not_end_the_call(self):
        call = await self.bot.voice.connect("5")
        with self.assertRaises(FileNotFoundError):
            await call.play("does-not-exist.mp3")
        with self.assertRaises(Exception):
            await call.play(io.BytesIO(b"this is not sound"))
        self.assertFalse(call.playing or call.ended)
        await call.play(tone(0.1))

    async def test_being_disconnected_stops_the_sound(self):
        call = await self.bot.voice.connect("5")
        playing = asyncio.create_task(call.play(tone(30)))
        await asyncio.sleep(0.1)
        self.bot.dispatch({"t": "VOICE_END", "d": {"channel_id": "5", "user_id": "2"}})
        self.assertFalse(call.ended)
        self.bot.dispatch({"t": "VOICE_END", "d": {"channel_id": "5", "user_id": "1"}})
        await asyncio.wait_for(call.wait_ended(), 2)
        await asyncio.wait_for(playing, 2)
        self.assertEqual(self.left, [])

    async def move(self, *channels):
        for channel in channels:
            self.bot.dispatch({"t": "VOICE_MOVE", "d": {"channel_id": channel}})
        call, = self.bot.voice._calls
        while call._moving:
            await asyncio.sleep(0.01)

    async def test_moving_keeps_playing(self):
        call = await self.bot.voice.connect("5")
        playing = asyncio.create_task(call.play(tone(2)))
        await asyncio.sleep(0.3)
        await asyncio.wait_for(self.move("6", "6"), 5)
        self.bot.dispatch({"t": "VOICE_END", "d": {"channel_id": "5", "user_id": "1"}})
        self.assertEqual((call.channel, call.seat, call.ended, len(self.peers)), ("6", 2, False, 2))
        await asyncio.wait_for(playing, 4)
        await asyncio.sleep(0.3)
        self.assertAlmostEqual(self.loud, 100, delta=15)
        await asyncio.wait_for(self.move("7", "5"), 5)
        self.assertEqual((call.channel, call.ended), ("5", False))
        await asyncio.wait_for(call.play(tone(0.5)), 2)
        self.bot.dispatch({"t": "VOICE_END", "d": {"channel_id": "5", "user_id": "1"}})
        await asyncio.wait_for(call.wait_ended(), 2)

    async def test_moving_to_no_channel_ends_the_call(self):
        call = await self.bot.voice.connect("5")
        self.bot.dispatch({"t": "VOICE_MOVE", "d": {"channel_id": None}})
        await asyncio.wait_for(call.wait_ended(), 2)
        self.assertEqual((len(self.peers), self.left), (1, []))

    async def test_a_refused_move_keeps_the_call(self):
        call = await self.bot.voice.connect("5")
        with self.assertLogs("matador", "WARNING"):
            await asyncio.wait_for(self.move("refused"), 5)
        self.assertEqual((call.channel, call.seat, call.ended), ("5", 1, False))
        await call.play(tone(0.5))
        await asyncio.sleep(0.3)
        self.assertGreater(self.loud, 15)

    async def test_leaving_while_moving(self):
        call = await self.bot.voice.connect("5")
        self.bot.dispatch({"t": "VOICE_MOVE", "d": {"channel_id": "6"}})
        await asyncio.sleep(0.02)
        await asyncio.wait_for(call.leave(), 5)
        self.assertTrue(call.ended)
        self.assertIsNone(call._moving)
        self.assertEqual(len(self.left), 1)

    async def test_a_new_call_replaces_the_old_one_and_closing_leaves(self):
        first = await self.bot.voice.connect("5")
        second = await self.bot.voice.connect("6")
        self.assertEqual((first.ended, second.ended, self.left), (True, False, ["1"]))
        await self.bot.close()
        self.assertEqual((second.ended, self.left), (True, ["1", "2"]))

    async def test_refused(self):
        with self.assertRaises(Exception) as caught:
            await self.bot.voice.connect("refused")
        self.assertEqual(caught.exception.status, 403)
        self.assertEqual((self.left, self.bot.voice._calls), ([], set()))


if __name__ == "__main__":
    unittest.main()

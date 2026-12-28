"""Playing sound in calls. This needs `pip install matador-chat[voice]`.

```python
async with await bot.voice.connect(channel_id) as call:
    await call.play("song.mp3")
```
"""
import asyncio
import fractions
import logging
import os
import time

import av
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import MediaStreamError, MediaStreamTrack

from .http import ApiError

log = logging.getLogger("matador")

RATE = 48000
FRAME_SAMPLES = 960  # 20 ms
FRAME_SECONDS = FRAME_SAMPLES / RATE
FRAME_BYTES = FRAME_SAMPLES * 4  # two channels of 16 bits
SILENCE = bytes(FRAME_BYTES)
BUFFER_FRAMES = 50
CONNECT_TIMEOUT = 15


def _decode(source):
    # Yield the sound of a file in pieces of FRAME_BYTES.
    if isinstance(source, os.PathLike):
        source = os.fspath(source)
    with av.open(source) as container:
        if not container.streams.audio:
            raise ValueError("there is no sound in this file")
        resampler = av.AudioResampler(format="s16", layout="stereo", rate=RATE)
        waiting = bytearray()

        def pieces(frame):
            for part in resampler.resample(frame):
                waiting.extend(bytes(part.planes[0])[:part.samples * 4])
            while len(waiting) >= FRAME_BYTES:
                yield bytes(waiting[:FRAME_BYTES])
                del waiting[:FRAME_BYTES]

        for frame in container.decode(audio=0):
            yield from pieces(frame)
        yield from pieces(None)
        if waiting:
            yield bytes(waiting).ljust(FRAME_BYTES, b"\0")


class _Playback:
    def __init__(self, source):
        self.pieces = asyncio.Queue(BUFFER_FRAMES)
        self.done = asyncio.get_running_loop().create_future()
        self._decoder = _decode(source)
        self._reader = asyncio.create_task(self._read())

    async def _read(self):
        try:
            while not self.done.done():
                # Decoding can block, and the generator may only be closed when it is not running.
                piece = await asyncio.to_thread(next, self._decoder, None)
                await self.pieces.put(piece)
                if piece is None:
                    break
        except Exception as error:
            if not self.done.done():
                self.done.set_exception(error)
        finally:
            await asyncio.to_thread(self._decoder.close)

    def next_piece(self):
        try:
            piece = self.pieces.get_nowait()
        except asyncio.QueueEmpty:
            return SILENCE
        if piece is None:
            self.stop()
            return SILENCE
        return piece

    def stop(self):
        if not self.done.done():
            self.done.set_result(None)
        # Make room, in case the reader is waiting to add a piece.
        while not self.pieces.empty():
            self.pieces.get_nowait()

    async def finish(self):
        self.stop()
        await self._reader


class _Speaker(MediaStreamTrack):
    # Sends what is playing, and silence in between so that the connection stays open.
    kind = "audio"

    def __init__(self, call):
        super().__init__()
        self.content_hint = "music"
        self._call = call
        self._start = None
        self._position = 0

    async def recv(self):
        if self.readyState != "live":
            raise MediaStreamError
        now = time.monotonic()
        if self._start is None:
            self._start = now
        delay = self._start + self._position / RATE - now
        if delay > 0:
            await asyncio.sleep(delay)
        elif delay < -1:
            self._start -= delay  # after a long hiccup, carry on instead of rushing to catch up
        frame = av.AudioFrame(format="s16", layout="stereo", samples=FRAME_SAMPLES)
        playback = self._call._playback
        frame.planes[0].update(playback.next_piece() if playback else SILENCE)
        frame.sample_rate = RATE
        frame.time_base = fractions.Fraction(1, RATE)
        frame.pts = self._position
        self._position += FRAME_SAMPLES
        return frame


class Call:
    """A call that the bot is in. Get one with `matador.api.Voice.connect`.

    Use it with `async with` to leave at the end, or call `leave`. The bot also leaves when it stops.
    """

    def __init__(self, voice, channel):
        self.channel = channel
        """The id of the channel. It changes when a moderator moves the bot to another channel."""
        self.seat = None
        self._voice = voice
        self._ended = asyncio.Event()
        self._connected = asyncio.Event()
        self._closing = None
        self._playback = None
        self._target = channel
        self._moving = None
        self._connection = self._new_connection()

    @property
    def ended(self):
        """Whether the call is over for the bot: it left, was disconnected or lost the connection."""
        return self._ended.is_set()

    async def wait_ended(self):
        """Wait until the call is over for the bot."""
        await self._ended.wait()

    async def play(self, source):
        """Play a sound and return when it is finished.

        `source` is the path or address of a file, or an open binary file. Anything FFmpeg can read works,
        also the sound of a video. **Do not pass on text from users**, as it can point to any file or address.

        Playing something else, `stop` and the end of the call also make this return. To do other things
        in the meantime, use `asyncio.create_task(call.play(...))`.
        """
        if self.ended:
            raise RuntimeError("the call has ended")
        self.stop()
        playback = self._playback = _Playback(source)
        try:
            await playback.done
        finally:
            if self._playback is playback:
                self._playback = None
            await playback.finish()

    def stop(self):
        """Stop what is playing. The bot stays in the call."""
        if self._playback:
            self._playback.stop()

    @property
    def playing(self):
        """Whether a sound is playing."""
        return self._playback is not None

    async def ring(self):
        """Ring the others. This only works in a direct message or group chat."""
        await self._voice.ring(self.channel)

    async def leave(self):
        """Leave the call."""
        await self._close(tell=True)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.leave()

    def _new_connection(self):
        # Matador has a public address, so there is no need for the STUN server that aiortc uses by default.
        connection = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        connection.addTrack(_Speaker(self))  # closing a connection also ends its track
        connection.on("connectionstatechange", lambda: self._state_changed(connection))
        return connection

    async def _join(self, channel, old=None):
        connection = self._connection
        self._connected.clear()
        await connection.setLocalDescription(await connection.createOffer())
        joined = await self._voice.join(channel, offer=connection.localDescription.sdp)
        self.channel, self.seat = channel, joined["state"]["seat"]
        if old:
            await old.close()  # only one connection can read the sound at a time
        await connection.setRemoteDescription(RTCSessionDescription(sdp=joined["answer"], type="answer"))
        await asyncio.wait_for(self._connected.wait(), CONNECT_TIMEOUT)
        if self.ended:
            raise ConnectionError("the call ended while connecting")

    async def _open(self):
        try:
            await self._join(self.channel)
        except BaseException:
            await self._close(tell=self.seat is not None)
            raise

    def _move_to(self, channel):
        # Matador only asks to move; joining the other channel is up to the bot.
        if self.ended or (self.seat is None and not self._moving):
            return
        self._target = channel
        if not self._moving:
            self._moving = asyncio.create_task(self._move())

    async def _move(self):
        try:
            while self._target != self.channel and not self.ended:
                old, seat = self._connection, self.seat
                # Without a seat, the VOICE_END of the old channel does not end this call.
                self.seat = None
                self._connection = self._new_connection()
                try:
                    await self._join(self._target, old)
                except Exception as error:
                    log.warning("Could not move to the call in %s: %s", self._target, error)
                    if self.seat is not None or old.connectionState != "connected":
                        self._end(tell=True)
                        return
                    refused, self._connection, self.seat = self._connection, old, seat
                    self._target = self.channel
                    self._connected.set()
                    await refused.close()
                except asyncio.CancelledError:
                    await old.close()
                    raise
        finally:
            self._moving = None

    def _state_changed(self, connection):
        if connection is not self._connection:
            return
        state = connection.connectionState
        if state == "connected":
            self._connected.set()
        elif state in ("failed", "closed") and not self.ended:
            log.warning("Lost the connection to the call in %s", self.channel)
            self._end(tell=True)

    def _end(self, tell=False):
        # End the call from code that cannot wait for it.
        if self._closing is None:
            self._closing = asyncio.create_task(self._clean_up(tell))

    async def _close(self, tell):
        self._end(tell)
        await asyncio.shield(self._closing)

    async def _clean_up(self, tell):
        self._ended.set()
        self._connected.set()
        self.stop()
        self._voice._calls.discard(self)
        if self._moving:
            moving = self._moving
            moving.cancel()
            await asyncio.gather(moving, return_exceptions=True)
        try:
            if tell:
                await self._voice.leave(self.seat)
        except (ApiError, OSError, asyncio.TimeoutError) as error:
            log.warning("Could not tell Matador that the bot left the call: %s", error)
        finally:
            await self._connection.close()

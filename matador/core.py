import asyncio
import json
import logging

import aiohttp

from . import api
from .http import DEFAULT_URL, TOO_MANY_REQUESTS, ApiError, Http

log = logging.getLogger("matador")

MAX_RECONNECT_DELAY = 60
CONNECTION_ERRORS = (aiohttp.ClientError, asyncio.TimeoutError, OSError)


class Core:
    """What `matador.Bot` and `matador.SelfBot` share: the API calls, live events and starting up."""

    messages: api.Messages
    channels: api.Channels
    threads: api.Threads
    dms: api.Dms
    voice: api.Voice
    files: api.Files
    servers: api.Servers
    members: api.Members
    roles: api.Roles
    events: api.Events
    invites: api.Invites
    hooks: api.Hooks

    def __init__(self, token=None, *, url=DEFAULT_URL, scheme="Bot", retries=3, shard=None):
        self.http = Http(token, url=url, scheme=scheme, retries=retries)
        self.shard = shard
        self._events = {}
        self._tasks = set()

        self.messages = api.Messages(self.http)
        self.channels = api.Channels(self.http)
        self.threads = api.Threads(self.http)
        self.dms = api.Dms(self.http)
        self.voice = api.Voice(self.http)
        self.files = api.Files(self.http)
        self.servers = api.Servers(self.http)
        self.members = api.Members(self.http)
        self.roles = api.Roles(self.http)
        self.events = api.Events(self.http)
        self.invites = api.Invites(self.http)
        self.hooks = api.Hooks(self.http)

    async def request(self, method, route, *ids, **options):
        """Call a route this library does not cover: `request("GET", "/channels/{}/pins", channel)`.

        Pass `query` or `body` as a dict if the route needs it.
        """
        return await self.http.request(method, route, *ids, **options)

    def on(self, event):
        """Handle a live event. The handler gets the content of the event as a dict.

        `READY` comes first, each time the bot connects. Others are `MESSAGE_CREATE`, `MESSAGE_UPDATE`,
        `MESSAGE_DELETE`, `REACTION_ADD`, `REACTION_REMOVE`, `MEMBER_JOIN`, `MEMBER_LEAVE`, `MEMBER_UPDATE`,
        `CHANNEL_CREATE`, `CHANNEL_DELETE`, `SERVER_CREATE`, `SERVER_UPDATE`, `SERVER_DELETE`,
        `TYPING_START`, `PRESENCE_UPDATE`, `DM_CREATE` and `VOICE`.
        """
        def add(handler):
            self._events.setdefault(event, []).append(handler)
            return handler

        return add

    def _spawn(self, handler, /, *args, **kwargs):
        async def guarded():
            try:
                await handler(*args, **kwargs)
            except Exception:
                log.exception("Handler %s failed", getattr(handler, "__name__", handler))

        task = asyncio.create_task(guarded())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def dispatch(self, event):
        """Pass an event on to its handlers."""
        for handler in self._events.get(event.get("t"), []):
            self._spawn(handler, event.get("d"))

    async def prepare(self):
        """Runs before connecting. Override it to set things up.

        It runs again if Matador cannot be reached or has a problem.
        """
        pass

    async def _prepare(self):
        delay = 1
        while True:
            try:
                return await self.prepare()
            except ApiError as error:
                if error.status < 500 and error.status != TOO_MANY_REQUESTS:
                    raise
                log.warning("Could not start: %s", error)
            except CONNECTION_ERRORS as error:
                log.warning("Could not start: %s", error)
            await asyncio.sleep(delay)
            delay = min(delay * 2, MAX_RECONNECT_DELAY)

    def _connect(self):
        query = {"shard": "{},{}".format(*self.shard)} if self.shard else None
        return self.http.session.ws_connect(f"{self.http.api}/gateway", params=query, max_msg_size=0, heartbeat=30)

    def _receive(self, text):
        # Pass an event on to its handlers and return its type.
        try:
            event = json.loads(text)
            self.dispatch(event)
            return event.get("t")
        except Exception:
            log.exception("Could not handle a gateway event")

    async def listen(self):
        """Stay connected and handle events, reconnecting when needed."""
        delay = 1
        while True:
            try:
                async with self._connect() as gateway:
                    async for message in gateway:
                        if message.type == aiohttp.WSMsgType.TEXT and self._receive(message.data) == "READY":
                            delay = 1
                    log.warning("Gateway closed (code %s)", gateway.close_code)
            except aiohttp.WSServerHandshakeError as error:
                if error.status in (401, 403):
                    raise
                log.warning("Gateway error: %s", error.status)
            except CONNECTION_ERRORS as error:
                log.warning("Connection error: %s", error)
            await asyncio.sleep(delay)
            delay = min(delay * 2, MAX_RECONNECT_DELAY)

    async def start(self):
        """Connect and handle events until cancelled, then clean up."""
        try:
            await self._prepare()
            await self.listen()
        finally:
            await self.cancel_handlers()
            await self.close()

    async def cancel_handlers(self):
        """Stop all handlers that are still running."""
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def run(self):
        """Start the bot and keep it running until Ctrl+C."""
        logging.basicConfig(level=logging.INFO)
        try:
            asyncio.run(self.start())
        except KeyboardInterrupt:
            pass

    async def close(self):
        """Close the connection. `async with` does this for you."""
        await self.http.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.close()

import asyncio
import inspect
import json
import logging

import aiohttp

from . import api
from .cache import Cache
from .http import DEFAULT_URL, TOO_MANY_REQUESTS, ApiError, Http
from .logs import current_shard, log

MAX_RECONNECT_DELAY = 60
CONNECTION_ERRORS = (aiohttp.ClientError, asyncio.TimeoutError, OSError)


def _wants_before(handler):
    try:
        return "before" in inspect.signature(handler).parameters
    except (TypeError, ValueError):
        return False


class Core:
    """What `matador.Bot` and `matador.SelfBot` share: the API calls, live events and starting up."""

    cache: Cache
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
        if shard is not None:
            index, count = shard
            if not 0 <= index < count:
                raise ValueError(f"Shard ({index}, {count}) does not exist, the first of four is (0, 4)")
        self.http = Http(token, url=url, scheme=scheme, retries=retries)
        self.shard = shard
        self._events = {}
        self._tasks = set()
        self._waiters = []
        self.cache = Cache()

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

        `READY` comes first, each time the bot connects. The others are:

        - Messages: `MESSAGE_CREATE`, `MESSAGE_UPDATE`, `MESSAGE_DELETE`, `MESSAGE_PURGE`, `REACTION_ADD`,
          `REACTION_REMOVE`, `VOTE` and `TYPING_START`
        - Servers: `SERVER_CREATE`, `SERVER_UPDATE`, `SERVER_DELETE`, `CHANNEL_CREATE`, `CHANNEL_DELETE`,
          `MEMBER_JOIN`, `MEMBER_LEAVE` and `MEMBER_UPDATE`
        - People: `USER_UPDATE`, `PRESENCE_UPDATE`, `RELATION_UPDATE` and `RELATION_REMOVE`
        - Direct messages: `DM_CREATE`, `DM_DELETE` and `RECEIPT`
        - Calls: `VOICE`, `VOICE_END`, `VOICE_MOVE`, `RING` and `RING_END`
        - Posts: `POST_NEW`, `POST_CHANGE` and `ACTIVITY`
        - This account: `ME_UPDATE`, `THREAD_JOIN`, `READ`, `NOTIFY_UPDATE` and `SEEN`
        - Apps: `INTERACTION` and `PRIVATE`. `matador.Bot` handles interactions for you

        These are all the events the web client knows. Matador may not send every one to bots.

        `CHANNEL_CREATE` also comes when a channel or thread changes. `THREAD_JOIN` comes when this account
        joins or leaves a thread, with the `id` of the thread and whether it `joined`. `VOTE` has all the
        `choices` someone has now, so the list is empty when they take their vote back.

        `MEMBER_UPDATE` is about someone in one server, such as a new nickname. `USER_UPDATE` is about their
        account, such as a new name. `VOICE` comes when someone joins a call or their state in it changes.

        For `MESSAGE_CREATE` and `MESSAGE_UPDATE` the dict is a `matador.Message`, which you can `reply` to.

        `Bot.cache` already has the change when your handler runs. To compare, add an argument called `before`:

        ```python
        @bot.on("MEMBER_UPDATE")
        async def on_member(data, before):
            if before and before.get("nick") != data["member"].get("nick"):
                print("New nickname")
        ```

        It has what was in `Bot.cache` until then, or `None` if there was nothing. This works for `SERVER_UPDATE`,
        `SERVER_DELETE`, `CHANNEL_CREATE`, `CHANNEL_DELETE`, `MEMBER_UPDATE`, `MEMBER_LEAVE`, `USER_UPDATE`,
        `ME_UPDATE`, `VOICE` and `VOICE_END`. For other events it is always `None`.
        """
        def add(handler):
            self._events.setdefault(event, []).append((handler, _wants_before(handler)))
            return handler

        return add

    async def wait_for(self, event, check=None, *, timeout=None):
        """Wait for the next live event of a kind and return its content. Use this inside a handler:

        ```python
        answer = await bot.wait_for("MESSAGE_CREATE", lambda m: m["author"]["id"] == person, timeout=60)
        ```

        `check` gets the content and says whether it is the one you want. This raises `TimeoutError`
        if nothing came within `timeout` seconds. With `shard`, only events of this shard count.
        """
        return await self._wait(event, check, timeout)

    async def _wait(self, key, check, timeout):
        waiter = (key, check, asyncio.get_running_loop().create_future())
        self._waiters.append(waiter)
        try:
            return await asyncio.wait_for(waiter[2], timeout)
        finally:
            self._waiters.remove(waiter)

    def _wake(self, key, data):
        # Hand the data to everyone waiting for it and return whether anyone was.
        woken = False
        for wanted, check, future in list(self._waiters):
            if wanted != key or future.done():
                continue
            try:
                if check is None or check(data):
                    future.set_result(data)
                    woken = True
            except Exception as error:
                future.set_exception(error)
        return woken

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
        kind, data = event.get("t"), event.get("d")
        before = None
        try:
            before = self.cache.update(kind, data)
        except Exception:
            log.exception("Could not update the cache for %s", kind)
        if kind in ("MESSAGE_CREATE", "MESSAGE_UPDATE"):
            data = self.messages.wrap(data)
        if kind == "VOICE_END" and self.cache.me and data["user_id"] == self.cache.me["id"]:
            self.voice._call_ended(data["channel_id"])
        if kind == "VOICE_MOVE":
            self.voice._call_moved(data["channel_id"])
        self._wake(kind, data)
        for handler, wants_before in self._events.get(kind, []):
            self._spawn(handler, data, **({"before": before} if wants_before else {}))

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
        shard = current_shard.set(self.shard)
        try:
            await self._prepare()
            await self.listen()
        finally:
            try:
                await self.cancel_handlers()
                await self.close()
            finally:
                current_shard.reset(shard)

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
        try:
            await self.voice._leave_calls()
        finally:
            await self.http.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.close()

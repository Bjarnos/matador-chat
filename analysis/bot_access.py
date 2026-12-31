#!/usr/bin/env python3
"""Check which API routes a bot may use, with live actions in one test server.

Anything created is removed again. Routes that could do lasting harm are only tried on an id
that does not exist, which still shows whether bots are turned away.
"""
import argparse
import asyncio
import json
import os
import struct
import sys
import time
import zlib
from collections import Counter, namedtuple
from pathlib import Path

import aiohttp
import dotenv

HERE = Path(__file__).parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "python"))  # lets this run without installing the library
from matador import Bot  # noqa: E402
from matador.http import retry_delay  # noqa: E402

NO_ID = "1"  # an id that does not exist
THUMBS_UP = "%F0%9F%91%8D"
HOUR = 3600
YEAR_2100 = 4102444800
WORKERS = 5
TRIES = 6

MESSAGES = "/channels/{}/messages"
MESSAGE = "/channels/{}/messages/{}"

# From most to least conclusive, except that a "no" always wins.
MEANING = {
    "yes": "worked",
    "role": "open to bots, but this bot's role lacks the permission",
    "likely": "bots are not turned away, but the action itself could not be completed",
    "body": "unclear: the server rejected the request body first",
    "other": "needs a different kind of sign-in, or gave an unexpected answer",
    "no": "bots are not allowed",
    "skipped": "not tried, for the reason given",
}
RANKS = list(MEANING)

SKIP = {
    ("DELETE", "/account"): "could delete the bot",
    ("POST", "/auth/logout"): "could end the token",
    ("POST", "/oauth/token"): "for OAuth apps, takes a client secret instead of a bot token",
    ("POST", "/oauth/revoke"): "for OAuth apps, takes a client secret instead of a bot token",
    ("POST", "/webhooks/{}/{}"): "uses the key in the address instead of a bot token",
    ("DELETE", "/webhooks/{}/{}/messages/{}"): "uses the key in the address instead of a bot token",
    ("PATCH", "/webhooks/{}/{}/messages/{}"): "uses the key in the address instead of a bot token",
}
CANNOT_REMOVE = "this bot could not remove what it makes; give its role Manage channels to test this"

# Just enough for the server to accept the body of routes that are only tried on NO_ID.
BODIES = {
    ("POST", "/dms"): {"users": [NO_ID]},
    ("PUT", "/voice/{}"): {"offer": "x"},
    ("POST", "/channels/{}/follow"): {"target": NO_ID},
    ("POST", "/channels/{}/messages/{}/report"): {"reason": "test"},
    ("PATCH", "/posts/{}"): {"content": "test"},
    ("POST", "/posts/{}/report"): {"reason": "test"},
    ("POST", "/servers/{}/report"): {"reason": "test"},
    ("POST", "/servers/{}/ask"): {"badge": "verified", "why": "test"},
    ("PUT", "/servers/{}/channels"): [],
    ("PUT", "/servers/{}/roles"): [],
    ("PUT", "/servers/{}/owner"): {"user_id": NO_ID},
    ("PUT", "/servers/{}/tag"): {"text": "TEST", "kind": "test", "color": "#fc2673"},
    ("PUT", "/servers/{}/vanity"): {"word": "bot-access-test"},
    ("PUT", "/servers/{}/events/{}"): {"name": "test", "starts": YEAR_2100, "ends": YEAR_2100 + HOUR},
    ("PUT", "/oauth/servers/{}"): {"access_token": "x"},
}


Verdict = namedtuple("Verdict", "result reason", defaults=[""])


def load_token():
    if os.environ.get("MATADOR_TOKEN"):
        return os.environ["MATADOR_TOKEN"]
    settings = dotenv.dotenv_values(ROOT / ".env")
    token = settings.get("BOT_TOKEN") or settings.get("MATADOR_TOKEN")
    return token or sys.exit("Set MATADOR_TOKEN, or BOT_TOKEN in .env")


def parse_json(text, default=None):
    try:
        return json.loads(text)
    except ValueError:
        return default


def judge(status, text):
    data = parse_json(text)
    message = str(data.get("message", "")) if isinstance(data, dict) else text
    if status < 300:
        return Verdict("yes")
    if status == 403:
        if message.startswith("Bots cannot"):
            return Verdict("no", message)
        return Verdict("role" if "permission" in message else "likely", message)
    if isinstance(data, dict) and data.get("code") == "bad_token":  # the access_token in the body, not the bot's
        return Verdict("likely", message)
    if "deserialize" in message or "Content-Type" in message:
        return Verdict("body", message)
    if status in (400, 404, 409, 410, 415, 422):
        return Verdict("likely", message)
    return Verdict("other", f"{status} {message}")


def is_better(new, old):
    if old is None or new.result == "no":
        return True
    return old.result != "no" and RANKS.index(new.result) < RANKS.index(old.result)


def find_id(answer):
    # Routes answer with the id itself, an object that has one, or an object around that.
    while isinstance(answer, dict):
        id = answer.get("id") or answer.get("code")
        if id:
            return id
        answer = next((value for value in answer.values() if isinstance(value, dict)), None)
    return answer if isinstance(answer, (str, int)) else None


def pink_square(size=64):
    def chunk(kind, data):
        checksum = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    row = b"\0" + b"\xfc\x26\x73" * size
    pixels = zlib.compress(row * size)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


async def read_ready(bot):
    async with bot.http.session.ws_connect(f"{bot.http.api}/gateway", max_msg_size=0) as gateway:
        event = await gateway.receive_json(timeout=20)
    return event["d"]


def find_server(ready, id):
    return next((server for server in ready["servers"] if server["id"] == id), None)


class Checker:
    def __init__(self, bot, server, channel, app, me):
        self.bot = bot
        self.server = server
        self.channel = channel
        self.app = app
        self.me = me
        self.results = {}
        self.leftovers = []

    # --- Making requests ---

    async def call(self, method, route, *ids, body=None, query=None, raw=None):
        # Try a route and note the verdict. Returns its answer, or None if it failed.
        status, text = await self.send(method, route.format(*ids), body, query, raw)
        verdict = judge(status, text)
        if verdict.result == "yes" and NO_ID in ids:
            verdict = Verdict("yes", "accepted, though the id does not exist")
        if is_better(verdict, self.results.get((method, route))):
            self.results[method, route] = verdict
        return parse_json(text, default={}) if status < 300 else None

    async def send(self, method, path, body, query, raw):
        options = {"params": query or {}}
        if raw is not None:
            options["data"] = raw
        elif body is not None:
            options["json"] = body
        for _ in range(TRIES):
            async with self.bot.http.session.request(method, self.bot.http.api + path, **options) as response:
                text = (await response.read()).decode(errors="replace")
                if response.status != 429:
                    break
                delay = retry_delay(response)
            await asyncio.sleep(delay)
        return response.status, text

    async def make(self, route, *ids, remove, inside=(), **options):
        # Create something, note how to remove it and return its id.
        made = await self.call("POST", route, *ids, **options)
        if made is None:
            return None
        id = find_id(made)
        if id is None:
            print(f"Could not tell the id of what POST {route} made; check the server by hand")
            return None
        self.leftovers.append((remove, (*inside, id)))
        return id

    async def make_and_look_up(self, kind, body):
        # Like make(), for routes that do not say what they made.
        route = f"/servers/{{}}/{kind}"
        if await self.call("POST", route, self.server, body=body) is None:
            return None
        server = find_server(await read_ready(self.bot), self.server)
        id = next((item["id"] for item in server[kind] if item["name"] == body["name"]), None)
        if id:
            self.leftovers.append((f"{route}/{{}}", (self.server, id)))
        return id

    async def clean_up(self):
        while self.leftovers:
            route, ids = self.leftovers.pop()
            try:
                removed = await self.call("DELETE", route, *ids) is not None
            except (aiohttp.ClientError, asyncio.TimeoutError):
                removed = False
            if not removed:
                print(f"LEFT BEHIND, remove it by hand: DELETE {route.format(*ids)}")

    # --- Live checks, on things made for the occasion ---

    async def check_live(self):
        await self.call("GET", "/admin")
        own_channel = await self.check_channels()
        message = await self.check_messages()
        await self.check_reading(message)
        await self.check_files()
        if own_channel:
            thread = await self.make_threads_and_invite(message)
        else:
            thread = NO_ID
            await self.skip_threads_and_invites()
        await self.check_thread(thread)
        await self.check_server_and_roles()
        await self.check_members()
        await self.check_events_and_emoji()
        await self.check_filters_and_hooks()
        await self.check_commands()

    async def check_channels(self):
        # Move to a channel of our own if we may make one, and return whether that worked.
        channel = await self.make(
            "/servers/{}/channels",
            self.server,
            body={"name": "bot-access-test", "kind": "text"},
            remove="/channels/{}",
        )
        if channel:
            self.channel = channel
        # Never change the permissions of a real member in a channel that is not ours.
        await self.check_overwrites(self.me if channel else NO_ID)
        await self.call("PATCH", "/channels/{}", self.channel, body={"topic": "test"} if channel else {})
        if channel:
            await self.check_announcements()
        return bool(channel)

    async def check_overwrites(self, person):
        overwrite = {"target": person, "member": True, "allow": "0", "deny": "0"}
        await self.call("PUT", "/channels/{}/overwrites/{}", self.channel, person, body=overwrite)
        await self.call("DELETE", "/channels/{}/overwrites/{}", self.channel, person)

    async def check_announcements(self):
        news = await self.make(
            "/servers/{}/channels",
            self.server,
            body={"name": "bot-access-news", "kind": "announcement"},
            remove="/channels/{}",
        )
        if not news:
            return
        await self.call("POST", "/channels/{}/follow", news, body={"target": self.channel})
        notice = await self.call("POST", MESSAGES, news, body={"content": "Bot access test"})
        if notice:
            await self.call("POST", MESSAGE + "/publish", news, notice["id"])

    async def make_message(self, **body):
        return await self.make(MESSAGES, self.channel, body=body, remove=MESSAGE, inside=[self.channel])

    async def check_messages(self):
        channel = self.channel
        buttons = [{"id": "access-test", "label": "Test"}]
        message = await self.make_message(content="Bot access test, this will be removed", buttons=buttons)
        message = message or NO_ID

        edited = {"content": "Bot access test, edited", "buttons": buttons}
        await self.call("PATCH", MESSAGE, channel, message, body=edited)
        await self.call("PUT", MESSAGE + "/reactions/{}", channel, message, THUMBS_UP)
        await self.call("DELETE", MESSAGE + "/reactions/{}", channel, message, THUMBS_UP)
        await self.call("PUT", "/channels/{}/pins/{}", channel, message)
        await self.call("DELETE", "/channels/{}/pins/{}", channel, message)
        await self.call("DELETE", MESSAGE + "/previews", channel, message)
        await self.call("POST", MESSAGE + "/press", channel, message, body={"id": "access-test"})
        await self.check_poll(message)
        await self.call("GET", MESSAGE + "/edits", channel, message)
        await self.call("GET", MESSAGE + "/readers", channel, message)
        await self.call("GET", MESSAGE + "/repost", channel, message)
        await self.check_forward(message)
        return message

    async def check_poll(self, message):
        await self.call("PUT", MESSAGE + "/votes", self.channel, message, body={"choices": []})
        poll = await self.make_message(
            content="Bot access test",
            poll={"question": "Test?", "choices": ["a", "b"], "hours": 1},
        )
        if poll:
            await self.call("PUT", MESSAGE + "/votes", self.channel, poll, body={"choices": [0]})

    async def check_forward(self, message):
        await self.call("POST", MESSAGE + "/forward", self.channel, message, body={"to": [self.channel]})
        if message == NO_ID:
            return
        # The answer does not name the copy, so look for messages of ours that are not noted yet.
        newer = await self.call("GET", MESSAGES, self.channel, query={"after": message})
        for found in newer or []:
            leftover = (MESSAGE, (self.channel, found["id"]))
            if found["author"]["id"] == self.me and leftover not in self.leftovers:
                self.leftovers.append(leftover)

    async def check_reading(self, message):
        await self.call("POST", "/channels/{}/typing", self.channel)
        await self.call("PUT", "/notify/{}", self.channel, body={"level": "all"})
        await self.call("DELETE", "/notify/{}", self.channel)
        await self.call("PUT", "/channels/{}/unread/{}", self.channel, message)
        await self.call("PUT", "/channels/{}/read", self.channel, body={"message_id": message})
        await self.call("GET", "/search", query={"q": "access", "channel": self.channel})

    async def check_files(self):
        name = "test.txt"
        file = await self.call("POST", "/channels/{}/files", self.channel, query={"name": name}, raw=b"bot access test")
        await self.call("POST", "/post-files", query={"name": name}, raw=b"")
        if file and file.get("id"):
            await self.call("GET", "/files/{}/{}", file["id"], name)

    async def make_threads_and_invite(self, message):
        thread = await self.make(
            "/channels/{}/threads",
            self.channel,
            body={"name": "bot-access-test", "first": {"content": "test"}},
            remove="/threads/{}",
        )
        await self.make(
            MESSAGE + "/thread",
            self.channel,
            message,
            body={"name": "bot-access-test-2"},
            remove="/threads/{}",
        )
        invite = await self.make("/servers/{}/invites", self.server, body={}, remove="/invites/{}")
        await self.call("GET", "/invites/{}", invite or NO_ID)
        return thread or NO_ID

    async def skip_threads_and_invites(self):
        for route in ("/channels/{}/threads", MESSAGE + "/thread", "/servers/{}/invites"):
            self.results["POST", route] = Verdict("skipped", CANNOT_REMOVE)
        await self.call("DELETE", "/threads/{}", NO_ID)

    async def check_thread(self, thread):
        await self.call("PATCH", "/threads/{}", thread, body={"name": "bot-access-renamed"})
        await self.call("DELETE", "/threads/{}/me", thread)
        await self.call("PUT", "/threads/{}/me", thread)

    async def check_server_and_roles(self):
        server = self.server
        await self.call("PATCH", "/servers/{}", server, body={})
        await self.call("POST", "/servers/{}/read", server)
        role = await self.make(
            "/servers/{}/roles",
            server,
            body={"name": "bot-access-test", "permissions": "0"},
            remove="/servers/{}/roles/{}",
            inside=[server],
        )
        role = role or NO_ID
        await self.call("PATCH", "/servers/{}/roles/{}", server, role, body={"name": "bot-access-test"})
        await self.call("PUT", "/servers/{}/members/{}/roles/{}", server, self.me, role)
        await self.call("DELETE", "/servers/{}/members/{}/roles/{}", server, self.me, role)

    async def check_members(self):
        await self.call("PATCH", "/servers/{}/members/{}", self.server, self.me, body={})
        await self.call("DELETE", "/servers/{}/members/{}", self.server, NO_ID)
        await self.call("PUT", "/servers/{}/bans/{}", self.server, NO_ID, body={})
        await self.call("DELETE", "/servers/{}/bans/{}", self.server, NO_ID)

    async def check_events_and_emoji(self):
        picture = await self.call("POST", "/media", raw=pink_square())
        if isinstance(picture, str):
            await self.call("GET", "/media/{}", picture.removeprefix("u-"))

        tomorrow = int(time.time()) + 24 * HOUR
        details = {"name": "bot-access-test", "starts": tomorrow, "ends": tomorrow + HOUR, "place": "Test"}
        event = await self.make_and_look_up("events", details) or NO_ID
        await self.call("PUT", "/servers/{}/events/{}", self.server, event, body=details)
        await self.call("PUT", "/servers/{}/events/{}/going", self.server, event)
        await self.call("DELETE", "/servers/{}/events/{}/going", self.server, event)

        await self.make_and_look_up("emoji", {"name": "accesstest", "picture": picture or "none"})

    async def check_filters_and_hooks(self):
        filters = await self.call("GET", "/servers/{}/filters", self.server)
        if filters:
            # Saves the current filters again, so nothing changes.
            await self.call("PUT", "/servers/{}/filters", self.server, body=filters)

        hook = await self.make(
            "/servers/{}/hooks",
            self.server,
            body={"name": "bot-access-test", "channel_id": self.channel},
            remove="/hooks/{}",
        )
        await self.call("PATCH", "/hooks/{}", hook or NO_ID, body={"name": "bot-access-test"})
        await self.call("POST", "/hooks/{}/key", hook or NO_ID)

    async def check_commands(self):
        in_test_server = {"server": self.server}
        existing = await self.call("GET", "/apps/{}/commands", self.app) or []
        command = await self.make(
            "/apps/{}/commands",
            self.app,
            query=in_test_server,
            body={"name": "access-test", "about": "Bot access test"},
            remove="/apps/{}/commands/{}",
            inside=[self.app],
        )
        await self.call("POST", "/channels/{}/commands/{}", self.channel, command or NO_ID, body={"options": {}})
        # PUT replaces the list, so only use it where nothing of the owner's can be lost.
        if not any(str(command.get("server_id")) == self.server for command in existing):
            await self.call("PUT", "/apps/{}/commands", self.app, query=in_test_server, body=[])

    # --- Everything the live checks did not reach ---

    async def check_rest(self, routes, channel):
        todo = iter([route for route in routes if route not in self.results])

        async def worker():
            for method, route in todo:
                await self.check_harmlessly(method, route, channel)

        await asyncio.gather(*(worker() for _ in range(WORKERS)))

    async def check_harmlessly(self, method, route, channel):
        if route == "/gateway":
            self.results[method, route] = Verdict("yes")
            return
        reason = self.reason_to_skip(method, route)
        if reason:
            self.results[method, route] = Verdict("skipped", reason)
            return

        ids = [NO_ID] * route.count("{}")
        if method == "GET" and ids:
            real_ids = {
                "servers": self.server,
                "channels": channel,
                "apps": self.app,
                "people": self.me,
                "bots": self.me,
            }
            ids[0] = real_ids.get(route.split("/")[1], NO_ID)
        body = BODIES.get((method, route), {}) if method in ("POST", "PUT", "PATCH") else None
        await self.call(method, route, *ids, body=body)

    def reason_to_skip(self, method, route):
        if (method, route) in SKIP:
            return SKIP[method, route]
        if method == "POST" and route.startswith("/auth/") and route != "/auth/prove":
            return "for signing in, so it does not use a bot token"
        if method != "GET" and route.startswith("/admin"):
            return f"admin only; GET /admin says {self.results['GET', '/admin'].result!r}"
        return None


def read_routes(file):
    routes = []
    for line in Path(file).read_text().splitlines():
        if line and not line.startswith("#"):
            methods, path = line.split()[:2]
            routes += [(method, path) for method in methods.split(",")]
    return routes


def format_report(results):
    lines = ["# Which routes a bot may use, from bot_access.py. Paths are relative to /api/v1"]
    for result, meaning in MEANING.items():
        rows = sorted(
            (route, method, verdict.reason)
            for (method, route), verdict in results.items()
            if verdict.result == result
        )
        lines.append(f"\n# {result} ({len(rows)}): {meaning}")
        for route, method, reason in rows:
            # Every "no" has the same reason.
            note = f"  # {reason[:150]}" if reason and result != "no" else ""
            lines.append(f"{method:<7} {route}{note}")
    return "\n".join(lines) + "\n"


def pick_channel(server, wanted):
    if wanted:
        if wanted not in [channel["id"] for channel in server["channels"]]:
            sys.exit("That channel is not in the test server")
        return wanted
    return [channel["id"] for channel in server["channels"] if channel["kind"] == "text"][-1]


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--server", required=True, help="id of a private test server to act in")
    parser.add_argument("--channel", help="used if the bot cannot make its own (default: the last text channel)")
    parser.add_argument("--routes", default=HERE / "routes.txt")
    parser.add_argument("-o", "--output", default=ROOT / "spec" / "bot_access.txt")
    return parser.parse_args()


async def main():
    args = parse_arguments()
    routes = read_routes(args.routes)

    async with Bot(load_token()) as bot:
        app = await bot.me()
        server = find_server(await read_ready(bot), args.server)
        if not server:
            sys.exit(f"The bot is not in server {args.server}")
        channel = pick_channel(server, args.channel)

        checker = Checker(bot, args.server, channel, app["id"], app["bot"]["id"])
        try:
            await checker.check_live()
        finally:
            await checker.clean_up()
        # By now our own channel is gone, so this uses the existing one again.
        await checker.check_rest(routes, channel)

    Path(args.output).write_text(format_report(checker.results))
    counts = Counter(verdict.result for verdict in checker.results.values())
    print(dict(counts), f"written to {args.output}")


if __name__ == "__main__":
    asyncio.run(main())

import asyncio
import json
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestServer

from matador import ApiError, Bot
from tests.helpers import routes_used_by

REPORT = Path(__file__).parents[1] / "analysis" / "bot_access.txt"


def routes_open_to_bots():
    routes, verdict = set(), None
    for line in REPORT.read_text().splitlines():
        if line.startswith("# "):
            verdict = line.split()[1]
        elif line and verdict in ("yes", "role", "likely"):
            method, route = line.split()[:2]
            routes.add((method, route))
    return routes


class Routes(unittest.IsolatedAsyncioTestCase):
    async def test_every_call_is_open_to_bots(self):
        used = await routes_used_by(Bot("t"))
        self.assertGreater(len(used), 40)
        self.assertEqual(used - routes_open_to_bots(), set())


class Server(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.seen, self.replies, self.events, self.sockets = [], [], [], 0
        app = web.Application()
        app.router.add_get("/api/v1/gateway", self.gateway)
        app.router.add_route("*", "/{rest:.*}", self.handle)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.bot = Bot("secret", app="7", url=f"http://localhost:{server.port}", shard=(0, 4))
        self.addAsyncCleanup(self.bot.close)

    async def handle(self, request):
        body = await request.read()
        path = request.raw_path.removeprefix("/api/v1")
        self.seen.append((request.method, path, json.loads(body) if body else None))
        self.auth = request.headers.get("Authorization")
        return self.replies.pop(0) if self.replies else web.json_response({})

    async def gateway(self, request):
        self.sockets += 1
        self.gateway_seen = (request.query.get("shard"), request.headers.get("Authorization"))
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"t": "READY", "d": {}})
        if self.sockets == 1:
            await ws.send_str("not json")
            return ws
        for event in self.events:
            await ws.send_json({"t": "INTERACTION", "d": {"id": "1", "token": "tok", **event}})
        async for _ in ws:
            pass
        return ws

    def answers(self):
        return [body for _, path, body in self.seen if path == "/interactions/1/tok"]

    async def talk(self, *events, answers):
        self.events = events
        task = asyncio.create_task(self.bot.start())
        try:
            async with asyncio.timeout(10):
                while len(self.answers()) < answers:
                    await asyncio.sleep(0.01)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_commands_and_components(self):
        options = [{"name": "q", "about": "Question", "required": True}]

        @self.bot.command("poll", "Ask", options=options)
        async def poll(ctx, q):
            await ctx.reply(q, private=True)

        @self.bot.button("vote")
        async def vote(ctx):
            await ctx.update(ctx.argument)

        @self.bot.menu("place")
        async def place(ctx):
            await ctx.reply(ctx.values[0])

        @self.bot.form("why")
        async def why(ctx):
            await ctx.reply(ctx.options["text"])

        with self.assertLogs("matador", "WARNING"):
            await self.talk(
                {"kind": "chat", "name": "poll", "options": {"q": "a"}},
                {"kind": "chat", "name": "poll", "options": [{"name": "q", "value": "b"}]},
                {"kind": "button", "name": "vote:yes"},
                {"kind": "menu", "name": "place", "values": ["north"]},
                {"kind": "form", "name": "why", "options": {"text": "c"}},
                {"kind": "chat", "name": "unknown"},
                answers=5,
            )
        definition = {"name": "poll", "about": "Ask", "options": options}
        self.assertEqual(self.seen[0], ("PUT", "/apps/7/commands", [definition]))
        self.assertCountEqual(self.answers(), [
            {"content": "a", "private": True},
            {"content": "b", "private": True},
            {"content": "yes", "update": True},
            {"content": "north"},
            {"content": "c"},
        ])
        self.assertEqual(len(self.seen), 6)
        self.assertEqual(self.sockets, 2)
        self.assertEqual(self.gateway_seen, ("0,4", "Bot secret"))
        self.assertEqual(self.auth, "Bot secret")

    async def test_channel_message_and_edit(self):
        await self.bot.messages.send("5", "hi", cards=[{"title": "x"}])
        await self.bot.messages.edit("5", "6/..", "new")
        self.assertEqual(self.seen, [
            ("POST", "/channels/5/messages", {"content": "hi", "cards": [{"title": "x"}]}),
            ("PATCH", "/channels/5/messages/6%2F..", {"content": "new"}),
        ])

    async def test_rate_limit_is_retried_then_raised(self):
        def slow():
            return web.json_response({"code": "slow_down"}, status=429, headers={"Retry-After": "0"})

        self.replies = [slow()]
        await self.bot.me()
        self.replies = [slow() for _ in range(4)]
        with self.assertRaises(ApiError) as caught:
            await self.bot.me()
        self.assertEqual((caught.exception.code, len(self.seen)), ("slow_down", 6))

    async def test_long_rate_limit_is_raised_at_once(self):
        self.replies = [web.json_response({"code": "slow_down"}, status=429, headers={"Retry-After": "3600"})]
        with self.assertRaises(ApiError) as caught:
            await asyncio.wait_for(self.bot.me(), 5)
        self.assertEqual((caught.exception.status, len(self.seen)), (429, 1))

    async def test_option_names_and_left_out_options(self):
        @self.bot.command("x", options=[{"name": "handler"}, {"name": "note"}, {"name": "size"}])
        async def x(ctx, handler, note, size=3):
            await ctx.reply(handler, note=note, size=size)

        with self.assertLogs("matador", "WARNING"):
            await self.talk({"name": "x", "options": {"handler": "a"}}, answers=1)
        self.assertEqual(self.answers(), [{"content": "a", "note": None, "size": 3}])

    async def test_start_survives_a_server_error(self):
        @self.bot.command("x")
        async def x(ctx):
            await ctx.reply("ok")

        self.replies = [web.Response(status=503)]
        with self.assertLogs("matador", "WARNING"):
            await self.talk({"name": "x"}, answers=1)
        self.assertEqual([seen[:2] for seen in self.seen[:2]], [("PUT", "/apps/7/commands")] * 2)

    async def test_start_stops_when_refused(self):
        self.bot.command("x")(print)
        self.replies = [web.json_response({"code": "forbidden"}, status=403)]
        with self.assertRaises(ApiError):
            await asyncio.wait_for(self.bot.start(), 5)
        self.assertEqual((len(self.seen), self.sockets), (1, 0))

    async def test_no_commands_leaves_the_list_alone(self):
        await self.bot.prepare()
        self.assertEqual(self.seen, [])

    async def test_app_id_is_looked_up(self):
        self.bot.app = None
        self.bot.command("x", "y")(print)
        self.replies = [web.json_response({"id": "9"})]
        await self.bot.prepare()
        self.assertEqual([seen[:2] for seen in self.seen], [("GET", "/bot"), ("PUT", "/apps/9/commands")])


if __name__ == "__main__":
    unittest.main()

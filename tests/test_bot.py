import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestServer

from matador import ApiError, Bot, Permissions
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
        # Webhooks have a key in their address and do not need a bot token.
        used = {(method, route) for method, route in used if not route.startswith("/webhooks/")}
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

    async def test_command_in_one_server(self):
        await self.bot.commands.create("7", name="a", server="5")
        await self.bot.commands.create("7", name="b")
        await self.bot.commands.replace("7", [], server="5")
        self.assertEqual(self.seen, [
            ("POST", "/apps/7/commands", {"name": "a", "server_id": "5"}),
            ("POST", "/apps/7/commands", {"name": "b"}),
            ("PUT", "/apps/7/commands?server=5", []),
        ])

    async def test_suggest_says_which_option_is_typed(self):
        @self.bot.suggest("find")
        async def suggest(ctx):
            await ctx.suggest([f"{ctx.typing}: {ctx.options[ctx.typing]}"])

        self.bot.dispatch({"t": "INTERACTION", "d": {
            "id": "1", "token": "t", "kind": "suggest", "name": "find", "options": {"word": "al"}, "typing": "word",
        }})
        await asyncio.gather(*self.bot._tasks)
        self.assertEqual(self.seen, [("POST", "/interactions/1/t", {"choices": ["word: al"]})])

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

    async def test_commands_in_menus(self):
        @self.bot.command("Hello", kind="person")
        async def hello(ctx):
            await ctx.reply(ctx.target["name"])

        @self.bot.command("Count", kind="message")
        async def count(ctx):
            await ctx.reply(f"{len(ctx.message['content'])} {ctx.target}")

        message = {"id": "5", "channel_id": "2", "author": {"id": "3"}, "content": "four"}
        await self.talk(
            {"kind": "command", "name": "Hello", "options": None, "message": None, "target": {"id": "3", "name": "Ann"}},
            {"kind": "command", "name": "Count", "options": None, "message": message, "target": None},
            answers=2,
        )
        self.assertEqual(self.seen[0][2], [{"name": "Hello", "kind": "person"}, {"name": "Count", "kind": "message"}])
        self.assertCountEqual(self.answers(), [{"content": "Ann"}, {"content": "4 None"}])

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

    async def test_only_the_first_shard_sends_the_commands(self):
        for shard, sent in ((None, 1), ((0, 4), 1), ((1, 4), 0)):
            self.seen.clear()
            async with Bot("secret", url=self.bot.http.api.removesuffix("/api/v1"), shard=shard) as bot:
                self.replies = [web.json_response({"id": "7"})]
                bot.command("hi")(None)
                await bot.prepare()
            self.assertEqual(bot.app, "7")
            self.assertEqual([path for method, path, _ in self.seen if method == "PUT"], ["/apps/7/commands"] * sent)

    async def test_impossible_shards_are_refused(self):
        for shard in ((4, 4), (-1, 4), (0, 0)):
            with self.subTest(shard), self.assertRaises(ValueError):
                Bot("secret", shard=shard)

    async def test_logs_show_the_shard(self):
        with self.assertLogs("matador", "WARNING") as logs:
            task = asyncio.create_task(self.bot.start())
            while self.sockets < 2:
                await asyncio.sleep(0.01)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        for record in logs.records:
            self.assertTrue(record.getMessage().startswith("[shard 0/4] "), record.getMessage())

    async def test_app_id_is_looked_up(self):
        self.bot.app = None
        self.bot.command("x", "y")(print)
        self.replies = [web.json_response({"id": "9"})]
        await self.bot.prepare()
        self.assertEqual([seen[:2] for seen in self.seen], [("GET", "/bot"), ("PUT", "/apps/9/commands")])

    async def test_ids_cannot_change_the_route(self):
        self.seen.clear()
        for id in ("", ".", ".."):
            with self.assertRaises(ValueError):
                await self.bot.members.unban("1", id)
        self.assertEqual(self.seen, [])

    async def test_permissions_are_sent_as_text(self):
        both = Permissions.KICK_MEMBERS | Permissions.SPEAK
        await self.bot.roles.create("5", name="x", permissions=both)
        await self.bot.channels.set_overwrite("6", "7", member=False, allow=Permissions(0), deny=both)
        await self.bot.commands.replace("8", [{"name": "x", "needs": Permissions.SPEAK}])
        self.assertEqual([body for _, _, body in self.seen], [
            {"name": "x", "permissions": "2097184"},
            {"target": "7", "member": False, "allow": "0", "deny": "2097184"},
            [{"name": "x", "needs": "2097152"}],
        ])
        self.assertIn(Permissions.SPEAK, Permissions(int("2097184")))

    async def test_files_are_uploaded_first(self):
        self.replies = [web.json_response({"id": "1"}), web.json_response({"id": "2"})]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.json"
            path.write_text("{}")
            await self.bot.messages.send("5", "hi", files=[path, ("b.json", b"[]"), "3"])
        self.assertEqual(self.seen, [
            ("POST", "/channels/5/files?name=a.json", {}),
            ("POST", "/channels/5/files?name=b.json", []),
            ("POST", "/channels/5/messages", {"content": "hi", "files": ["1", "2", "3"]}),
        ])

    async def test_message_methods(self):
        self.replies = [web.json_response({"id": "6", "channel_id": "5"})]
        message = await self.bot.messages.send("5", "hi")
        self.assertEqual(message, {"id": "6", "channel_id": "5"})
        await message.reply("yes")
        await message.edit("no")
        await message.delete()
        self.assertEqual(self.seen[1:], [
            ("POST", "/channels/5/messages", {"content": "yes", "reply_to": "6"}),
            ("PATCH", "/channels/5/messages/6", {"content": "no"}),
            ("DELETE", "/channels/5/messages/6", None),
        ])

    async def test_posting_through_a_webhook(self):
        await self.bot.hooks.send("https://matador.chat/api/v1/webhooks/5/key", "hi", name="CI")
        await self.bot.hooks.send("/api/v1/webhooks/5/key/", cards=[{"title": "x"}])
        await self.bot.hooks.edit_message("/webhooks/5/key", "6", "new")
        await self.bot.hooks.delete_message("/webhooks/5/key", "6")
        self.assertEqual(self.seen, [
            ("POST", "/webhooks/5/key", {"content": "hi", "name": "CI"}),
            ("POST", "/webhooks/5/key", {"cards": [{"title": "x"}]}),
            ("PATCH", "/webhooks/5/key/messages/6", {"content": "new"}),
            ("DELETE", "/webhooks/5/key/messages/6", None),
        ])
        for address in ("5", "/webhooks/5", "https://example.com/hooks/5/key"):
            with self.assertRaises(ValueError) as caught:
                await self.bot.hooks.send(address, "hi")
            self.assertNotIn("example", str(caught.exception))
        self.assertEqual(len(self.seen), 4)

    async def test_adding_a_person(self):
        await self.bot.members.add("5", "abc")
        self.assertEqual(self.seen, [("PUT", "/oauth/servers/5", {"access_token": "abc"})])
        self.assertEqual(self.auth, "Bot secret")

    async def test_handlers_can_ask_what_was_there_before(self):
        seen = []

        @self.bot.on("CHANNEL_CREATE")
        async def compare(data, before):
            seen.append((before and before["name"], data["name"]))

        @self.bot.on("CHANNEL_CREATE")
        async def plain(data):
            seen.append(data["name"])

        self.bot.dispatch({"t": "READY", "d": {"servers": [{"id": "5"}]}})
        for name in ("a", "b"):
            self.bot.dispatch({"t": "CHANNEL_CREATE", "d": {"server_id": "5", "id": "6", "name": name}})
        await asyncio.sleep(0.01)
        self.assertEqual(seen, [(None, "a"), "a", ("a", "b"), "b"])

    async def test_wait_for(self):
        def message(content):
            return {"t": "MESSAGE_CREATE", "d": {"id": "6", "channel_id": "5", "content": content}}

        waiting = asyncio.create_task(self.bot.wait_for("MESSAGE_CREATE", lambda m: m["content"] == "b", timeout=5))
        broken = asyncio.create_task(self.bot.wait_for("MESSAGE_CREATE", lambda m: m["missing"], timeout=5))
        await asyncio.sleep(0)
        self.bot.dispatch(message("a"))
        self.bot.dispatch(message("b"))
        await (await waiting).reply("ok")
        self.assertEqual(self.seen[0][2], {"content": "ok", "reply_to": "6"})
        with self.assertRaises(KeyError):
            await broken
        with self.assertRaises(TimeoutError):
            await self.bot.wait_for("MESSAGE_CREATE", timeout=0.01)
        self.assertEqual(self.bot._waiters, [])

    async def test_wait_for_interaction_skips_the_handler(self):
        handled = []

        @self.bot.button("sure")
        async def sure(ctx):
            handled.append(ctx.argument)

        def press(name):
            self.bot.dispatch({"t": "INTERACTION", "d": {"id": "1", "token": "t", "kind": "button", "name": name,
                                                           "user": {"id": "3"}, "message": {"id": "6", "channel_id": "5"}}})

        waiting = asyncio.create_task(
            self.bot.wait_for_interaction("sure", lambda ctx: ctx.user["id"] == "3", timeout=5))
        await asyncio.sleep(0)
        press("sure:yes")
        ctx = await waiting
        self.assertEqual(ctx.argument, "yes")
        await ctx.message.delete()
        self.assertEqual(self.seen, [("DELETE", "/channels/5/messages/6", None)])
        press("sure:no")
        await asyncio.sleep(0.01)
        self.assertEqual(handled, ["no"])


if __name__ == "__main__":
    unittest.main()

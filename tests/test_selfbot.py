import asyncio
import re
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestServer

from matador import ApiError, SelfBot
from tests.helpers import routes_used_by

ROOT = Path(__file__).parents[1]
# Links to pages of the website, not API routes.
PAGES = {"/activity", "/admin", "/discover"}
# Methods the dump could not determine, read from the binary by hand.
BY_HAND = {
    "/account/email": "PUT",
    "/account/password": "PUT",
    "/admin/log": "GET",
    "/github/{}/{}": "GET",
    "/github/face/{}": "GET",
    "/files/{}/{}": "GET",
    "/media/{}": "GET",
    **{f"{p}/report": "POST" for p in ("/channels/{}/messages/{}", "/people/{}", "/posts/{}", "/servers/{}")},
}


def routes_in_the_dump():
    routes = set()
    for line in (ROOT / "analysis" / "endpoints.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        methods, path = line.split(None, 1)
        path = path.strip().split("?")[0].removeprefix("/api/v1")
        if path == "/gateway" or (methods == "?" and path in PAGES):
            continue
        if methods == "?":
            methods = BY_HAND[path]
        # The dump merges the two upload routes into one.
        paths = ["/channels/{}/files", "/post-files"] if path == "/{}" else [path]
        routes.update((m, p) for m in methods.split(",") for p in paths)
    return routes


def routes_on_the_server():
    lines = (ROOT / "analysis" / "routes.txt").read_text().splitlines()
    rows = [line.split() for line in lines if line and not line.startswith("#")]
    return {(method, path) for methods, path in rows for method in methods.split(",")}


class Routes(unittest.IsolatedAsyncioTestCase):
    async def test_every_endpoint_is_covered(self):
        want, have = routes_in_the_dump(), await routes_used_by(SelfBot())
        self.assertEqual(want - have, set(), "missing from the library")
        self.assertEqual(have - want - routes_on_the_server(), set(), "not in the specification")


class Server(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.seen, self.replies, self.events, self.sockets = [], [], [], 0
        app = web.Application()
        app.router.add_get("/api/v1/gateway", self.gateway)
        app.router.add_route("*", "/{rest:.*}", self.handle)
        self.server = TestServer(app)
        await self.server.start_server()
        self.addAsyncCleanup(self.server.close)
        self.url = str(self.server.make_url("")).rstrip("/")
        self.client = SelfBot("secret", url=self.url)
        self.addAsyncCleanup(self.client.close)

    async def handle(self, request):
        body = await request.read()
        self.seen.append((request.method, request.raw_path, body, request.headers))
        return self.replies.pop(0) if self.replies else web.json_response({"ok": True})

    async def gateway(self, request):
        self.sockets += 1
        self.shard = request.query.get("shard")
        self.gateway_auth = request.headers.get("Authorization")
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        if self.sockets == 1:
            await ws.send_str("not json")
            await ws.send_json({"t": "READY", "d": {}})
            return ws
        for event in self.events:
            await ws.send_json(event)
        async for _ in ws:
            pass
        return ws

    async def test_send_and_auth(self):
        await self.client.messages.send("5", "hi", cards=[{"title": "x"}])
        method, path, body, headers = self.seen[0]
        self.assertEqual((method, path), ("POST", "/api/v1/channels/5/messages"))
        self.assertEqual(body, b'{"content": "hi", "cards": [{"title": "x"}]}')
        self.assertEqual(headers["Authorization"], "Bot secret")

    async def test_ids_cannot_change_the_path(self):
        await self.client.messages.react("5", "6", "👍")
        await self.client.people.get("a/../b?c")
        self.assertTrue(self.seen[0][1].endswith("/reactions/%F0%9F%91%8D"))
        self.assertEqual(self.seen[1][1], "/api/v1/people/a%2F..%2Fb%3Fc")

    async def test_query_leaves_out_none(self):
        await self.client.messages.list("5", before="9")
        self.assertEqual(self.seen[0][1], "/api/v1/channels/5/messages?before=9")

    async def test_upload(self):
        await self.client.files.upload("5", "a b.txt", b"\0data")
        method, path, body, _ = self.seen[0]
        self.assertEqual((method, body), ("POST", b"\0data"))
        self.assertTrue(re.search(r"/channels/5/files\?name=a(\+|%20)b.txt$", path))

    async def test_empty_responses(self):
        self.replies = [web.json_response([]), web.Response(status=204)]
        self.assertEqual(await self.client.apps.list(), [])
        self.assertIsNone(await self.client.posts.like("1"))

    async def test_error_hides_ids(self):
        self.replies = [web.json_response({"code": "gone", "message": "Too late"}, status=404)]
        with self.assertRaises(ApiError) as caught:
            await self.client.invites.get("hush")
        self.assertEqual((caught.exception.status, caught.exception.code), (404, "gone"))
        self.assertNotIn("hush", str(caught.exception))

    async def test_rate_limit_is_retried_then_raised(self):
        def slow():
            return web.json_response({"code": "slow_down"}, status=429, headers={"Retry-After": "0"})

        self.replies = [slow(), slow()]
        self.assertEqual(await self.client.apps.list(), {"ok": True})
        self.replies = [slow() for _ in range(4)]
        with self.assertRaises(ApiError):
            await self.client.apps.list()
        self.assertEqual(len(self.seen), 7)

    async def test_bot_reconnects_and_survives_errors(self):
        self.events = [{"t": "MESSAGE_CREATE", "d": {"channel_id": "5", "content": "hello"}}]
        bot, done = SelfBot("secret", url=self.url, shard=(0, 4)), asyncio.Event()

        @bot.on("MESSAGE_CREATE")
        async def broken(data):
            raise RuntimeError("expected in this test")

        @bot.on("MESSAGE_CREATE")
        async def answer(data):
            await bot.messages.send(data["channel_id"], data["content"])
            done.set()

        with self.assertLogs("matador", "WARNING"):
            task = asyncio.create_task(bot.start())
            await asyncio.wait_for(done.wait(), 10)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(self.sockets, 2)
        self.assertEqual(self.shard, "0,4")
        self.assertEqual(self.gateway_auth, "Bot secret")
        sent = [(method, path, body) for method, path, body, _ in self.seen]
        self.assertEqual(sent, [("POST", "/api/v1/channels/5/messages", b'{"content": "hello"}')])
        self.assertTrue(bot.http._session.closed)


if __name__ == "__main__":
    unittest.main()

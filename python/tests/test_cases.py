import asyncio
import copy
import json
import unittest
from pathlib import Path
from unittest import mock

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from matador import ApiError, Bot, Cache

CASES = Path(__file__).parents[2] / "spec" / "cases"
real_sleep = asyncio.sleep


class Cases(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app = web.Application()
        app.router.add_route("*", "/{rest:.*}", self.handle)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.bot = Bot("secret", url=f"http://localhost:{server.port}")
        self.addAsyncCleanup(self.bot.close)

    def start_case(self, answers, stop_after=None):
        self.answers, self.seen, self.waits = list(answers), [], []

        async def sleep(delay, *args):
            if not delay:
                return await real_sleep(delay, *args)
            self.waits.append(delay)
            if len(self.waits) == stop_after:
                raise asyncio.CancelledError

        return mock.patch("asyncio.sleep", sleep)

    async def handle(self, request):
        body = await request.read()
        self.seen.append({
            "path": request.raw_path.partition("?")[0].removeprefix("/api/v1"), "query": dict(request.query),
            "json": json.loads(body) if body else None,
        })
        answer = self.answers.pop(0)
        if isinstance(answer, int):
            return web.Response(status=answer)
        if isinstance(answer, str):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            if answer == "ready":
                await ws.send_json({"t": "READY", "d": {}})
            return ws
        if "json" in answer:
            return web.json_response(answer["json"], status=answer["status"], headers=answer.get("headers"))
        return web.Response(status=answer["status"], text=answer.get("text"), headers=answer.get("headers"))

    async def test_http(self):
        for case in json.loads((CASES / "http.json").read_text()):
            call = case["call"]
            request = self.bot.request(
                call["method"], call["route"], *call.get("ids", ()), query=call.get("query"), body=call.get("body"),
            )
            with self.subTest(case["name"]), self.start_case(case["answers"]):
                if "error" in case:
                    with self.assertRaises(ApiError) as caught:
                        await request
                    error = caught.exception
                    self.assertEqual(
                        {"status": error.status, "code": error.code, "message": error.message}, case["error"],
                    )
                elif "refused" in case:
                    with self.assertRaises(ValueError):
                        await request
                else:
                    self.assertEqual(await request, case["result"])
                self.assertEqual(self.waits, case["waits"])
                self.assertEqual(self.answers, [])
                if "sent" in case:
                    self.assertEqual(self.seen, [case["sent"]])

    async def test_gateway(self):
        for case in json.loads((CASES / "gateway.json").read_text()):
            stop_after = None if "error" in case else len(case["waits"])
            with self.subTest(case["name"]), self.start_case(case["connections"], stop_after):
                if "error" in case:
                    with self.assertRaises(aiohttp.WSServerHandshakeError) as caught:
                        await self.bot.listen()
                    self.assertEqual(caught.exception.status, case["error"])
                else:
                    with self.assertRaises(asyncio.CancelledError):
                        await self.bot.listen()
                self.assertEqual(self.waits, case["waits"])
                self.assertEqual(self.answers, [])

    def test_cache(self):
        cases = json.loads((CASES / "cache.json").read_text())
        for case in cases["cases"]:
            cache = Cache()
            cache.update("READY", copy.deepcopy(cases["ready"]))
            for step in case["steps"]:
                with self.subTest(case["name"], step=step):
                    if "event" in step:
                        before = cache.update(step["event"], copy.deepcopy(step["data"]))
                        if "before" in step:
                            self.assertEqual(before, step["before"])
                        continue
                    name, *args = step["get"]
                    found = getattr(cache, name)
                    found = found(*args) if callable(found) else found
                    self.assertEqual("highest" if found == float("inf") else found, step["is"])


if __name__ == "__main__":
    unittest.main()

import base64
import hashlib
import unittest
from urllib.parse import parse_qs, urlsplit

from aiohttp import web
from aiohttp.test_utils import TestServer

from matador import ApiError, OAuthApp, SignInError


class SignInWithMatador(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.seen, self.replies = [], []
        app = web.Application()
        app.router.add_route("*", "/{rest:.*}", self.handle)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.url = f"http://localhost:{server.port}"
        self.app = self.make(secret="shh")

    def make(self, **options):
        app = OAuthApp(7, "https://example.com/back?a=1", url=self.url, **options)
        self.addAsyncCleanup(app.close)
        return app

    async def handle(self, request):
        path = request.path.removeprefix("/api/v1")
        self.seen.append((request.method, path, dict(await request.post()), request.headers.get("Authorization")))
        return self.replies.pop(0) if self.replies else web.json_response({"access_token": "a"})

    async def test_start(self):
        started, other = self.app.start("identify", "servers.join"), self.app.start()
        address = urlsplit(started.url)
        query = {name: value[0] for name, value in parse_qs(address.query).items()}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(started.verifier.encode()).digest()).decode().rstrip("=")
        self.assertEqual(f"{address.scheme}://{address.netloc}{address.path}", f"{self.url}/authorize")
        self.assertEqual(query, {
            "client_id": "7", "redirect_uri": "https://example.com/back?a=1", "response_type": "code",
            "scope": "identify servers.join", "state": started.state,
            "code_challenge": challenge, "code_challenge_method": "S256",
        })
        self.assertNotIn(started.verifier, started.url)
        self.assertFalse(set(started) & set(other))

    async def test_finish_refresh_and_revoke(self):
        tokens = await self.app.finish({"code": "c", "state": "s", "iss": self.url}, "s", "v")
        self.assertEqual(tokens, {"access_token": "a"})
        await self.app.refresh("r")
        await self.make().revoke("t")
        client = {"client_id": "7", "client_secret": "shh"}
        self.assertEqual(self.seen, [
            ("POST", "/oauth/token", {"grant_type": "authorization_code", "code": "c", "code_verifier": "v",
                                      "redirect_uri": "https://example.com/back?a=1", **client}, None),
            ("POST", "/oauth/token", {"grant_type": "refresh_token", "refresh_token": "r", **client}, None),
            ("POST", "/oauth/revoke", {"token": "t", "client_id": "7"}, None),
        ])

    async def test_finish_refuses_other_sign_ins(self):
        good = {"code": "c", "state": "s"}
        for query, state in (
            (good, "other"), (good, None), (good, ""), ({"code": "c"}, "s"), ({"code": "c", "state": "é"}, "s"),
            ({**good, "iss": "https://example.com"}, "s"), ({"state": "s", "error": "access_denied"}, "s"),
            ({"state": "s"}, "s"),
        ):
            with self.subTest(query=query, state=state), self.assertRaises(SignInError):
                await self.app.finish(query, state, "v")
        self.assertEqual(self.seen, [])

    async def test_using_the_token(self):
        await self.app.me("abc")
        await self.app.servers("abc")
        self.assertEqual(self.seen, [
            ("GET", "/oauth/me", {}, "Bearer abc"),
            ("GET", "/oauth/servers", {}, "Bearer abc"),
        ])

    async def test_errors_are_explained(self):
        self.replies = [web.json_response({"error": "invalid_grant", "error_description": "Too late"}, status=400)]
        with self.assertRaises(ApiError) as caught:
            await self.app.refresh("r")
        self.assertEqual((caught.exception.code, caught.exception.message), ("invalid_grant", "Too late"))

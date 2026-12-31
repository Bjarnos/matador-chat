import base64
import hashlib
import hmac
import secrets
from typing import NamedTuple
from urllib.parse import quote, urlencode

from .http import DEFAULT_URL, Http
from .selfbot import SignInError


class Started(NamedTuple):
    """A sign-in that `OAuthApp.start` began. Send the person to `url` and keep the rest for `OAuthApp.finish`."""

    url: str
    state: str
    verifier: str


class OAuthApp:
    """Lets people sign in to your website or program with their Matador account.

    ```python
    app = OAuthApp("client id", "https://example.com/back", secret="client secret")

    started = app.start("identify", "servers.join")
    # Keep started.state and started.verifier in the session of this visitor, and send them to started.url.
    # They come back to https://example.com/back?code=...&state=..., where you pass on that query:
    tokens = await app.finish(query, state, verifier)
    person = await app.me(tokens["access_token"])
    await bot.members.add(server_id, tokens["access_token"])
    ```

    - `client_id`: from **OAuth2** in the developer portal
    - `redirect_uri`: where people come back to. Add the same address in the developer portal
    - `secret`: the client secret. Leave it out in programs that people run themselves, as they could read it

    Use it with `async with`, or call `close` at the end.
    """

    def __init__(self, client_id, redirect_uri, *, secret=None, url=DEFAULT_URL, retries=3):
        self.client_id = str(client_id)
        self.redirect_uri = redirect_uri
        self._secret = secret
        self._url = url.rstrip("/")
        self._http = Http(url=url, retries=retries)

    def start(self, *scopes):
        """Begin a sign-in and return a `Started`. Make a new one for each visitor.

        - `identify`: get the name and picture with `me`
        - `email`: also get the email address
        - `servers`: list their servers with `servers`
        - `servers.join`: add them to a server with `Bot.members.add`
        - `openid`: get a signed `id_token` as well. This library does not check its signature
        """
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        query = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(scopes or ("identify",)),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return Started(f"{self._url}/authorize?{urlencode(query, quote_via=quote)}", state, verifier)

    async def finish(self, query, state, verifier):
        """Finish a sign-in within a minute after someone came back, and return the tokens as a dict.

        - `query`: the query of the address they came back to, as a dict
        - `state` and `verifier`: from the `Started` of the same visitor

        The `access_token` works for `expires_in` seconds, which is an hour. Get a new one with `refresh` and the `refresh_token`.
        This raises `matador.SignInError` if they refused, or if this is not the sign-in that you started.
        """
        if not state or not hmac.compare_digest(query.get("state", "").encode(), state.encode()):
            raise SignInError("This is not the sign-in that was started here")
        if query.get("iss", self._url) != self._url:
            raise SignInError("This sign-in did not come from Matador")
        if query.get("error"):
            raise SignInError(f"Matador did not allow the sign-in: {query['error']}")
        if not query.get("code"):
            raise SignInError("There is no code in the query")
        return await self._post(
            "/oauth/token", grant_type="authorization_code",
            code=query["code"], redirect_uri=self.redirect_uri, code_verifier=verifier,
        )

    async def refresh(self, refresh_token):
        """Get new tokens. **A refresh token works once**, so save the new one. It lasts 30 days."""
        return await self._post("/oauth/token", grant_type="refresh_token", refresh_token=refresh_token)

    async def revoke(self, token):
        """Make an access or refresh token stop working, for example when someone signs out."""
        return await self._post("/oauth/revoke", token=token)

    async def me(self, access_token):
        """Get who signed in, with their `id`, `name`, `preferred_username` and `picture`.

        This needs the scope `identify`.
        """
        return await self._get("/oauth/me", access_token)

    async def servers(self, access_token):
        """List the servers of the person, each with its `id`, `name`, `icon`, `permissions` and whether they are the `owner`.

        This needs the scope `servers`.
        """
        return await self._get("/oauth/servers", access_token)

    async def _post(self, route, **form):
        form["client_id"] = self.client_id
        if self._secret:
            form["client_secret"] = self._secret
        return await self._http.request("POST", route, form=form)

    async def _get(self, route, access_token):
        return await self._http.request("GET", route, headers={"Authorization": f"Bearer {access_token}"})

    async def close(self):
        """Close the connection. `async with` does this for you."""
        await self._http.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.close()

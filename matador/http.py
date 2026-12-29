import asyncio
import json
import logging
from http.cookies import Morsel
from urllib.parse import quote

import aiohttp
from yarl import URL

from .permissions import permissions_as_text

DEFAULT_URL = "https://matador.chat"
TOO_MANY_REQUESTS = 429
MAX_RETRY_DELAY = 60

log = logging.getLogger("matador")


class ApiError(Exception):
    """Matador refused a request.

    - `status`: the HTTP status, such as 403
    - `code`: a short name for programs, such as `"forbidden"`, or `None`
    - `message`: the explanation for people
    """

    def __init__(self, status, code, message, where):
        super().__init__(f"{where}: {status} {code or ''} {message or ''}".rstrip())
        self.status = status
        self.code = code
        self.message = message


async def read(response, where):
    # Return the parsed JSON, the raw bytes of anything else, or None if empty.
    raw = await response.read()
    data = raw or None
    if raw and "json" in response.headers.get("content-type", ""):
        try:
            data = json.loads(raw)
        except ValueError:
            pass

    if response.status < 400:
        return data
    if isinstance(data, dict) and data:
        raise ApiError(response.status, data.get("code") or data.get("error"),
                       data.get("message") or data.get("error_description"), where)
    raise ApiError(response.status, None, raw[:200].decode(errors="replace"), where)


def retry_delay(response):
    try:
        return float(response.headers.get("Retry-After", 1))
    except ValueError:
        return 1


class Http:
    def __init__(self, token=None, *, url=DEFAULT_URL, scheme="Bot", retries=3):
        self.api = f"{url.rstrip('/')}/api/v1"
        self.retries = retries
        self._headers = {"Authorization": f"{scheme} {token.strip()}"} if token else {}
        self._session = None
        self._cookies = {}

    @property
    def session(self):
        if self._session is None or self._session.closed:
            cookies = self.cookies
            self._session = aiohttp.ClientSession(headers=self._headers)
            self._fill_jar(cookies)
        return self._session

    @property
    def cookies(self):
        if self._session is None:
            return dict(self._cookies)
        jar = self._session.cookie_jar.filter_cookies(URL(self.api))
        return {name: cookie.coded_value for name, cookie in jar.items()}

    @cookies.setter
    def cookies(self, cookies):
        self._cookies = dict(cookies)
        if self._session is not None:
            self._session.cookie_jar.clear()
            self._fill_jar(cookies)

    def _fill_jar(self, cookies):
        origin = URL(self.api).origin()
        for name, value in cookies.items():
            cookie = Morsel()
            cookie.set(name, value, value)  # keeps the value exactly as Matador sent it
            cookie["secure"] = origin.scheme == "https"
            self._session.cookie_jar.update_cookies({name: cookie}, origin)

    async def close(self):
        if self._session:
            await self._session.close()

    async def request(self, method, route, *ids, query=None, body=None, raw=None, content_type=None, form=None, headers=None):
        # Fill the ids into the route's {} and send body as JSON, form as a web form, or raw as it is.
        ids = [str(id) for id in ids]
        if any(id in ("", ".", "..") for id in ids):  # these would change which route the URL points to
            raise ValueError(f"{method} {route}: an id cannot be empty, '.' or '..'")
        url = self.api + route.format(*(quote(id, safe="") for id in ids))
        options = {"params": {key: str(value) for key, value in (query or {}).items() if value is not None}}
        options["headers"] = dict(headers or {})
        if raw is not None:
            options["data"] = raw
            options["headers"]["Content-Type"] = content_type or "application/octet-stream"
        elif form is not None:
            options["data"] = form
        elif body is not None:
            options["json"] = permissions_as_text(body)

        for attempt in range(self.retries + 1):
            async with self.session.request(method, url, **options) as response:
                delay = retry_delay(response)
                if response.status != TOO_MANY_REQUESTS or attempt == self.retries or delay > MAX_RETRY_DELAY:
                    return await read(response, f"{method} {route}")
            log.warning("%s %s: slowed down, trying again in %g seconds", method, route, delay)
            await asyncio.sleep(delay)

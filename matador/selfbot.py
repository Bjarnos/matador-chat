import json
import logging
import os
from pathlib import Path

from . import api
from .core import Core
from .http import TOO_MANY_REQUESTS, ApiError

log = logging.getLogger("matador")


class SignInError(Exception):
    """Signing in did not work, for example because a password or code is missing, or someone refused."""


def read_session(text):
    try:
        saved = json.loads(text)
        return saved.get("login"), {str(name): str(value) for name, value in saved["cookies"].items()}
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ValueError("This is not a saved Matador session") from None


def write_private(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.unlink(missing_ok=True)
    with open(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        file.write(text)
    partial.replace(path)


class SelfBot(Core):
    """A user account. Sign in with `sign_in`.

    Matador asks for a code each time you sign in with a password. To skip that, keep the session:

    - `session_file`: where to save the session and load it from
    - `session`: a session from `SelfBot.session`, for example out of an environment variable

    Anyone who has the session can use the account.

    **Matador's terms say that accounts for bots are made in the developer portal.**
    Automating a normal account can get it banned, we are not responsible for this.
    """

    messages: api.UserMessages
    channels: api.UserChannels
    invites: api.UserInvites
    servers: api.UserServers
    files: api.UserFiles
    auth: api.Auth
    account: api.UserAccount
    links: api.Links
    people: api.UserPeople
    interactions: api.Forms
    posts: api.UserPosts
    discover: api.Discover
    github: api.Github
    apps: api.Apps
    oauth: api.OAuth
    admin: api.Admin

    def __init__(self, token=None, *, session=None, session_file=None, **options):
        if session and session_file:
            raise ValueError("Use session or session_file, not both")
        super().__init__(token, **options)
        self._login = None
        self._session_file = Path(session_file) if session_file else None
        if session:
            self._login, self.http.cookies = read_session(session)
        elif self._session_file:
            self._load_session()
        self.messages = api.UserMessages(self.http)
        self.channels = api.UserChannels(self.http)
        self.invites = api.UserInvites(self.http)
        self.servers = api.UserServers(self.http)
        self.files = api.UserFiles(self.http)
        self.auth = api.Auth(self.http)
        self.account = api.UserAccount(self.http)
        self.links = api.Links(self.http)
        self.people = api.UserPeople(self.http)
        self.interactions = api.Forms(self.http)
        self.posts = api.UserPosts(self.http)
        self.discover = api.Discover(self.http)
        self.github = api.Github(self.http)
        self.apps = api.Apps(self.http)
        self.oauth = api.OAuth(self.http)
        self.admin = api.Admin(self.http)

    async def me(self):
        """Get the signed-in user."""
        return await self.account.me()

    @property
    def session(self):
        """The current session as text, to pass to `SelfBot(session=...)`, or `None` if there is none."""
        cookies = self.http.cookies
        return json.dumps({"login": self._login, "cookies": cookies}) if cookies else None

    async def sign_in(self, login=None, password=None, *, ask_code=None):
        """Continue the saved session, or sign in with the password if it is gone. Returns the signed-in user.

        `ask_code` is an async function that returns the two-factor code. It gets the email address the code
        was sent to, or `None`, and the reason the last code was refused, or `None`:

        ```python
        async def ask_code(mail, problem):
            return input(f"Code sent to {mail}: ")
        ```

        Without a password this only tries the saved session. It raises `matador.SignInError` if something
        is missing.
        """
        me = await self._resume(login)
        if me is not None:
            self._save_session()
            return me
        if not (login and password):
            raise SignInError("There is no session that still works, so a login and password are needed")

        self._login = login
        answer = await self.auth.login(login=login, password=password) or {}
        if answer.get("second"):
            answer = await self._enter_code(answer, ask_code)
        if answer.get("waiting"):
            raise SignInError("Matador wants you to confirm this sign-in first. Do that, then try again")
        self._save_session()
        return await self.me()

    async def _resume(self, login):
        if not self.http.cookies:
            return None
        if not (login and self._login and login != self._login):
            try:
                return await self.me()
            except ApiError as error:
                if error.status not in (401, 403):
                    raise
        self.http.cookies = {}
        return None

    async def _enter_code(self, answer, ask_code):
        if ask_code is None:
            raise SignInError("Signing in needs a two-factor code, so pass ask_code")
        problem = None
        while ticket := answer.get("second"):
            code = await ask_code(answer.get("mail"), problem)
            try:
                answer = await self.auth.second_factor(ticket=ticket, code=code.strip()) or {}
                problem = None
            except ApiError as error:
                if error.status >= 500 or error.status == TOO_MANY_REQUESTS:
                    raise
                problem = error.message or str(error)
        return answer

    def _load_session(self):
        try:
            self._login, self.http.cookies = read_session(self._session_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as error:
            log.warning("Could not load the session: %s", error)

    def _save_session(self):
        if self._session_file and (session := self.session):
            try:
                write_private(self._session_file, session + "\n")
            except OSError as error:
                log.warning("Could not save the session: %s", error)

    async def close(self):
        self._save_session()  # Matador can renew the session while connected
        await super().close()

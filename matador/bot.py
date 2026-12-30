import inspect
import os

from . import api
from .core import Core
from .http import DEFAULT_URL
from .logs import log

# Any other kind of interaction is someone using a command.
COMPONENTS = ("button", "menu", "form", "suggest")


def _read_options(raw):
    # Matador sends a dict, but its docs do not say so, so also accept a list of named values.
    if isinstance(raw, dict):
        return dict(raw)
    return {option.get("name", option.get("id")): option.get("value") for option in raw or []}


class Interaction:
    """Someone using a command, button, menu or form. Handlers get it as their first argument.

    Answer within five seconds, or call `wait` first. All the methods that answer take the
    fields of `matador.api.Messages.send` except `files`, which Matador ignores here, and `private=True` to show it only to this person.

    - `kind`: `button`, `menu`, `form` or `suggest`; anything else is a command
    - `name`: the name of the command, or the id of the button, menu or form
    - `options`: what someone filled in for a command or form
    - `typing`: for `suggest`, the name of the option that someone is typing
    - `values`: what someone picked in a menu
    - `user`: who did it, such as `ctx.user["id"]`
    - `server_id`: the server it happened in, if any
    - `message`: the `matador.Message` that the button or menu is on, or whose menu the command was picked from, if any
    - `target`: the person whose menu the command was picked from, if any, such as `ctx.target["id"]`
    - `data`: everything Matador sent
    """

    def __init__(self, bot, data):
        self.bot = bot
        self.data = data
        self.id = data["id"]
        self.token = data["token"]
        self.kind = data.get("kind")
        self.name = data.get("name") or ""
        self.options = _read_options(data.get("options"))
        self.typing = data.get("typing")
        self.values = data.get("values") or []
        self.user = data.get("user")
        self.server_id = data.get("server_id")
        self.message = bot.messages.wrap(data.get("message"))
        self.target = data.get("target")

    @property
    def argument(self):
        """The part after the colon in an id: `"yes"` for a button with the id `"vote:yes"`."""
        return self.name.partition(":")[2]

    @property
    def channel_id(self):
        """The channel it happened in."""
        if self.data.get("channel_id"):
            return self.data["channel_id"]
        channel = self.data.get("channel")
        return channel.get("id") if isinstance(channel, dict) else channel

    async def answer(self, **fields):
        """Send an answer with exactly these fields. The methods below are easier."""
        return await self.bot.interactions.answer(self.id, self.token, **fields)

    async def reply(self, content=None, **fields):
        """Answer with a message."""
        if content is not None:
            fields["content"] = content
        return await self.answer(**fields)

    async def wait(self, **fields):
        """Say that you are working on it. Give the real answer with `edit` within fifteen minutes."""
        return await self.answer(wait=True, **fields)

    async def update(self, content=None, **fields):
        """Change the message that the button is on, instead of sending a new one."""
        return await self.reply(content, update=True, **fields)

    async def show_form(self, id, title, fields):
        """Open a form. Handle what people fill in with `Bot.form`.

        `fields` is a list such as `[{"id": "text", "label": "What happened?", "long": True}]`.
        """
        return await self.answer(form={"id": id, "title": title, "fields": fields})

    async def suggest(self, choices):
        """Offer choices while someone types an option. Use this in a `Bot.suggest` handler."""
        return await self.answer(choices=choices)

    async def edit(self, content=None, **fields):
        """Change your answer, or give the real one after `wait`."""
        if content is not None:
            fields["content"] = content
        return await self.bot.interactions.edit(self.id, self.token, **fields)

    async def delete(self):
        """Take your answer back."""
        return await self.bot.interactions.delete(self.id, self.token)


class Bot(Core):
    """An official bot, signed in with the token from the developer portal.

    - `app`: the id of the app. The bot looks it up if you leave it out
    - `test_server`: only add the commands to the server with this id
    - `shard`: for large bots, such as `(0, 4)` for the first of four connections. `cache`, `wait_for` and
      `wait_for_interaction` then only cover what this shard gets, and only shard 0 sends the commands to Matador
    - `retries`: how often to try again when Matador says to slow down
    """

    members: api.BotMembers
    account: api.Account
    people: api.People
    posts: api.Posts
    commands: api.Commands
    interactions: api.Interactions

    def __init__(self, token, *, app=None, test_server=None, **options):
        super().__init__(token, **options)
        self.app = app
        self.test_server = test_server
        self.members = api.BotMembers(self.http)
        self.account = api.Account(self.http)
        self.people = api.People(self.http)
        self.posts = api.Posts(self.http)
        self.commands = api.Commands(self.http)
        self.interactions = api.Interactions(self.http)
        self._definitions = []
        self._handlers = {}

    @classmethod
    def from_env(cls, **options):
        """Make a bot with the token in the environment variable `BOT_TOKEN`."""
        token = os.environ.get("BOT_TOKEN") or os.environ.get("MATADOR_TOKEN")
        if not token:
            raise SystemExit("Set BOT_TOKEN")
        options.setdefault("url", os.environ.get("MATADOR_URL", DEFAULT_URL))
        return cls(token, **options)

    async def me(self):
        """Get the app, with the user of the bot in `bot`."""
        return await self.http.request("GET", "/bot")

    def _handle(self, kind, name):
        def add(handler):
            if (kind, name) in self._handlers:
                raise ValueError(f"{kind} {name!r} already has a handler")
            self._handlers[kind, name] = handler
            return handler

        return add

    def _find_handler(self, kind, name):
        # A handler for "vote" also gets "vote:yes" and "vote:no".
        prefix = name.partition(":")[0]
        return self._handlers.get((kind, name)) or self._handlers.get((kind, prefix))

    def command(self, name, about=None, *, options=(), **fields):
        """Handle a command. The options that people fill in become arguments of the handler.
        An option that someone leaves out is `None`, unless the argument has its own default.

        Each option is a dict with a `name`, and optionally:

        - `about`: a short description
        - `kind`: `text`, `number`, `flag`, `person`, `channel` or `role`
        - `required`: `True` if people have to fill it in
        - `choices`: a list to pick from
        - `suggest`: `True` to ask your `Bot.suggest` handler for choices while someone types

        Pass `kind="message"` or `kind="person"` to put the command in the menu of a message or person.
        The handler finds what was clicked in `Interaction.message` or `Interaction.target`.

        When the bot starts, its commands **replace the whole list** of the app.
        """
        def add(handler):
            self._handle("command", name)(handler)
            definition = {"name": name, **fields}
            if about:
                definition["about"] = about
            if options:
                definition["options"] = list(options)
            self._definitions.append(definition)
            return handler

        return add

    def button(self, id):
        """Handle a button. A handler for `"vote"` also gets ids such as `"vote:yes"`."""
        return self._handle("button", id)

    def menu(self, id):
        """Handle a menu. What someone picked is in `Interaction.values`."""
        return self._handle("menu", id)

    def form(self, id):
        """Handle a form. What someone wrote is in `Interaction.options`."""
        return self._handle("form", id)

    def suggest(self, command):
        """Offer choices for the options of a command while someone types.

        `Interaction.typing` is the name of the option, and `Interaction.options` has the text so far.
        """
        return self._handle("suggest", command)

    async def wait_for_interaction(self, id, check=None, *, timeout=None):
        """Wait until someone uses a button, menu or form, and return the `Interaction`.

        ```python
        await ctx.reply("Sure?", buttons=[{"id": "sure:yes", "label": "Yes"}, {"id": "sure:no", "label": "No"}])
        press = await bot.wait_for_interaction("sure", lambda p: p.user["id"] == ctx.user["id"], timeout=60)
        await press.reply(f"You said {press.argument}", private=True)
        ```

        Like `button`, waiting for `"sure"` also gets ids such as `"sure:yes"`. What you get here does not
        go to a handler as well, so you have to answer it. This raises `TimeoutError` if nothing came
        within `timeout` seconds. With `shard`, only interactions that this shard gets count.
        """
        def wanted(ctx):
            return id in (ctx.name, ctx.name.partition(":")[0]) and (check is None or check(ctx))

        return await self._wait(Interaction, wanted, timeout)

    def _left_out(self, handler, ctx):
        # Return None for each option without a value or a default in the handler.
        declared = next((item.get("options", ()) for item in self._definitions if item["name"] == ctx.name), ())
        missing = {option["name"] for option in declared} - ctx.options.keys()
        if not missing:
            return {}
        return {
            name: None
            for name, parameter in inspect.signature(handler).parameters.items()
            if name in missing and parameter.default is parameter.empty
        }

    def _interact(self, data):
        ctx = Interaction(self, data)
        kind = ctx.kind if ctx.kind in COMPONENTS else "command"
        if kind in ("button", "menu", "form") and self._wake(Interaction, ctx):
            return
        handler = self._find_handler(kind, ctx.name)
        if not handler:
            log.warning("No handler for %s %r", kind, ctx.name)
        elif kind == "command":
            self._spawn(handler, ctx, **ctx.options, **self._left_out(handler, ctx))
        else:
            self._spawn(handler, ctx)

    def dispatch(self, event):
        super().dispatch(event)
        if event.get("t") == "INTERACTION":
            self._interact(event["d"])

    async def prepare(self):
        if self._definitions:
            self.app = self.app or (await self.me())["id"]
            if not self.shard or self.shard[0] == 0:
                await self.commands.replace(self.app, self._definitions, server=self.test_server)

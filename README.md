# matador-chat

An async Python library for bots on [Matador](https://matador.chat). It is unofficial and not made by or connected to Matador.

```
pip install matador-chat
```

It needs Python 3.11 or newer. The [documentation](https://matador.bjarnos.dev/) lists everything you can call. For other languages, there are [docs of the API itself](https://matador.bjarnos.dev/api/).

## Making a bot

Make an app in Matador's developer portal, open **Bot** and reset the token. Then:

```python
from matador import Bot

bot = Bot("your bot token")


@bot.command("hi", "Say hi")
async def hi(ctx):
    await ctx.reply("Hello!")


@bot.on("MESSAGE_CREATE")
async def on_message(message):
    if message["content"] == "ping":
        await message.reply("pong")


bot.run()
```

- Starting a bot that has commands **replaces the app's whole command list**. While testing, use `Bot(token, test_server="server id")` to add them to one server only.
- To read messages that do not mention the bot, turn on **Message content** in the developer portal.
- Keep the token out of your code. `Bot.from_env()` reads it from the `BOT_TOKEN` environment variable.

## What you can do

| Group | For example |
|---|---|
| `bot.messages` | `send`, `edit`, `delete`, `react`, `list`, `search` |
| `bot.channels`, `bot.threads` | `create`, `edit`, `delete`, `typing`, `pin` |
| `bot.members`, `bot.roles` | `add`, `kick`, `ban`, `add_role`, `create` |
| `bot.servers`, `bot.invites`, `bot.events` | `edit`, `create`, `list` |
| `bot.hooks` | `create`, `send`, `edit_message`: posting through webhooks |
| `bot.files` | `upload` |
| `bot.account` | `edit_me` for the name, picture and status of the bot |
| `bot.cache` | `server`, `channel`, `role`, `member`, `voice`, `permissions`, `allowed`, `rank`: what the bot can see, without a request |

Commands can answer with cards, buttons, menus and forms. Handle those with `@bot.button(id)`, `@bot.menu(id)` and `@bot.form(id)`.

Commands can also be in the right-click menu of a person or message, under **Apps**:

```python
@bot.command("Say hello", kind="person")
async def hello(ctx):
    await ctx.reply(f"Hello {ctx.target['name']}!")


@bot.command("Count letters", kind="message")
async def count(ctx):
    await ctx.reply(str(len(ctx.message["content"])), private=True)
```

A few things that save work:

```python
from pathlib import Path
from matador import Permissions

await bot.messages.send(channel_id, "The report", files=[Path("report.pdf")])
await bot.roles.create(server_id, name="Helper", permissions=Permissions.KICK_MEMBERS | Permissions.MUTE_MEMBERS)
answer = await bot.wait_for("MESSAGE_CREATE", lambda m: m["channel_id"] == channel_id, timeout=60)
press = await bot.wait_for_interaction("confirm", timeout=60)
```

`bot.cache` is up to date before your handlers run. Add an argument called `before` to also get what an event replaced:

```python
@bot.on("VOICE")
async def on_voice(state, before):
    if not before:
        print("Someone joined a call")
```

### Calls

Bots can play sound in voice channels and direct messages. Install the extra with `pip install "matador-chat[voice]"`, then:

```python
async with await bot.voice.connect(channel_id) as call:
    await call.play("song.mp3")
```

`play` takes anything FFmpeg can read. In a direct message, `call.ring()` rings the other person. When a moderator moves the bot to another voice channel, it follows and keeps playing. Bots cannot hear others yet.

For anything the library does not cover, use `await bot.request("GET", "/channels/{}/pins", channel_id)`. When Matador refuses a request, it raises `matador.ApiError`.

### Sharding

Large bots can spread their servers over several connections. Run one process for each, with its number and the total:

```python
bot = Bot.from_env(shard=(0, 4))  # the others are (1, 4), (2, 4) and (3, 4)
```

`bot.cache`, `bot.wait_for` and `bot.wait_for_interaction` only cover the shard they run in. Only shard 0 sends the list of commands to Matador, so start that one too when you change a command. Warnings in the logs begin with the shard, such as `[shard 0/4]`.

## Signing in with Matador

`OAuthApp` lets people sign in to your website with their Matador account. Add the address they come back to under **OAuth2** in the developer portal. This example uses the web server of aiohttp:

```python
from aiohttp import web
from matador import Bot, OAuthApp

app = OAuthApp("client id", "https://example.com/back", secret="client secret")
bot = Bot("your bot token")


async def sign_in(request):
    started = app.start("identify", "servers.join")
    answer = web.HTTPFound(started.url)
    for name in ("state", "verifier"):
        answer.set_cookie(name, getattr(started, name), httponly=True, secure=True, samesite="Lax", max_age=600)
    return answer


async def back(request):
    cookies = request.cookies
    tokens = await app.finish(request.query, cookies.get("state"), cookies.get("verifier"))
    person = await app.me(tokens["access_token"])
    await bot.members.add(server_id, tokens["access_token"])
    return web.Response(text="Welcome!")
```

`app.servers` lists the servers of the person (scope `servers`), `app.refresh` gets new tokens and `app.revoke` makes a token stop working.

## User accounts

`SelfBot` controls a normal account instead of a bot:

```python
from matador import SelfBot

async def ask_code(mail, problem):
    return input(f"Code sent to {mail}: ")

async with SelfBot(session_file="session.json") as me:
    print(await me.sign_in("name", "password", ask_code=ask_code))
```

Matador asks for a code each time you sign in with a password. `session_file` keeps you signed in, so you only need a terminal the first time and again when the session ends. Where you cannot keep a file, store the text from `me.session` as a secret and pass it as `SelfBot(session=...)`. **Anyone who has the session can use your account**, so keep it out of your code and out of Git. `me.auth.logout()` ends it.

**Matador's terms say that accounts for bots are made in the developer portal and have to say that they are bots.** Automating a normal account can get it banned, we are not responsible for this.

## Examples

The [`examples`](https://github.com/Bjarnos/matador-chat/tree/main/examples) folder has a bot with commands and buttons (`official_bot.py`) and a user account that turns shortcuts such as `.shrug` in your own messages into text faces (`selfbot.py`). To run them, download the repository, put your settings in a file called `.env`, and install what they need:

```
pip install "matador-chat[examples]"
python examples/official_bot.py
```

| Example | Settings in `.env` |
|---|---|
| `official_bot.py` | `BOT_TOKEN` |
| `selfbot.py` | `MATADOR_LOGIN`, `MATADOR_PASSWORD` |

Run `selfbot.py` in a terminal the first time, so you can enter the code. It saves the session in `.matador-session.json`.

## Working on the library

You only need the `tests` and `analysis` folders to change the library itself. Run the tests with `python -m unittest tests/test_*.py`. `analysis/README.md` explains how the list of API routes is made. To preview the documentation, run `pip install pdoc` and then `pdoc ./matador matador.api matador.core matador.oauth matador.voice`.

### Releasing

```
python scripts/release.py 1.0.0
```

This runs the tests, asks for release notes, updates the version and pushes a tag. GitHub then publishes to PyPI, updates the documentation and creates a release with those notes.

## License

MIT

#!/usr/bin/env python3
import asyncio
import os
import sys
from pathlib import Path

import dotenv

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))  # lets this run without installing the library
from matador import SelfBot  # noqa: E402

dotenv.load_dotenv(ROOT / ".env")

SHORTCUTS = {
    ".shrug": r"¯\_(ツ)_/¯",
    ".flip": "(╯°□°)╯︵ ┻━┻",
}


async def log_in(bot):
    answer = await bot.auth.login(
        login=os.environ["MATADOR_LOGIN"],
        password=os.environ["MATADOR_PASSWORD"],
    )
    if isinstance(answer, dict) and (answer.get("second") or answer.get("waiting")):
        sys.exit("This account needs an extra step to sign in, which this example does not support.")
    return await bot.me()


async def main():
    async with SelfBot() as bot:
        me = await log_in(bot)
        print(f"Signed in as @{me['username']}")

        @bot.on("MESSAGE_CREATE")
        async def replace_shortcut(message):
            is_mine = message["author"]["id"] == me["id"]
            if is_mine and message["content"] in SHORTCUTS:
                await bot.messages.edit(message["channel_id"], message["id"], SHORTCUTS[message["content"]])

        try:
            await bot.listen()
        finally:
            await bot.cancel_handlers()
            await bot.auth.logout()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped")

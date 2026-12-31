#!/usr/bin/env python3
import asyncio
import os
import sys
from pathlib import Path

import dotenv

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "python"))  # lets this run without installing the library
from matador import SelfBot, SignInError  # noqa: E402

dotenv.load_dotenv(ROOT / ".env")

SESSION_FILE = ROOT / ".matador-session.json"

SHORTCUTS = {
    ".shrug": r"¯\_(ツ)_/¯",
    ".flip": "(╯°□°)╯︵ ┻━┻",
}


async def ask_code(mail, problem):
    if problem:
        print(problem)
    return input(f"Code sent to {mail}: " if mail else "Two-factor code: ")


async def sign_in(bot):
    # Without a terminal nobody can enter a code, so do not make Matador send one.
    password = os.environ["MATADOR_PASSWORD"] if sys.stdin.isatty() else None
    try:
        return await bot.sign_in(os.environ["MATADOR_LOGIN"], password, ask_code=ask_code)
    except SignInError as error:
        sys.exit(f"{error}. Run this once in a terminal to sign in.")


async def main():
    async with SelfBot(session_file=SESSION_FILE) as bot:
        me = await sign_in(bot)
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


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped")

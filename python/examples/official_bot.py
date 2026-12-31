#!/usr/bin/env python3
import sys
from pathlib import Path

import dotenv

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "python"))  # lets this run without installing the library
from matador import Bot  # noqa: E402

dotenv.load_dotenv(ROOT / ".env")
bot = Bot.from_env()


@bot.on("READY")
async def ready(data):
    print(f"Connected as @{data['me']['username']}")


@bot.command("hi", "Say hi")
async def hi(ctx):
    await ctx.reply("hi", private=True)
    await bot.messages.send(ctx.channel_id, "This is a normal message from the bot")


QUESTION = {"name": "question", "about": "What to ask", "required": True}


@bot.command("poll", "Ask the channel a question", options=[QUESTION])
async def poll(ctx, question):
    await ctx.reply(
        cards=[{"title": question}],
        buttons=[
            {"id": "vote:yes", "label": "Yes", "main": True},
            {"id": "vote:no", "label": "No"},
        ],
    )


# Handles both "vote:yes" and "vote:no"; ctx.argument is the part after the colon.
@bot.button("vote")
async def vote(ctx):
    await ctx.reply(f"You voted {ctx.argument}", private=True)


if __name__ == "__main__":
    bot.run()

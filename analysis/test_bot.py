#!/usr/bin/env python3
"""Matador test bot.

Answers /hi with "hi", then tries to post a normal message in the same channel.
Needs aiohttp (CachyOS/Arch: sudo pacman -S python-aiohttp).
"""
import asyncio
import getpass
import json
import os

import aiohttp

BASE = os.environ.get("MATADOR_URL", "https://matador.chat").rstrip("/")
API = f"{BASE}/api/v1"

# This replaces the app's whole command list each time the bot starts.
COMMANDS = [{"name": "hi", "about": "Say hi and test sending a message"}]

# Interactions that are not someone using a command.
NOT_COMMANDS = {"button", "menu", "form", "suggest"}


async def call(http, method, path, body=None):
    """Make a request and return (status, response text)."""
    async with http.request(method, f"{API}{path}", json=body) as response:
        return response.status, await response.text()


def redact(value):
    """Hide tokens so events are safe to copy and paste."""
    if isinstance(value, dict):
        return {
            k: "<hidden>" if "token" in k.lower() else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def find_channel(event):
    """The docs do not show this event in full, so accept both likely shapes."""
    channel = event.get("channel")
    if isinstance(channel, dict):
        channel = channel.get("id")
    return event.get("channel_id") or channel


async def on_interaction(http, event):
    if event.get("kind") in NOT_COMMANDS:
        return
    print("\nCommand received:", json.dumps(redact(event), indent=2))

    # 1. Answer the command (must happen within five seconds).
    status, text = await call(
        http,
        "POST",
        f"/interactions/{event['id']}/{event['token']}",
        {"content": "hi"},
    )
    print(f"1. Reply to command: {status}", "OK" if status < 300 else text)

    # 2. Try a normal message in the same channel.
    channel = find_channel(event)
    if not channel:
        print("2. Channel message: skipped, no channel id in the event above")
        return
    status, text = await call(
        http,
        "POST",
        f"/channels/{channel}/messages",
        {"content": "This is a normal message from the bot"},
    )
    print(f"2. Channel message: {status}", "OK" if status < 300 else text)


async def handle(http, event):
    """Keep one bad event from stopping the bot."""
    try:
        await on_interaction(http, event)
    except (KeyError, aiohttp.ClientError, asyncio.TimeoutError) as error:
        print("Could not handle the command:", repr(error))


async def listen(http):
    """Stay connected to the gateway, waiting longer after each failed try."""
    delay = 1
    tasks = set()
    while True:
        try:
            async with http.ws_connect(f"{API}/gateway", max_msg_size=0) as ws:
                async for message in ws:
                    if message.type != aiohttp.WSMsgType.TEXT:
                        continue
                    event = json.loads(message.data)
                    if event.get("t") == "READY":
                        delay = 1
                        print("Connected. Use /hi in Matador. Ctrl+C stops the bot.")
                    elif event.get("t") == "INTERACTION":
                        task = asyncio.create_task(handle(http, event["d"]))
                        tasks.add(task)
                        task.add_done_callback(tasks.discard)
            print(f"Gateway closed (code {ws.close_code}).")
        except aiohttp.WSServerHandshakeError as error:
            if error.status in (401, 403):
                raise SystemExit(f"Gateway refused the token ({error.status}).")
            print("Gateway error:", error.status)
        except aiohttp.ClientError as error:
            print("Connection error:", error)
        print(f"Reconnecting in {delay}s...")
        await asyncio.sleep(delay)
        delay = min(delay * 2, 60)


async def main():
    token = os.environ.get("MATADOR_TOKEN") or getpass.getpass("Bot token (hidden): ")
    headers = {"Authorization": f"Bot {token.strip()}"}
    async with aiohttp.ClientSession(headers=headers) as http:
        status, text = await call(http, "GET", "/bot")
        if status >= 300:
            raise SystemExit(f"Could not look up the app: {status} {text}")
        app_id = json.loads(text)["id"]
        status, text = await call(http, "PUT", f"/apps/{app_id}/commands", COMMANDS)
        if status >= 300:
            raise SystemExit(f"Could not register /hi: {status} {text}")
        print("Registered /hi")
        await listen(http)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped.")

"""The groups of API calls, such as `bot.messages` and `bot.channels`.

Ids are always text. Calls that send something take its fields as keyword arguments:

```python
await bot.channels.create(server_id, name="general", kind="text")
```

You can also pass them as one dict or list, with `body=`.

Matador does not document every field. Where a call does not mention its fields here, they are
not known for sure; `matador.ApiError` often names the one that is missing.
"""


import mimetypes
import re
from pathlib import Path


def _body(body, fields):
    if body is not None and fields:
        raise TypeError("pass either a body or keyword fields, not both")
    return fields or None if body is None else body


def _name_and_data(file):
    return (file.name, file.read_bytes()) if isinstance(file, Path) else file


def _content(content, fields):
    return fields if content is None else {"content": content, **fields}


class Message(dict):
    """A message. It is the dict that Matador sent, with methods to act on it.

    `message["content"]` is the text, `message["author"]` who wrote it and `message["channel_id"]` where.
    """

    def __init__(self, messages, data):
        super().__init__(data)
        self._messages = messages

    async def reply(self, content=None, **fields):
        """Answer this message and return the answer. Takes the same fields as `Messages.send`."""
        return await self._messages.send(self["channel_id"], content, reply_to=self["id"], **fields)

    async def edit(self, content=None, **fields):
        """Change this message, if it is your own, and return the new version."""
        return await self._messages.edit(self["channel_id"], self["id"], content, **fields)

    async def delete(self):
        return await self._messages.delete(self["channel_id"], self["id"])

    async def react(self, emoji):
        """Add a reaction, such as `"👍"`."""
        return await self._messages.react(self["channel_id"], self["id"], emoji)

    async def unreact(self, emoji):
        return await self._messages.unreact(self["channel_id"], self["id"], emoji)


class Group:
    """A set of related API calls."""

    def __init__(self, http):
        self._http = http
        self._request = http.request


class Messages(Group):
    """Reading, sending and changing messages."""

    def wrap(self, data):
        """Turn a dict from Matador into a `Message`."""
        return Message(self, data) if isinstance(data, dict) else data

    async def _upload_files(self, channel, fields):
        if not fields.get("files"):
            return fields
        files = Files(self._http)
        ids = [
            item if isinstance(item, str) else (await files.upload(channel, *_name_and_data(item)))["id"]
            for item in fields["files"]
        ]
        return {**fields, "files": ids}

    async def list(self, channel, *, before=None, after=None, around=None):
        """List messages, optionally `before`, `after` or `around` the message with that id."""
        messages = await self._request(
            "GET", "/channels/{}/messages", channel,
            query={"before": before, "after": after, "around": around},
        )
        return [self.wrap(message) for message in messages or []]

    async def send(self, channel, content=None, **fields):
        """Send a message and return it.

        - `cards`: up to 10, such as `{"title": "High tide", "text": "14:20", "color": "#fc2673",
          "fields": [{"name": "Height", "value": "4.2 m"}]}`
        - `buttons`: up to 25, such as `{"id": "remind", "label": "Remind me", "main": True}`
          or `{"label": "Open", "url": "https://example.com"}`
        - `menus`: up to 5, such as `{"id": "place", "hint": "Pick one",
          "choices": [{"value": "north", "label": "North"}]}`
        - `poll`: such as `{"question": "Tea?", "choices": ["Yes", "No"], "hours": 24}`
        - `reply_to`: the id of the message to answer
        - `files`: a list of files to attach. Each is a `pathlib.Path`, a tuple such as
          `("notes.txt", b"Hi")`, or the `id` from `Files.upload`

        A bot can send 10 messages in 8 seconds in each channel.
        """
        fields = await self._upload_files(channel, fields)
        return self.wrap(
            await self._request("POST", "/channels/{}/messages", channel, body=_content(content, fields))
        )

    async def edit(self, channel, message, content=None, **fields):
        """Change a message. Takes the same fields as `send`, except `files` and `poll`.

        Fields that you leave out stay as they are. An empty list of `cards` or `buttons` removes them.
        Matador ignores files and polls here.
        """
        return self.wrap(
            await self._request(
                "PATCH", "/channels/{}/messages/{}", channel, message,
                body=_content(content, fields),
            )
        )

    async def delete(self, channel, message):
        return await self._request("DELETE", "/channels/{}/messages/{}", channel, message)

    async def edits(self, channel, message):
        """List the earlier versions of a message."""
        return await self._request("GET", "/channels/{}/messages/{}/edits", channel, message)

    async def readers(self, channel, message):
        """Get who has read a message of your own in a direct message, as a dict.

        `read` has the users who read it, `sent` those it was only sent to, and `on` is whether read receipts are on.
        In a channel of a server, Matador answers that it does not exist.
        """
        return await self._request("GET", "/channels/{}/messages/{}/readers", channel, message)

    async def forward(self, channel, message, body=None, **fields):
        """Forward a message. `to` is a list of channel ids."""
        return await self._request(
            "POST", "/channels/{}/messages/{}/forward", channel, message,
            body=_body(body, fields),
        )

    async def publish(self, channel, message):
        """Send an announcement on to the channels that follow this one."""
        return await self._request("POST", "/channels/{}/messages/{}/publish", channel, message)

    async def repost_info(self, channel, message):
        return await self._request("GET", "/channels/{}/messages/{}/repost", channel, message)

    async def report(self, channel, message, body=None, **fields):
        """Report a message to the moderators, with a `reason`."""
        return await self._request(
            "POST", "/channels/{}/messages/{}/report", channel, message,
            body=_body(body, fields),
        )

    async def vote(self, channel, message, body=None, **fields):
        """Vote in a poll. `choices` is a list of positions, where 0 is the first choice."""
        return await self._request(
            "PUT", "/channels/{}/messages/{}/votes", channel, message,
            body=_body(body, fields),
        )

    async def remove_previews(self, channel, message):
        return await self._request("DELETE", "/channels/{}/messages/{}/previews", channel, message)

    async def react(self, channel, message, emoji):
        """Add a reaction, such as `"👍"`."""
        return await self._request("PUT", "/channels/{}/messages/{}/reactions/{}", channel, message, emoji)

    async def unreact(self, channel, message, emoji):
        return await self._request("DELETE", "/channels/{}/messages/{}/reactions/{}", channel, message, emoji)

    async def search(self, q, *, channel=None, server=None, before=None):
        """Search for messages, optionally in one channel or server."""
        return await self._request(
            "GET", "/search",
            query={"q": q, "channel": channel, "server": server, "before": before},
        )


class UserMessages(Messages):
    """Only for user accounts; bots are refused these."""

    async def press(self, channel, message, body=None, **fields):
        return await self._request(
            "POST", "/channels/{}/messages/{}/press", channel, message,
            body=_body(body, fields),
        )


class Channels(Group):
    """Channels, their pins and their permissions."""

    async def create(self, server, body=None, **fields):
        """Make a channel.

        - `name`
        - `kind`: `text`, `voice`, `category`, `announcement`, `forum` or `stage`
        """
        return await self._request("POST", "/servers/{}/channels", server, body=_body(body, fields))

    async def reorder(self, server, body=None, **fields):
        """Change the order of the channels. Matador expects a list as `body`."""
        return await self._request("PUT", "/servers/{}/channels", server, body=_body(body, fields))

    async def edit(self, channel, body=None, **fields):
        """Change a channel, for example its `topic`."""
        return await self._request("PATCH", "/channels/{}", channel, body=_body(body, fields))

    async def delete(self, channel):
        return await self._request("DELETE", "/channels/{}", channel)

    async def typing(self, channel):
        """Show that you are typing."""
        return await self._request("POST", "/channels/{}/typing", channel)

    async def mark_read(self, channel, body=None, **fields):
        return await self._request("PUT", "/channels/{}/read", channel, body=_body(body, fields))

    async def mark_unread(self, channel, message):
        """Mark the channel as unread, starting at a message."""
        return await self._request("PUT", "/channels/{}/unread/{}", channel, message)

    async def follow(self, channel, body=None, **fields):
        """Repost the messages of an announcement channel in the channel with the id `target`."""
        return await self._request("POST", "/channels/{}/follow", channel, body=_body(body, fields))

    async def set_overwrite(self, channel, target, body=None, **fields):
        """Change what one member or role may do in a channel.

        - `member`: `True` for a member, `False` for a role
        - `allow` and `deny`: `matador.Permissions`. Matador needs both; use `Permissions(0)` for none
        """
        return await self._request(
            "PUT", "/channels/{}/overwrites/{}", channel, target,
            body={"target": target, **(_body(body, fields) or {})},
        )

    async def delete_overwrite(self, channel, target):
        return await self._request("DELETE", "/channels/{}/overwrites/{}", channel, target)

    async def pins(self, channel):
        return await self._request("GET", "/channels/{}/pins", channel)

    async def pin(self, channel, message):
        return await self._request("PUT", "/channels/{}/pins/{}", channel, message)

    async def unpin(self, channel, message):
        return await self._request("DELETE", "/channels/{}/pins/{}", channel, message)

    async def commands(self, channel):
        """List the commands people can use in the channel."""
        return await self._request("GET", "/channels/{}/commands", channel)


class UserChannels(Channels):
    """Only for user accounts; bots are refused these."""

    async def use_command(self, channel, command, body=None, **fields):
        return await self._request(
            "POST", "/channels/{}/commands/{}", channel, command,
            body=_body(body, fields),
        )


class Threads(Group):
    """Threads inside channels."""

    async def list(self, channel):
        return await self._request("GET", "/channels/{}/threads", channel)

    async def create(self, channel, body=None, **fields):
        """Start a thread, or a post if the channel is a forum.

        - `name`: the title
        - `first`: the first message, such as `{"content": "Hi"}`
        """
        return await self._request("POST", "/channels/{}/threads", channel, body=_body(body, fields))

    async def create_from_message(self, channel, message, body=None, **fields):
        """Start a thread with the given `name` on a message."""
        return await self._request(
            "POST", "/channels/{}/messages/{}/thread", channel, message,
            body=_body(body, fields),
        )

    async def edit(self, thread, body=None, **fields):
        """Change the `name` of a thread or forum post, or close it with `closed=True`."""
        return await self._request("PATCH", "/threads/{}", thread, body=_body(body, fields))

    async def delete(self, thread):
        return await self._request("DELETE", "/threads/{}", thread)

    async def join(self, thread):
        return await self._request("PUT", "/threads/{}/me", thread)

    async def leave(self, thread):
        return await self._request("DELETE", "/threads/{}/me", thread)


class Dms(Group):
    """Direct messages and group chats. Bots cannot make groups."""

    async def open(self, body=None, **fields):
        """Open a conversation. `users` is a list of user ids."""
        return await self._request("POST", "/dms", body=_body(body, fields))

    async def edit(self, dm, body=None, **fields):
        """Change a group, such as its `name`. This does not work in a conversation with one person."""
        return await self._request("PATCH", "/dms/{}", dm, body=_body(body, fields))

    async def leave(self, dm):
        """Close a conversation with one person, which `open` opens again, or leave a group."""
        return await self._request("DELETE", "/dms/{}", dm)

    async def add_person(self, dm, person):
        """Add someone to a group. This does not work in a conversation with one person."""
        return await self._request("PUT", "/dms/{}/users/{}", dm, person)

    async def remove_person(self, dm, person):
        """Remove someone from a group. This does not work in a conversation with one person."""
        return await self._request("DELETE", "/dms/{}/users/{}", dm, person)


class Files(Group):
    """Uploading and downloading files."""

    async def upload(self, channel, name, data, content_type=None):
        """Upload a file to a channel. `data` is its content as bytes.

        This does not send it yet. To do both at once, use the `files` of `Messages.send`.
        Matador finds out the kind of file from its content, and ignores its name and `content_type` for this.
        Text, JSON and PDF files become `application/octet-stream`.
        """
        content_type = content_type or mimetypes.guess_type(name)[0]
        return await self._request(
            "POST", "/channels/{}/files", channel,
            query={"name": name}, raw=data, content_type=content_type,
        )

    async def upload_media(self, data, content_type):
        """Upload a PNG, JPEG, WebP or GIF as bytes, for example for an emoji, and return its name."""
        return await self._request("POST", "/media", raw=data, content_type=content_type)

    async def get(self, file, name):
        return await self._request("GET", "/files/{}/{}", file, name)

    async def media(self, media):
        """Download a picture. Leave out the `u-` that names from `upload_media` start with."""
        return await self._request("GET", "/media/{}", media)


class UserFiles(Files):
    """Only for user accounts; bots are refused these."""

    async def upload_for_post(self, name, data):
        return await self._request("POST", "/post-files", query={"name": name}, raw=data)


class Servers(Group):
    """Servers and their settings."""

    async def edit(self, server, body=None, **fields):
        return await self._request("PATCH", "/servers/{}", server, body=_body(body, fields))

    async def delete(self, server):
        """Delete a server. Only its owner can do this, and a bot cannot be the owner."""
        return await self._request("DELETE", "/servers/{}", server)

    async def mark_read(self, server):
        return await self._request("POST", "/servers/{}/read", server)

    async def report(self, server, body=None, **fields):
        """Report a server to Matador, with a `reason`."""
        return await self._request("POST", "/servers/{}/report", server, body=_body(body, fields))

    async def transfer(self, server, body=None, **fields):
        """Give the server to the member with the id `user_id`. **You cannot undo this yourself.**

        Only its owner can do this, and a bot cannot be the owner.
        """
        return await self._request("PUT", "/servers/{}/owner", server, body=_body(body, fields))

    async def follow(self, server):
        return await self._request("PUT", "/servers/{}/follow", server)

    async def unfollow(self, server):
        return await self._request("DELETE", "/servers/{}/follow", server)

    async def hide_suggestion(self, server):
        return await self._request("PUT", "/servers/{}/pass", server)

    async def audit_log(self, server):
        return await self._request("GET", "/servers/{}/audit", server)

    async def apps(self, server):
        return await self._request("GET", "/servers/{}/apps", server)

    async def reports(self, server):
        return await self._request("GET", "/servers/{}/reports", server)

    async def close_report(self, server, report):
        return await self._request("DELETE", "/servers/{}/reports/{}", server, report)

    async def filters(self, server):
        """Get the word, link and spam filters."""
        return await self._request("GET", "/servers/{}/filters", server)

    async def set_filters(self, server, body=None, **fields):
        """Replace the filters. Takes the same fields that `filters` returns."""
        return await self._request("PUT", "/servers/{}/filters", server, body=_body(body, fields))

    async def listing(self, server):
        """Get how the server appears in discovery."""
        return await self._request("GET", "/servers/{}/listing", server)

    async def set_listing(self, server, body=None, **fields):
        """Change how the server appears in discovery. This needs a server with a badge."""
        return await self._request("PUT", "/servers/{}/listing", server, body=_body(body, fields))

    async def program(self, server):
        return await self._request("GET", "/servers/{}/program", server)

    async def ask_program(self, server, body=None, **fields):
        """Ask Matador for a `badge`, such as `"verified"`, and say `why`."""
        return await self._request("POST", "/servers/{}/ask", server, body=_body(body, fields))

    async def asked(self, server):
        """Get the request made with `ask_program`, or `None`."""
        return await self._request("GET", "/servers/{}/ask", server)

    async def withdraw_ask(self, server):
        return await self._request("DELETE", "/servers/{}/ask", server)

    async def set_vanity(self, server, body=None, **fields):
        """Choose the `word` in the invite link of the server. This needs a server with a badge."""
        return await self._request("PUT", "/servers/{}/vanity", server, body=_body(body, fields))

    async def set_tag(self, server, body=None, **fields):
        """Set the server tag, with `text`, `kind` and `color`. This needs a server with a badge."""
        return await self._request("PUT", "/servers/{}/tag", server, body=_body(body, fields))

    async def remove_tag(self, server):
        return await self._request("DELETE", "/servers/{}/tag", server)

    async def add_emoji(self, server, body=None, **fields):
        """Add an emoji. `name` is its name and `picture` comes from `Files.upload_media`."""
        return await self._request("POST", "/servers/{}/emoji", server, body=_body(body, fields))

    async def delete_emoji(self, server, emoji):
        return await self._request("DELETE", "/servers/{}/emoji/{}", server, emoji)


class UserServers(Servers):
    """Only for user accounts; bots are refused these."""

    async def create(self, body=None, **fields):
        """Make a server and return it. Matador needs both a `name` and an `icon`."""
        return await self._request("POST", "/servers", body=_body(body, fields))


class Members(Group):
    """Members of a server: roles, kicks and bans."""

    async def edit(self, server, person, body=None, **fields):
        """Change a member.

        - `nick`: their nickname in this server; empty text removes it
        - `quiet`: how many minutes they cannot talk, up to 28 days; 0 ends it
        """
        return await self._request(
            "PATCH", "/servers/{}/members/{}", server, person,
            body=_body(body, fields),
        )

    async def kick(self, server, person):
        return await self._request("DELETE", "/servers/{}/members/{}", server, person)

    async def leave(self, server):
        """Leave the server yourself."""
        return await self._request("DELETE", "/servers/{}/members/me", server)

    async def add_role(self, server, person, role):
        return await self._request("PUT", "/servers/{}/members/{}/roles/{}", server, person, role)

    async def remove_role(self, server, person, role):
        return await self._request("DELETE", "/servers/{}/members/{}/roles/{}", server, person, role)

    async def bans(self, server):
        return await self._request("GET", "/servers/{}/bans", server)

    async def ban(self, server, person, body=None, **fields):
        """Ban someone, optionally with a `reason`.

        `hours` **also deletes their messages**, probably those of the last so many hours. It does not end the ban.
        """
        return await self._request("PUT", "/servers/{}/bans/{}", server, person, body=_body(body, fields))

    async def unban(self, server, person):
        return await self._request("DELETE", "/servers/{}/bans/{}", server, person)


class BotMembers(Members):
    """Members of a server: roles, kicks and bans."""

    async def add(self, server, access_token):
        """Add someone to a server that the bot is in.

        They have to sign in to your app with the scope `servers.join` first. `access_token` comes from
        `matador.OAuthApp.finish`.
        """
        return await self._request("PUT", "/oauth/servers/{}", server, body={"access_token": access_token})


class Roles(Group):
    """Roles in a server."""

    async def create(self, server, body=None, **fields):
        """Make a role and return its id.

        - `name`
        - `permissions`: `matador.Permissions`; `Permissions(0)` gives none
        """
        return await self._request("POST", "/servers/{}/roles", server, body=_body(body, fields))

    async def reorder(self, server, body=None, **fields):
        """Change the order of the roles. Matador expects a list as `body`."""
        return await self._request("PUT", "/servers/{}/roles", server, body=_body(body, fields))

    async def edit(self, server, role, body=None, **fields):
        """Change a role, for example its `name`."""
        return await self._request("PATCH", "/servers/{}/roles/{}", server, role, body=_body(body, fields))

    async def delete(self, server, role):
        return await self._request("DELETE", "/servers/{}/roles/{}", server, role)


class Events(Group):
    """Planned events in a server."""

    async def create(self, server, body=None, **fields):
        """Plan an event. This returns nothing; the new event is in the `events` of `SERVER_UPDATE`.

        - `name`
        - `starts` and `ends`: times in seconds since 1970
        - `place`: where it happens
        """
        return await self._request("POST", "/servers/{}/events", server, body=_body(body, fields))

    async def edit(self, server, event, body=None, **fields):
        """Change an event. Send all the fields of `create`."""
        return await self._request("PUT", "/servers/{}/events/{}", server, event, body=_body(body, fields))

    async def delete(self, server, event):
        return await self._request("DELETE", "/servers/{}/events/{}", server, event)

    async def going(self, server, event):
        return await self._request("PUT", "/servers/{}/events/{}/going", server, event)

    async def not_going(self, server, event):
        return await self._request("DELETE", "/servers/{}/events/{}/going", server, event)


class Invites(Group):
    """Invites to a server."""

    async def list(self, server):
        return await self._request("GET", "/servers/{}/invites", server)

    async def create(self, server, body=None, **fields):
        """Make an invite and return it. Its `code` is the last part of the link. No fields are needed."""
        return await self._request("POST", "/servers/{}/invites", server, body=_body(body, fields))

    async def get(self, code):
        return await self._request("GET", "/invites/{}", code)

    async def delete(self, code):
        return await self._request("DELETE", "/invites/{}", code)


class UserInvites(Invites):
    """Only for user accounts; bots are refused these."""

    async def accept(self, code):
        return await self._request("POST", "/invites/{}", code)


def _hook_ids(address):
    # Only the id and key are used, so that the bot token never goes to another site.
    match = re.search(r"/webhooks/([^/?#]+)/([^/?#]+)/?$", address)
    if not match:
        raise ValueError("this is not the address of a webhook; it should end in /webhooks/<id>/<key>")
    return match.groups()


class Hooks(Group):
    """Webhooks, which let other services post in a channel.

    ```python
    hook = await bot.hooks.create(server_id, name="News", channel_id=channel_id)
    await bot.hooks.send(hook["path"], "Build 12 passed", name="CI")
    ```

    **Anyone who has the address of a webhook can post with it**, so keep it as safe as a token.
    """

    async def list(self, server):
        return await self._request("GET", "/servers/{}/hooks", server)

    async def create(self, server, body=None, **fields):
        """Make a webhook called `name` that posts in the channel `channel_id`.

        The answer has the `hook` and its `path`, the address to `send` to. Matador only shows it once.
        """
        return await self._request("POST", "/servers/{}/hooks", server, body=_body(body, fields))

    async def edit(self, hook, body=None, **fields):
        return await self._request("PATCH", "/hooks/{}", hook, body=_body(body, fields))

    async def delete(self, hook):
        return await self._request("DELETE", "/hooks/{}", hook)

    async def new_key(self, hook):
        """Replace the secret part of the address. The old address stops working.

        The new one is in the `path` of the answer.
        """
        return await self._request("POST", "/hooks/{}/key", hook)

    async def send(self, address, content=None, **fields):
        """Post a message through a webhook and return it as a dict.

        - `address`: the address you copied from Matador, or the `path` from `create` or `new_key`
        - `cards`: the same as in `Messages.send`
        - `name`: the name to show for this message

        A webhook can post 30 times a minute.
        """
        return await self._request("POST", "/webhooks/{}/{}", *_hook_ids(address), body=_content(content, fields))

    async def edit_message(self, address, message, content=None, **fields):
        """Change a message that the webhook with this address posted, and return the new version.

        Send the `cards` again to keep them: unlike with `Messages.edit`, leaving them out removes them.
        """
        return await self._request(
            "PATCH", "/webhooks/{}/{}/messages/{}", *_hook_ids(address), message,
            body=_content(content, fields),
        )

    async def delete_message(self, address, message):
        """Delete a message that the webhook with this address posted."""
        return await self._request("DELETE", "/webhooks/{}/{}/messages/{}", *_hook_ids(address), message)


class Voice(Group):
    """Calls. Use `connect` to play sound; the other methods only make the requests."""

    def __init__(self, http):
        super().__init__(http)
        self._calls = set()

    async def connect(self, channel):
        """Join a call and return a `matador.voice.Call`, which can play sound.

        This needs `pip install matador-chat[voice]`. The bot can be in one call at a time, so it leaves
        the call it was in. The bot cannot hear others.
        """
        try:
            from .voice import Call
        except ImportError as error:
            raise ImportError("Calls need more packages: pip install matador-chat[voice]") from error
        await self._leave_calls()
        call = Call(self, channel)
        self._calls.add(call)
        await call._open()
        return call

    async def _leave_calls(self):
        for call in list(self._calls):
            await call.leave()

    def _call_ended(self, channel):
        # Someone else ended it, such as a moderator.
        for call in list(self._calls):
            if call.channel == channel and call.seat is not None:
                call._end()

    def _call_moved(self, channel):
        for call in list(self._calls):
            if channel is None:  # disconnected by a moderator
                call._end()
            else:
                call._move_to(channel)

    async def join(self, channel, body=None, **fields):
        """Join a call without handling sound; `connect` is easier. `offer` is a WebRTC offer, as SDP text.

        This returns the `answer` as SDP text and your `state`, with your `seat`.
        """
        return await self._request("PUT", "/voice/{}", channel, body=_body(body, fields))

    async def update(self, body=None, **fields):
        return await self._request("PATCH", "/voice", body=_body(body, fields))

    async def leave(self, seat=None):
        """Leave the call you are in."""
        return await self._request("DELETE", "/voice", query={"seat": seat})

    async def edit_person(self, channel, person, body=None, **fields):
        return await self._request(
            "PATCH", "/channels/{}/voice/{}", channel, person,
            body=_body(body, fields),
        )

    async def disconnect_person(self, channel, person):
        return await self._request("DELETE", "/channels/{}/voice/{}", channel, person)

    async def ring(self, dm):
        """Ring the others in a direct message or group chat. You have to `join` its call first."""
        return await self._request("POST", "/channels/{}/ring", dm)

    async def decline_ring(self, channel):
        return await self._request("DELETE", "/channels/{}/ring", channel)


class Commands(Group):
    """The commands of a bot.

    `matador.Bot.command` registers commands for you, so you rarely need these.
    """

    async def list(self, app):
        return await self._request("GET", "/apps/{}/commands", app)

    async def create(self, app, *, server=None, **fields):
        """Add one command, optionally in one `server` only."""
        if server is not None:
            fields["server_id"] = server  # unlike PUT, this route ignores ?server=
        return await self._request("POST", "/apps/{}/commands", app, body=fields)

    async def replace(self, app, commands, *, server=None):
        """Replace the whole list of commands. Any command that is not in the new list is removed."""
        return await self._request("PUT", "/apps/{}/commands", app, query={"server": server}, body=commands)

    async def delete(self, app, command):
        return await self._request("DELETE", "/apps/{}/commands/{}", app, command)


class Interactions(Group):
    """Answering commands, buttons, menus and forms. `matador.Interaction` is easier to use."""

    async def answer(self, interaction, token, **fields):
        return await self._request("POST", "/interactions/{}/{}", interaction, token, body=fields)

    async def edit(self, interaction, token, **fields):
        return await self._request("PATCH", "/interactions/{}/{}", interaction, token, body=fields)

    async def delete(self, interaction, token):
        return await self._request("DELETE", "/interactions/{}/{}", interaction, token)


class Auth(Group):
    """Signing in and out of a user account."""

    async def door(self):
        """Get whether new accounts can be made."""
        return await self._request("GET", "/door")

    async def login(self, body=None, **fields):
        """Sign in with `login` (a username or email address) and `password`.

        The answer has `second` if the account also needs a two-factor code, and `waiting`
        if the sign-in has to be confirmed first. `SelfBot.sign_in` handles the code for you.
        """
        return await self._request("POST", "/auth/login", body=_body(body, fields))

    async def register(self, body=None, **fields):
        return await self._request("POST", "/auth/register", body=_body(body, fields))

    async def logout(self):
        return await self._request("POST", "/auth/logout")

    async def second_factor(self, body=None, **fields):
        """Finish signing in with the `code`. `ticket` is the `second` from the answer to `login`."""
        return await self._request("POST", "/auth/second", body=_body(body, fields))

    async def verify_email(self, body=None, **fields):
        return await self._request("POST", "/auth/verify", body=_body(body, fields))

    async def forgot_password(self, body=None, **fields):
        return await self._request("POST", "/auth/forgot", body=_body(body, fields))

    async def reset_password(self, body=None, **fields):
        return await self._request("POST", "/auth/reset", body=_body(body, fields))

    async def start_passkey(self, body=None, **fields):
        return await self._request("POST", "/auth/passkey/start", body=_body(body, fields))

    async def passkey(self, body=None, **fields):
        return await self._request("POST", "/auth/passkey", body=_body(body, fields))

    async def start_link(self, body=None, **fields):
        return await self._request("POST", "/auth/link", body=_body(body, fields))

    async def claim_link(self, body=None, **fields):
        return await self._request("POST", "/auth/link/claim", body=_body(body, fields))

    async def proof(self):
        """Get the check a visitor has to pass; answer it with `prove`."""
        return await self._request("GET", "/auth/prove")

    async def prove(self, body=None, **fields):
        return await self._request("POST", "/auth/prove", body=_body(body, fields))

    async def sessions(self):
        return await self._request("GET", "/auth/sessions")

    async def end_session(self, session):
        return await self._request("DELETE", "/auth/sessions/{}", session)


class Account(Group):
    """The profile and notifications of the user or bot that is signed in."""

    async def me(self):
        """Get the profile, with settings such as `presence`."""
        return await self._request("GET", "/me")

    async def edit_me(self, body=None, **fields):
        """Change the `name`, `bio`, `status`, `avatar` or `presence`, such as `"idle"`.

        `avatar` is the name of a built-in picture, such as `"star"`, or comes from `Files.upload_media`.
        """
        return await self._request("PATCH", "/me", body=_body(body, fields))

    async def set_notifications(self, target, body=None, **fields):
        """Set how much to hear about a channel or server, for example `level="all"`."""
        return await self._request("PUT", "/notify/{}", target, body=_body(body, fields))

    async def reset_notifications(self, target):
        return await self._request("DELETE", "/notify/{}", target)


class UserAccount(Account):
    """The settings of the signed-in user. Only for user accounts."""

    async def get(self):
        return await self._request("GET", "/account")

    async def delete(self, body=None, **fields):
        return await self._request("DELETE", "/account", body=_body(body, fields))

    async def set_email(self, body=None, **fields):
        return await self._request("PUT", "/account/email", body=_body(body, fields))

    async def set_password(self, body=None, **fields):
        return await self._request("PUT", "/account/password", body=_body(body, fields))

    async def set_username(self, body=None, **fields):
        return await self._request("PUT", "/account/username", body=_body(body, fields))

    async def set_receipts(self, body=None, **fields):
        return await self._request("PUT", "/account/receipts", body=_body(body, fields))

    async def set_social(self, body=None, **fields):
        return await self._request("PUT", "/account/social", body=_body(body, fields))

    async def send_verification(self):
        return await self._request("POST", "/account/verify")

    async def new_recovery_codes(self, body=None, **fields):
        return await self._request("POST", "/account/spare", body=_body(body, fields))

    async def start_passkey(self, body=None, **fields):
        return await self._request("POST", "/account/passkeys/start", body=_body(body, fields))

    async def add_passkey(self, body=None, **fields):
        return await self._request("POST", "/account/passkeys", body=_body(body, fields))

    async def delete_passkey(self, passkey):
        return await self._request("DELETE", "/account/passkeys/{}", passkey)

    async def start_two_factor(self, body=None, **fields):
        return await self._request("POST", "/account/codes", body=_body(body, fields))

    async def confirm_two_factor(self, body=None, **fields):
        return await self._request("PUT", "/account/codes", body=_body(body, fields))

    async def disable_two_factor(self, body=None, **fields):
        return await self._request("DELETE", "/account/codes", body=_body(body, fields))

    async def push_settings(self):
        return await self._request("GET", "/account/push")

    async def enable_push(self, body=None, **fields):
        return await self._request("PUT", "/account/push", body=_body(body, fields))

    async def disable_push(self, body=None, **fields):
        return await self._request("DELETE", "/account/push", body=_body(body, fields))

    async def device_link(self, code):
        return await self._request("GET", "/account/link/{}", code)

    async def approve_device_link(self, code, body=None, **fields):
        return await self._request("POST", "/account/link/{}", code, body=_body(body, fields))

    async def export(self):
        return await self._request("GET", "/account/export")

    async def wear(self):
        """Get the profile decorations."""
        return await self._request("GET", "/wear")


class People(Group):
    """Other users."""

    async def bot_card(self, bot):
        """Get the public details of a bot. `bot` is the id of its user, not of its app."""
        return await self._request("GET", "/bots/{}/card", bot)


class UserPeople(People):
    """Other users: profiles, friends and blocks. Only for user accounts."""

    async def get(self, person):
        return await self._request("GET", "/people/{}", person)

    async def follow(self, person):
        return await self._request("PUT", "/people/{}/follow", person)

    async def unfollow(self, person):
        return await self._request("DELETE", "/people/{}/follow", person)

    async def set_note(self, person, body=None, **fields):
        return await self._request("PUT", "/people/{}/note", person, body=_body(body, fields))

    async def report(self, person, body=None, **fields):
        return await self._request("POST", "/people/{}/report", person, body=_body(body, fields))

    async def add_friend(self, body=None, **fields):
        return await self._request("POST", "/friends", body=_body(body, fields))

    async def accept_friend(self, person):
        return await self._request("PUT", "/friends/{}", person)

    async def remove_friend(self, person):
        return await self._request("DELETE", "/friends/{}", person)

    async def block(self, person):
        return await self._request("PUT", "/blocks/{}", person)

    async def unblock(self, person):
        return await self._request("DELETE", "/blocks/{}", person)


class Links(Group):
    """Accounts elsewhere that are linked to the profile."""

    async def list(self):
        return await self._request("GET", "/links")

    async def start(self, link, body=None, **fields):
        return await self._request("POST", "/links/{}/start", link, body=_body(body, fields))

    async def edit(self, link, body=None, **fields):
        return await self._request("PATCH", "/links/{}", link, body=_body(body, fields))

    async def delete(self, link):
        return await self._request("DELETE", "/links/{}", link)


class Posts(Group):
    """Public posts on Home, and activity."""

    async def get(self, post):
        return await self._request("GET", "/posts/{}", post)

    async def likes(self, post):
        return await self._request("GET", "/posts/{}/likes", post)

    async def feed(self, *, view=None, after=None):
        return await self._request("GET", "/feed", query={"view": view, "after": after})

    async def starter_feed(self, *, interests=None):
        return await self._request("GET", "/feed/start", query={"interests": interests})

    async def activity(self, *, only=None):
        return await self._request("GET", "/activity", query={"only": only})

    async def unread_activity(self):
        return await self._request("GET", "/activity/unread")

    async def mark_activity_seen(self, body=None, **fields):
        return await self._request("PUT", "/activity/seen", body=_body(body, fields))


class UserPosts(Posts):
    """Public posts on Home, and activity. Only for user accounts."""

    async def create(self, body=None, **fields):
        return await self._request("POST", "/posts", body=_body(body, fields))

    async def edit(self, post, body=None, **fields):
        """Change the `content` of a post."""
        return await self._request("PATCH", "/posts/{}", post, body=_body(body, fields))

    async def delete(self, post):
        return await self._request("DELETE", "/posts/{}", post)

    async def like(self, post):
        return await self._request("PUT", "/posts/{}/like", post)

    async def unlike(self, post):
        return await self._request("DELETE", "/posts/{}/like", post)

    async def undo_repost(self, post):
        return await self._request("DELETE", "/posts/{}/repost", post)

    async def allow(self, post):
        return await self._request("PUT", "/posts/{}/allow", post)

    async def show_less(self, post):
        return await self._request("PUT", "/posts/{}/less", post)

    async def report(self, post, body=None, **fields):
        """Report a post, with a `reason`."""
        return await self._request("POST", "/posts/{}/report", post, body=_body(body, fields))


class Discover(Group):
    """Finding public servers."""

    async def search(self, *, category=None, q=None):
        return await self._request("GET", "/discover", query={"category": category, "q": q})

    async def get(self, server):
        return await self._request("GET", "/discover/{}", server)

    async def join(self, server):
        return await self._request("POST", "/discover/{}", server)


class Forms(Group):
    """Filling in forms that bots show. Bots answer these with `Interactions` instead."""

    async def submit_form(self, interaction, body=None, **fields):
        return await self._request("POST", "/interactions/{}/form", interaction, body=_body(body, fields))


class Apps(Group):
    """Managing your own apps, as in the developer portal."""

    async def list(self):
        return await self._request("GET", "/apps")

    async def create(self, body=None, **fields):
        return await self._request("POST", "/apps", body=_body(body, fields))

    async def edit(self, app, body=None, **fields):
        return await self._request("PATCH", "/apps/{}", app, body=_body(body, fields))

    async def delete(self, app):
        return await self._request("DELETE", "/apps/{}", app)

    async def commands(self, app):
        return await self._request("GET", "/apps/{}/commands", app)

    async def create_command(self, app, body=None, **fields):
        return await self._request("POST", "/apps/{}/commands", app, body=_body(body, fields))

    async def delete_command(self, app, command):
        return await self._request("DELETE", "/apps/{}/commands/{}", app, command)

    async def new_key(self, app, kind):
        """Replace a key of an app. The old one stops working."""
        return await self._request("POST", "/apps/{}/keys/{}", app, kind)

    async def ping(self, app):
        return await self._request("POST", "/apps/{}/ping", app)

    async def watch(self, app, body=None, **fields):
        return await self._request("PUT", "/apps/{}/watch", app, body=_body(body, fields))

    async def deliveries(self, app):
        return await self._request("GET", "/apps/{}/deliveries", app)

    async def resend_delivery(self, app, delivery):
        return await self._request("POST", "/apps/{}/deliveries/{}", app, delivery)

    async def directory(self, *, q=None):
        """Search the public app directory."""
        return await self._request("GET", "/directory", query={"q": q})


class OAuth(Group):
    """Apps that this account signed in to."""

    async def ask(self, **query):
        return await self._request("GET", "/oauth/ask", query=query)

    async def agree(self, body=None, **fields):
        return await self._request("POST", "/oauth/agree", body=_body(body, fields))

    async def connected(self):
        return await self._request("GET", "/oauth/connected")

    async def disconnect(self, app):
        return await self._request("DELETE", "/oauth/connected/{}", app)


class Github(Group):
    """Details of linked GitHub accounts and repositories."""

    async def get(self, first, second):
        return await self._request("GET", "/github/{}/{}", first, second)

    async def picture(self, u):
        return await self._request("GET", "/github/pic", query={"u": u})

    async def face(self, name):
        return await self._request("GET", "/github/face/{}", name)


class Admin(Group):
    """For the people who run Matador; everyone else is refused."""

    async def people(self, *, only=None, q=None):
        return await self._request("GET", "/admin/people", query={"only": only, "q": q})

    async def edit_person(self, person, body=None, **fields):
        return await self._request("PATCH", "/admin/people/{}", person, body=_body(body, fields))

    async def servers(self, *, only=None, q=None):
        return await self._request("GET", "/admin/servers", query={"only": only, "q": q})

    async def edit_server(self, server, body=None, **fields):
        return await self._request("PATCH", "/admin/servers/{}", server, body=_body(body, fields))

    async def delete_server(self, server):
        return await self._request("DELETE", "/admin/servers/{}", server)

    async def flags(self, *, done=None):
        return await self._request("GET", "/admin/flags", query={"done": done})

    async def answer_flag(self, flag, body=None, **fields):
        return await self._request("POST", "/admin/flags/{}", flag, body=_body(body, fields))

    async def log(self):
        return await self._request("GET", "/admin/log")

    async def edit_site(self, body=None, **fields):
        return await self._request("PATCH", "/admin/site", body=_body(body, fields))

    async def send_test_mail(self):
        return await self._request("POST", "/admin/mail")

    async def set_featured(self, body=None, **fields):
        return await self._request("PUT", "/admin/featured", body=_body(body, fields))

def _put(items, new, key=lambda item: item["id"]):
    # Replace the item with the same key, or add it at the end.
    for index, item in enumerate(items):
        if key(item) == key(new):
            items[index] = new
            return
    items.append(new)


def _member_id(member):
    return member["user"]["id"]


class Cache:
    """What the bot can see, kept up to date by live events. It is empty until `READY`.

    Everything is a dict as Matador sends it. Do not change them. The methods return `None` for
    anything the bot does not know.

    With `shard`, this only has the servers of this shard.

    A bot only sees other members if **Server members** is on in the developer portal.
    """

    def __init__(self):
        self.me = None
        """The user of the bot."""
        self.servers = {}
        """The servers by id, each with its `channels`, `roles`, `members`, `emoji` and `events`."""
        self.dms = {}
        """The direct messages and group chats by id."""

    def server(self, id):
        return self.servers.get(id)

    def channel(self, id):
        """Get a channel or thread of any server, or a direct message."""
        for server in self.servers.values():
            for channel in server.get("channels", ()):
                if channel["id"] == id:
                    return channel
        return self.dms.get(id)

    def role(self, server, role):
        return next((item for item in self._list(server, "roles") if item["id"] == role), None)

    def member(self, server, person):
        """Get a member, with the `user`, the ids of their `roles` and when they `joined`."""
        return next((item for item in self._list(server, "members") if _member_id(item) == person), None)

    def _list(self, server, kind):
        return self.servers.get(server, {}).get(kind, [])

    def update(self, kind, data):
        """Take in a live event. The bot does this before it calls your handlers."""
        apply = getattr(self, f"_on_{kind.lower()}", None)
        if apply:
            apply(data)

    def _on_ready(self, data):
        self.me = data.get("me")
        self.servers = {server["id"]: server for server in data.get("servers", ())}
        self.dms = {dm["id"]: dm for dm in data.get("dms", ())}

    def _on_me_update(self, data):
        self.me = data

    def _on_user_update(self, data):
        for server in self.servers:
            member = self.member(server, data["id"])
            if member:
                member["user"] = data

    def _on_server_create(self, data):
        self.servers[data["id"]] = data

    def _on_server_update(self, data):
        # Matador leaves the members empty here and sends changes to them separately.
        members = data.get("members") or self._list(data["id"], "members")
        self.servers[data["id"]] = {**data, "members": members}

    def _on_server_delete(self, data):
        self.servers.pop(data["id"], None)

    def _on_channel_create(self, data):
        server = self.servers.get(data["server_id"])
        if server:
            _put(server.setdefault("channels", []), data)

    def _on_channel_delete(self, data):
        channels = self._list(data["server_id"], "channels")
        channels[:] = [channel for channel in channels if channel["id"] != data["id"]]

    def _on_member_update(self, data):
        server = self.servers.get(data["server_id"])
        if server:
            _put(server.setdefault("members", []), data["member"], _member_id)

    _on_member_join = _on_member_update

    def _on_member_leave(self, data):
        members = self._list(data["server_id"], "members")
        members[:] = [member for member in members if _member_id(member) != data["user_id"]]

    def _on_dm_create(self, data):
        self.dms[data["id"]] = data

    def _on_dm_delete(self, data):
        self.dms.pop(data["id"], None)

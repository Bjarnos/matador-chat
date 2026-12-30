def _put(items, new, key=lambda item: item["id"]):
    # Replace the item with the same key, or add it at the end.
    for index, item in enumerate(items):
        if key(item) == key(new):
            items[index] = new
            return
    items.append(new)


def _member_id(member):
    return member["user"]["id"]


# Matador sends channel changes to everyone, with these fields empty instead of right for this account.
PERSONAL_FIELDS = ("joined", "last_read", "pings")


def _keep_personal(new, old):
    return {**new, **{field: old[field] for field in PERSONAL_FIELDS if field in old}}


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
        self.relations = {}
        """Friends and friend requests by the id of the person, each with the `user`, `tie` and `presence`."""
        self.notify = {}
        """The notification settings by the id of the server or channel, each with a `level` and `until`."""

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
        self.relations = {_member_id(relation): relation for relation in data.get("relations", ())}
        self.notify = {setting["place_id"]: setting for setting in data.get("notify", ())}

    def _on_me_update(self, data):
        self.me = data

    def _on_user_update(self, data):
        for server in self.servers:
            member = self.member(server, data["id"])
            if member:
                member["user"] = data
        if data["id"] in self.relations:
            self.relations[data["id"]]["user"] = data
        for dm in self.dms.values():
            users = dm.get("users", [])
            users[:] = [data if user["id"] == data["id"] else user for user in users]

    def _on_presence_update(self, data):
        for server in self.servers:
            member = self.member(server, data["user_id"])
            if member:
                member["presence"] = data["presence"]
        if data["user_id"] in self.relations:
            self.relations[data["user_id"]]["presence"] = data["presence"]

    def _on_relation_update(self, data):
        self.relations[_member_id(data)] = data

    def _on_relation_remove(self, data):
        self.relations.pop(data["user_id"], None)

    def _on_notify_update(self, data):
        if data["level"] is None:
            self.notify.pop(data["place_id"], None)
        else:
            self.notify[data["place_id"]] = data

    def _on_thread_join(self, data):
        thread = self.channel(data["id"])
        if thread:
            thread["joined"] = data["joined"]

    def _on_read(self, data):
        channel = self.channel(data["channel_id"])
        if channel:
            channel["last_read"] = data["message_id"]

    def _on_receipt(self, data):
        dm = self.dms.get(data["channel_id"])
        if dm:
            receipt = {"user_id": data["user_id"], "message_id": data["message_id"]}
            _put(dm.setdefault("seen", []), receipt, lambda item: item["user_id"])

    def _on_server_create(self, data):
        self.servers[data["id"]] = data

    def _on_server_update(self, data):
        # Matador leaves the members empty here and sends changes to them separately.
        members = data.get("members") or self._list(data["id"], "members")
        old = {channel["id"]: channel for channel in self._list(data["id"], "channels")}
        channels = [_keep_personal(channel, old.get(channel["id"], {})) for channel in data.get("channels", ())]
        self.servers[data["id"]] = {**data, "members": members, "channels": channels}

    def _on_server_delete(self, data):
        self.servers.pop(data["id"], None)

    def _on_channel_create(self, data):
        server = self.servers.get(data["server_id"])
        if server:
            old = self.channel(data["id"])
            _put(server.setdefault("channels", []), _keep_personal(data, old) if old else data)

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

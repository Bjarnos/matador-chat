from .permissions import Permissions

ALL = Permissions(sum(Permissions))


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
        self.voice = {}
        """Who is in a call, by the id of the person, each with the `channel_id` and whether they are on `mute`."""
        self._channels, self._homes, self._members, self._roles = {}, {}, {}, {}

    def server(self, id):
        return self.servers.get(id)

    def channel(self, id):
        """Get a channel or thread of any server, or a direct message."""
        return self._channels.get(id) or self.dms.get(id)

    def role(self, server, role):
        return self._roles.get(server, {}).get(role)

    def member(self, server, person):
        """Get a member, with the `user`, the ids of their `roles` and when they `joined`."""
        return self._members.get(server, {}).get(person)

    def server_of(self, channel):
        """Get the id of the server that a channel or thread is in, or `None` for a direct message."""
        return self._homes.get(channel)

    def family(self, channel):
        """List the ids of a channel of a server and everything it is in, such as a thread, its channel and its category."""
        found = []
        while channel in self._channels and channel not in found:
            found.append(channel)
            channel = self._channels[channel].get("parent_id")
        return found

    def is_owner(self, server, person):
        return person is not None and self.servers.get(server, {}).get("owner_id") == person

    def permissions(self, server, person):
        """Get the `matador.Permissions` that someone's roles give them in a server.

        The owner and administrators have all of them, and people the bot does not know have none.
        This does not look at the overwrites of channels.
        """
        if self.is_owner(server, person):
            return ALL
        member = self.member(server, person)
        held = Permissions(0)
        if member:
            # The role that everyone has shares its id with the server.
            for id in (server, *(member.get("roles") or ())):
                held |= int((self.role(server, id) or {}).get("permissions") or 0)
        return held | ALL if Permissions.ADMINISTRATOR in held else held

    def missing(self, server, person, needed):
        """Get the part of the `needed` permissions that someone does not have."""
        held = self.permissions(server, person)
        return Permissions(0 if Permissions.ADMINISTRATOR in held else int(needed) & ~int(held))

    def allowed(self, server, person, needed):
        """Whether someone has all the `needed` permissions."""
        return not self.missing(server, person, needed)

    def rank(self, server, person):
        """Get the position of someone's highest role, to compare with others. The owner is above everyone."""
        if self.is_owner(server, person):
            return float("inf")
        roles = (self.role(server, id) for id in (self.member(server, person) or {}).get("roles") or ())
        return max((role["position"] for role in roles if role), default=0)

    def _list(self, server, kind):
        return self.servers.get(server, {}).get(kind, [])

    def _forget(self, server):
        for channel in self._list(server, "channels"):
            self._channels.pop(channel["id"], None)
            self._homes.pop(channel["id"], None)
        self._members.pop(server, None)
        self._roles.pop(server, None)

    def _set_server(self, server):
        id = server["id"]
        self._forget(id)
        self.servers[id] = server
        for kind in ("channels", "roles", "members"):
            server.setdefault(kind, [])
        for channel in server["channels"]:
            self._channels[channel["id"]] = channel
            self._homes[channel["id"]] = id
        self._roles[id] = {role["id"]: role for role in server["roles"]}
        self._members[id] = {_member_id(member): member for member in server["members"]}

    def _end_calls(self, is_over):
        self.voice = {person: state for person, state in self.voice.items() if not is_over(state)}

    def update(self, kind, data):
        """Take in a live event. The bot does this before it calls your handlers.

        This returns what the event replaced or removed, which handlers get as `before`.
        """
        apply = getattr(self, f"_on_{kind.lower()}", None)
        return apply(data) if apply else None

    def _on_ready(self, data):
        self.me = data.get("me")
        for index in (self._channels, self._homes, self._members, self._roles):
            index.clear()
        self.servers = {}
        for server in data.get("servers", ()):
            self._set_server(server)
        self.dms = {dm["id"]: dm for dm in data.get("dms", ())}
        self.relations = {_member_id(relation): relation for relation in data.get("relations", ())}
        self.notify = {setting["place_id"]: setting for setting in data.get("notify", ())}
        self.voice = {state["user_id"]: state for state in data.get("voice") or ()}

    def _on_me_update(self, data):
        old, self.me = self.me, data
        return old

    def _on_user_update(self, data):
        old = None
        for members in self._members.values():
            member = members.get(data["id"])
            if member:
                old, member["user"] = member["user"], data
        if data["id"] in self.relations:
            relation = self.relations[data["id"]]
            old, relation["user"] = relation["user"], data
        for dm in self.dms.values():
            users = dm.get("users", [])
            for index, user in enumerate(users):
                if user["id"] == data["id"]:
                    old, users[index] = user, data
        return old

    def _on_presence_update(self, data):
        for members in self._members.values():
            member = members.get(data["user_id"])
            if member:
                member["presence"] = data["presence"]
        if data["user_id"] in self.relations:
            self.relations[data["user_id"]]["presence"] = data["presence"]

    def _on_voice(self, data):
        old = self.voice.get(data["user_id"])
        self.voice[data["user_id"]] = data
        return old

    def _on_voice_end(self, data):
        # When someone moves, the end of the old call can come after the start of the new one.
        if self.voice.get(data["user_id"], {}).get("channel_id") == data["channel_id"]:
            return self.voice.pop(data["user_id"])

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
        self._set_server(data)

    def _on_server_update(self, data):
        old = self.servers.get(data["id"])
        new = {**(old or {}), **data}
        # Matador leaves the members empty here and sends changes to them separately.
        new["members"] = data.get("members") or self._list(data["id"], "members")
        new["channels"] = [_keep_personal(channel, self._channels.get(channel["id"], {}))
                           for channel in new.get("channels", ())]
        self._set_server(new)
        return old

    def _on_server_delete(self, data):
        self._end_calls(lambda state: self.server_of(state["channel_id"]) == data["id"])
        self._forget(data["id"])
        return self.servers.pop(data["id"], None)

    def _on_channel_create(self, data):
        server = self.servers.get(data["server_id"])
        if server:
            old = self._channels.get(data["id"])
            new = _keep_personal(data, old) if old else data
            _put(server["channels"], new)
            self._channels[data["id"]], self._homes[data["id"]] = new, server["id"]
            return old

    def _on_channel_delete(self, data):
        channels = self._list(data["server_id"], "channels")
        channels[:] = [channel for channel in channels if channel["id"] != data["id"]]
        self._end_calls(lambda state: state["channel_id"] == data["id"])
        self._homes.pop(data["id"], None)
        return self._channels.pop(data["id"], None)

    def _on_member_update(self, data):
        server = self.servers.get(data["server_id"])
        if server:
            new = data["member"]
            old = self.member(server["id"], _member_id(new))
            _put(server["members"], new, _member_id)
            self._members[server["id"]][_member_id(new)] = new
            return old

    _on_member_join = _on_member_update

    def _on_member_leave(self, data):
        server, person = data["server_id"], data["user_id"]
        members = self._list(server, "members")
        members[:] = [member for member in members if _member_id(member) != person]
        self._end_calls(lambda state: state["user_id"] == person and self.server_of(state["channel_id"]) == server)
        return self._members.get(server, {}).pop(person, None)

    def _on_dm_create(self, data):
        self.dms[data["id"]] = data

    def _on_dm_delete(self, data):
        self.dms.pop(data["id"], None)

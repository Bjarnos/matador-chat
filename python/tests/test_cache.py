import unittest

from matador import Cache, Permissions


def user(id, name="x"):
    return {"id": id, "name": name}


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.cache = Cache()
        self.cache.update("READY", {
            "me": user("1"),
            "servers": [{
                "id": "5",
                "channels": [{"id": "6", "name": "a"}],
                "roles": [{"id": "7"}],
                "members": [{"user": user("1"), "roles": []}],
            }],
            "dms": [{"id": "8"}],
            "relations": [{"user": user("3"), "tie": "friend", "presence": "offline"}],
            "notify": [{"place_id": "5", "level": "mentions", "until": None}],
        })

    def test_lookups(self):
        self.assertEqual(self.cache.me["id"], "1")
        self.assertEqual(self.cache.channel("6")["name"], "a")
        self.assertEqual(self.cache.channel("8"), {"id": "8"})
        self.assertEqual(self.cache.role("5", "7"), {"id": "7"})
        self.assertEqual(self.cache.member("5", "1")["roles"], [])
        for missing in (self.cache.server("0"), self.cache.channel("0"), self.cache.role("0", "7"),
                        self.cache.member("5", "0")):
            self.assertIsNone(missing)

    def test_channels(self):
        self.cache.update("CHANNEL_CREATE", {"server_id": "5", "id": "9", "name": "b"})
        self.assertEqual(self.cache.channel("9")["name"], "b")
        self.cache.update("CHANNEL_CREATE", {"server_id": "5", "id": "9", "name": "c"})
        self.assertEqual([channel["name"] for channel in self.cache.server("5")["channels"]], ["a", "c"])
        self.cache.update("CHANNEL_DELETE", {"server_id": "5", "id": "9"})
        self.assertIsNone(self.cache.channel("9"))

    def test_members(self):
        self.cache.update("MEMBER_JOIN", {"server_id": "5", "member": {"user": user("2"), "roles": []}})
        self.cache.update("MEMBER_UPDATE", {"server_id": "5", "member": {"user": user("2"), "roles": ["7"]}})
        self.assertEqual(self.cache.member("5", "2")["roles"], ["7"])
        self.cache.update("USER_UPDATE", user("2", "new"))
        self.assertEqual(self.cache.member("5", "2")["user"]["name"], "new")
        self.cache.update("MEMBER_LEAVE", {"server_id": "5", "user_id": "2"})
        self.assertIsNone(self.cache.member("5", "2"))

    def test_servers_and_dms(self):
        self.cache.update("SERVER_UPDATE", {"id": "5", "name": "new", "members": []})
        self.assertEqual(self.cache.server("5")["name"], "new")
        self.assertEqual(self.cache.member("5", "1")["user"], user("1"))
        self.cache.update("SERVER_DELETE", {"id": "5"})
        self.cache.update("DM_DELETE", {"id": "8"})
        self.assertEqual((self.cache.servers, self.cache.dms), ({}, {}))

    def test_threads_keep_what_is_personal(self):
        thread = {"server_id": "5", "id": "9", "kind": "thread", "name": "a", "joined": False, "last_read": None}
        self.cache.update("CHANNEL_CREATE", dict(thread))
        self.cache.update("THREAD_JOIN", {"id": "9", "joined": True})
        self.cache.update("READ", {"channel_id": "9", "message_id": "20"})
        self.cache.update("CHANNEL_CREATE", {**thread, "name": "b"})
        self.assertEqual(self.cache.channel("9"), {**thread, "name": "b", "joined": True, "last_read": "20"})
        self.cache.update("SERVER_UPDATE", {"id": "5", "channels": [dict(thread)]})
        self.assertEqual(self.cache.channel("9"), {**thread, "joined": True, "last_read": "20"})
        self.cache.update("THREAD_JOIN", {"id": "9", "joined": False})
        self.assertFalse(self.cache.channel("9")["joined"])

    def test_relations_and_presence(self):
        self.cache.update("PRESENCE_UPDATE", {"user_id": "1", "presence": "idle"})
        self.cache.update("PRESENCE_UPDATE", {"user_id": "3", "presence": "online"})
        self.cache.update("USER_UPDATE", user("3", "new"))
        self.assertEqual(self.cache.member("5", "1")["presence"], "idle")
        self.assertEqual(self.cache.relations["3"], {"user": user("3", "new"), "tie": "friend", "presence": "online"})
        self.cache.update("RELATION_UPDATE", {"user": user("4"), "tie": "outgoing", "presence": "offline"})
        self.cache.update("RELATION_REMOVE", {"user_id": "3"})
        self.assertEqual(list(self.cache.relations), ["4"])

    def test_notify(self):
        self.cache.update("NOTIFY_UPDATE", {"place_id": "6", "level": "none", "until": None})
        self.cache.update("NOTIFY_UPDATE", {"place_id": "5", "level": None, "until": None})
        self.assertEqual(self.cache.notify, {"6": {"place_id": "6", "level": "none", "until": None}})

    def test_dm_people_and_receipts(self):
        self.cache.update("DM_CREATE", {"id": "8", "users": [user("2"), user("3")]})
        self.cache.update("USER_UPDATE", user("2", "new"))
        for message in ("20", "21"):
            self.cache.update("RECEIPT", {"channel_id": "8", "user_id": "2", "message_id": message})
        self.assertEqual(self.cache.channel("8"), {
            "id": "8", "users": [user("2", "new"), user("3")], "seen": [{"user_id": "2", "message_id": "21"}],
        })

    def test_lookups_follow_changes(self):
        self.cache.update("CHANNEL_CREATE", {"server_id": "5", "id": "9", "parent_id": "6"})
        self.assertEqual((self.cache.server_of("9"), self.cache.server_of("8")), ("5", None))
        self.assertEqual((self.cache.family("9"), self.cache.family("8")), (["9", "6"], []))
        self.cache.update("SERVER_UPDATE", {"id": "5", "roles": [{"id": "70"}], "channels": [{"id": "9"}], "members": []})
        self.assertEqual((self.cache.role("5", "7"), self.cache.role("5", "70")), (None, {"id": "70"}))
        self.assertEqual((self.cache.channel("6"), self.cache.channel("9")), (None, {"id": "9"}))
        self.cache.update("SERVER_UPDATE", {"id": "5", "name": "new"})
        self.assertEqual((self.cache.role("5", "70"), self.cache.server_of("9")), ({"id": "70"}, "5"))
        self.cache.update("SERVER_DELETE", {"id": "5"})
        self.assertEqual((self.cache.channel("9"), self.cache.server_of("9"), self.cache.member("5", "1")), (None,) * 3)
        self.cache.update("SERVER_CREATE", {"id": "5"})
        self.cache.update("CHANNEL_CREATE", {"server_id": "5", "id": "9"})
        self.assertEqual(self.cache.server("5")["channels"], [{"server_id": "5", "id": "9"}])
        self.cache.update("READY", {"me": user("1")})
        self.assertEqual((self.cache.channel("9"), self.cache.role("5", "70")), (None, None))

    def test_voice(self):
        def state(person, channel):
            return {"user_id": person, "channel_id": channel}

        self.cache.update("CHANNEL_CREATE", {"server_id": "5", "id": "9"})
        self.assertIsNone(self.cache.update("VOICE", state("1", "6")))
        self.assertEqual(self.cache.update("VOICE", state("1", "9")), state("1", "6"))
        self.assertIsNone(self.cache.update("VOICE_END", state("1", "6")))
        self.assertEqual(self.cache.voice, {"1": state("1", "9")})
        self.assertEqual(self.cache.update("VOICE_END", state("1", "9")), state("1", "9"))
        for kind, data in (("MEMBER_LEAVE", {"server_id": "5", "user_id": "1"}),
                           ("CHANNEL_DELETE", {"server_id": "5", "id": "6"}), ("SERVER_DELETE", {"id": "5"})):
            self.setUp()
            self.cache.update("VOICE", state("1", "6"))
            self.cache.update("VOICE", state("2", "8"))
            self.cache.update(kind, data)
            self.assertEqual(self.cache.voice, {"2": state("2", "8")}, kind)
        self.cache.update("READY", {"voice": [state("3", "8")]})
        self.assertEqual(self.cache.voice, {"3": state("3", "8")})

    def test_updates_return_what_was_there(self):
        old = self.cache.member("5", "1")
        new = {"user": user("1"), "roles": ["7"]}
        self.assertIs(self.cache.update("MEMBER_UPDATE", {"server_id": "5", "member": new}), old)
        self.assertEqual(old["roles"], [])
        self.assertIsNone(self.cache.update("MEMBER_JOIN", {"server_id": "5", "member": {"user": user("2"), "roles": []}}))
        self.assertEqual(self.cache.update("USER_UPDATE", user("1", "new")), user("1"))
        self.assertEqual(self.cache.update("MEMBER_LEAVE", {"server_id": "5", "user_id": "1"})["roles"], ["7"])
        self.assertIsNone(self.cache.update("MEMBER_LEAVE", {"server_id": "5", "user_id": "1"}))
        self.assertEqual(self.cache.update("CHANNEL_CREATE", {"server_id": "5", "id": "6", "name": "b"})["name"], "a")
        self.assertEqual(self.cache.update("CHANNEL_DELETE", {"server_id": "5", "id": "6"})["name"], "b")
        self.assertEqual(self.cache.update("SERVER_DELETE", {"id": "5"})["id"], "5")

    def test_permissions(self):
        def role(id, position, permissions):
            return {"id": id, "position": position, "permissions": str(int(permissions))}

        self.cache.update("SERVER_UPDATE", {"id": "5", "owner_id": "1", "roles": [
            role("5", 0, Permissions.VIEW_CHANNELS), role("7", 2, Permissions.KICK_MEMBERS),
            role("70", 3, Permissions.ADMINISTRATOR),
        ]})
        for person, roles in (("2", []), ("3", ["7", "gone"]), ("4", ["7", "70"])):
            self.cache.update("MEMBER_JOIN", {"server_id": "5", "member": {"user": user(person), "roles": roles}})
        view, kick, ban = Permissions.VIEW_CHANNELS, Permissions.KICK_MEMBERS, Permissions.BAN_MEMBERS
        self.assertEqual([self.cache.permissions("5", person) for person in ("2", "3", "9")], [view, view | kick, 0])
        for person in ("1", "4"):
            self.assertIn(ban, self.cache.permissions("5", person))
            self.assertEqual(self.cache.missing("5", person, ban | 1 << 12), 0)
        self.assertEqual(self.cache.missing("5", "3", kick | ban), ban)
        self.assertEqual([self.cache.allowed("5", person, kick) for person in "1239"], [True, False, True, False])
        self.assertEqual([self.cache.rank("5", person) for person in "12349"], [float("inf"), 0, 2, 3, 0])
        self.assertEqual([self.cache.is_owner("5", "1"), self.cache.is_owner("0", None)], [True, False])

    def test_unknown_events_and_servers_are_ignored(self):
        self.cache.update("SOMETHING_NEW", None)
        self.cache.update("CHANNEL_CREATE", {"server_id": "0", "id": "9"})
        self.cache.update("CHANNEL_DELETE", {"server_id": "0", "id": "9"})
        self.cache.update("THREAD_JOIN", {"id": "9", "joined": True})
        self.cache.update("READ", {"channel_id": "9", "message_id": "1"})
        self.cache.update("RECEIPT", {"channel_id": "9", "user_id": "1", "message_id": "1"})
        self.cache.update("RELATION_REMOVE", {"user_id": "9"})
        self.cache.update("NOTIFY_UPDATE", {"place_id": "9", "level": None, "until": None})
        self.assertEqual(list(self.cache.servers), ["5"])


if __name__ == "__main__":
    unittest.main()

import unittest

from matador import Cache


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

    def test_unknown_events_and_servers_are_ignored(self):
        self.cache.update("SOMETHING_NEW", None)
        self.cache.update("CHANNEL_CREATE", {"server_id": "0", "id": "9"})
        self.cache.update("CHANNEL_DELETE", {"server_id": "0", "id": "9"})
        self.assertEqual(list(self.cache.servers), ["5"])


if __name__ == "__main__":
    unittest.main()

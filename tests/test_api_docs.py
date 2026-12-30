import unittest

from scripts.api_docs import BOT_ACCESS, REFERENCE, build, read_bot_access, read_endpoints, read_shape, referenced

ROUTES = REFERENCE.with_name("routes.txt")


def existing_routes():
    routes = set()
    for line in ROUTES.read_text().splitlines():
        if line and not line.startswith("#"):
            methods, path = line.split()[:2]
            routes |= {(method, path) for method in methods.split(",")}
    return routes


class ApiDocs(unittest.TestCase):
    def setUp(self):
        self.endpoints = {(method, path): facts for method, path, facts in read_endpoints(REFERENCE.read_text())}

    def test_reference_has_every_route(self):
        self.assertEqual(self.endpoints.keys(), existing_routes())

    def test_reference_agrees_with_the_bot_test(self):
        refused = {route for route, (verdict, _) in read_bot_access(BOT_ACCESS.read_text()).items() if verdict == "no"}
        for_users = {route for route, facts in self.endpoints.items() if facts["For"][0].startswith("users")}
        self.assertEqual(refused - for_users, set())
        documented = {route for route, facts in self.endpoints.items() if "Does" in facts}
        self.assertEqual(documented, self.endpoints.keys() - for_users)

    def test_every_type_exists(self):
        spec = build()
        known = spec["components"]["schemas"].keys() | {"Error"}
        self.assertEqual(set(referenced(spec)) - known, set())

    def test_notation(self):
        self.assertEqual(read_shape("id, kind? (a | b), files: [File], on: flag (a note), ... (more)", required=True), {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "kind": {"type": "string", "enum": ["a", "b"]},
                "files": {"type": "array", "items": {"$ref": "#/components/schemas/File"}},
                "on": {"type": "boolean", "description": "A note."},
            },
            "required": ["id", "files", "on"],
            "description": "More.",
        })
        with self.assertRaises(ValueError):
            read_shape("name: whatever")


if __name__ == "__main__":
    unittest.main()

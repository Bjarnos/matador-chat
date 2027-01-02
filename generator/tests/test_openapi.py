import json
import re
import unittest

from generator.openapi import (
    BOT_ACCESS, EVENTS, INTRODUCTION, NAMES, REFERENCE, ROOT, build, query_parameters, read_bot_access, read_endpoints,
    read_names, read_shape, referenced, request_body, security_of,
)

ROUTES = ROOT / "analysis" / "routes.txt"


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

    def test_names_are_of_documented_endpoints(self):
        documented = {route for route, facts in self.endpoints.items() if "Does" in facts}
        self.assertEqual(read_names(json.loads(NAMES.read_text())).keys() - documented, set())

    def test_introduction_agrees_about_events(self):
        rows = re.findall(r"^\| `([A-Z_]+)`( ✓)? \| (.*) \|$", INTRODUCTION.read_text(), re.MULTILINE)
        described = {
            name: "bot" if seen else "nobody" if "**Untested**" in text else "person" for name, seen, text in rows
        }
        events = json.loads(EVENTS.read_text())
        self.assertEqual(described, {name: event["seen_by"] for name, event in events.items()})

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

    def test_query(self):
        self.assertEqual(query_parameters({"Query": ["name: text (required), seat: integer (optional), q"]}), [
            {"name": "name", "in": "query", "schema": {"type": "string"}, "required": True},
            {"name": "seat", "in": "query", "schema": {"type": "integer"}},
            {"name": "q", "in": "query", "schema": {"type": "string"},
             "description": "Whether this is required is not known."},
        ])

    def test_all_required(self):
        body = request_body("target: text, allow: text (a number) (all required)", None, "")
        self.assertEqual(body["content"]["application/json"]["schema"]["required"], ["target", "allow"])

    def test_no_token(self):
        self.assertEqual(security_of("/door", "both", ["This works without a token"]), [])
        self.assertEqual(security_of("/me", "both", []), [{"botToken": []}])


if __name__ == "__main__":
    unittest.main()

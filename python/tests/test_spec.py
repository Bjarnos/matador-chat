import inspect
import json
import re
import unittest
from pathlib import Path

from matador import Bot, OAuthApp, Permissions
from matador.api import Group

SPEC = Path(__file__).parents[2] / "spec"
CALL = re.compile(r'"(GET|POST|PUT|PATCH|DELETE)", "(/[^"]*)"')


def read(name):
    return json.loads((SPEC / name).read_text())


def endpoints_of(method):
    source = inspect.getsource(method)
    calls = [f"{verb} {route}" for verb, route in CALL.findall(source)]
    calls += [f"POST {route}" for route in re.findall(r'_post\(\s*"([^"]+)"', source)]
    return calls + [f"GET {route}" for route in re.findall(r'_get\("([^"]+)"', source)]


def names_in_the_library():
    bot = Bot("token")
    groups = {name: group for name, group in vars(bot).items() if isinstance(group, Group)}
    names = {}
    for group, thing in {**groups, "bot": bot, "oauth": OAuthApp("id", "https://example.com")}.items():
        for name, method in inspect.getmembers(thing, inspect.iscoroutinefunction):
            if name.startswith("_") or name == "request":
                continue
            for endpoint in endpoints_of(method):
                names.setdefault(group, {})[name] = endpoint
    return names


class Spec(unittest.TestCase):
    def test_names(self):
        self.assertEqual(names_in_the_library(), read("names.json"))

    def test_permissions(self):
        self.assertEqual({permission.name: permission.value for permission in Permissions}, read("permissions.json"))

    def test_events(self):
        documented = set(re.findall(r"`([A-Z]+(?:_[A-Z]+)*)`", Bot.on.__doc__))
        self.assertEqual(documented, read("events.json").keys())


if __name__ == "__main__":
    unittest.main()

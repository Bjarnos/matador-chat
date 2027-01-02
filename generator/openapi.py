#!/usr/bin/env python3
"""Make the API docs: turn the files in spec and docs/api.md into an OpenAPI file and a page that shows it.

Only endpoints that have a "Does" line in the reference are included.
"""
import argparse
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).parents[1]
REFERENCE = ROOT / "spec" / "api_reference.txt"
BOT_ACCESS = ROOT / "spec" / "bot_access.txt"
NAMES = ROOT / "spec" / "names.json"
EVENTS = ROOT / "spec" / "events.json"
PERMISSIONS = ROOT / "spec" / "permissions.json"
INTRODUCTION = ROOT / "docs" / "api.md"
PAGE = ROOT / "docs" / "api.html"
PYTHON_DOCS = "https://matador.bjarnos.dev"
PYTHON_CLASSES = {"members.add": "BotMembers"}  # the others are named after their group
NO_TOKEN = "This works without a token"

ENDPOINT = re.compile(r"^(GET|POST|PUT|PATCH|DELETE) (/\S*)\n((?:  .+\n)+)", re.MULTILINE)
TYPE = re.compile(r"^(\w+)\n((?:  .+\n?)+)", re.MULTILINE)
UNKNOWN = "not known"
UNTYPED = "Type not known."
BASIC = {"text": "string", "integer": "integer", "number": "number", "flag": "boolean"}

# What the {} after a part of a path stands for, where that is not simply its id.
PARAMETERS = {
    "bans": "user_id", "bots": "bot_id", "files": "file_id", "invites": "code", "media": "name", "members": "user_id",
    "notify": "place_id", "overwrites": "target", "pins": "message_id", "reactions": "emoji", "unread": "message_id",
    "users": "user_id", "webhooks": "hook_id",
}
SPECIAL_PARAMETERS = {
    "/files/{}/{}": ["file_id", "name"],
    "/interactions/{}/{}": ["interaction_id", "token"],
    "/voice/{}": ["channel_id"],
    "/channels/{}/voice/{}": ["channel_id", "user_id"],
    "/webhooks/{}/{}": ["hook_id", "key"],
    "/webhooks/{}/{}/messages/{}": ["hook_id", "key", "message_id"],
}
TAGS = {
    "activity": "Posts and activity", "feed": "Posts and activity", "posts": "Posts and activity",
    "apps": "Apps and commands", "bot": "Apps and commands", "bots": "Apps and commands",
    "interactions": "Interactions", "gateway": "Live events", "dms": "Direct messages", "threads": "Threads",
    "files": "Files", "media": "Files", "hooks": "Webhooks", "webhooks": "Webhooks", "invites": "Invites",
    "me": "This account", "notify": "This account", "door": "This account", "oauth": "OAuth", "voice": "Calls",
    "search": "Messages", "channels": "Channels", "servers": "Servers",
}
# These win from the first part of the path.
NESTED_TAGS = {
    "bans": "Members and roles", "channels": "Channels", "commands": "Apps and commands", "emoji": "Servers", "events": "Planned events",
    "files": "Files", "hooks": "Webhooks", "invites": "Invites", "members": "Members and roles", "messages": "Messages",
    "ring": "Calls", "roles": "Members and roles", "thread": "Threads", "threads": "Threads", "voice": "Calls",
    "pins": "Messages",
}


class Shapes:
    """Reads the notation for bodies, such as `name: text, files: [File], kind (a | b)`."""

    TOKEN = re.compile(r"\s*(\.\.\.|\w+(?: or \w+)* id\b|\w+|[\[\]{},:?]|\([^)]*\))")

    def __init__(self, text):
        self.tokens, position = [], 0
        while position < len(text.rstrip()):
            match = self.TOKEN.match(text, position)
            if not match:
                raise ValueError(f"cannot read {text[position:]!r} in {text!r}")
            self.tokens.append(match[1])
            position = match.end()
        self.text = text

    def peek(self):
        return self.tokens[0] if self.tokens else ""

    def take(self, wanted=None):
        token = self.peek()
        if not token or wanted and token != wanted:
            raise ValueError(f"expected {wanted or 'more'} but found {token or 'the end'!r} in {self.text!r}")
        return self.tokens.pop(0)

    def notes(self):
        notes = []
        while self.peek().startswith("("):
            notes.append(self.take()[1:-1])
        return notes

    def read(self, required):
        # Read a whole body or type.
        first, second = (self.tokens + ["", ""])[:2]
        if first in ("[", "{") or first[:1].isupper() or first.endswith(" id") or first in BASIC and second[:1] in ("", "("):
            schema = describe(self.value(), self.notes())
        else:
            schema = self.fields(required)
        if self.tokens:
            raise ValueError(f"did not expect {self.peek()!r} in {self.text!r}")
        return schema

    def value(self):
        schema = self.plain_value()
        if self.peek() != "or":
            return schema
        self.take()
        self.take("null")
        return {"anyOf": [schema, {"type": "null"}]}

    def plain_value(self):
        token = self.take()
        if token == "[":
            items = self.value()
            self.take("]")
            return {"type": "array", "items": items}
        if token == "{":
            schema = self.fields(False)
            self.take("}")
            return schema
        if token.endswith(" id"):
            return {"type": "string", "description": f"A {token}."}
        if token in BASIC:
            return {"type": BASIC[token]}
        if token == "any":
            return {}
        if token[:1].isupper():
            return {"$ref": f"#/components/schemas/{token}"}
        raise ValueError(f"{token!r} is not a type in {self.text!r}")

    def fields(self, required):
        properties, needed, notes = {}, [], []
        while self.tokens and self.peek() != "}":
            if self.peek() == "...":
                self.take()
                notes += self.notes() or ["there are more fields"]
            else:
                name = self.take()
                optional = self.peek() == "?" and bool(self.take())
                comments = self.notes()
                values = next((comment for comment in comments if " | " in comment), None)
                if values:
                    comments.remove(values)
                    schema = {"type": "string", "enum": values.split(" | ")}
                elif self.peek() == ":":
                    self.take()
                    schema = self.value()
                    comments += self.notes()
                elif name == "id" or name.endswith("_id"):
                    schema = {"type": "string"}
                else:
                    schema = {"description": UNTYPED}
                properties[name] = describe(schema, comments)
                if not optional:
                    needed.append(name)
            if self.peek() == ",":
                self.take()
            elif self.tokens and self.peek() != "}":
                raise ValueError(f"expected a comma before {self.peek()!r} in {self.text!r}")
        schema = {"type": "object", "properties": properties}
        if required and needed:
            schema["required"] = needed
        return describe(schema, notes)


def sentence(text):
    text = text.strip()
    return text[:1].upper() + text[1:] + ("" if text.endswith((".", "!", "?")) else ".")


def describe(schema, notes):
    if not notes:
        return schema
    text = " ".join([schema.get("description", ""), *map(sentence, notes)]).strip()
    return {**schema, "description": text}


def read_shape(text, required=False):
    inferred = text.endswith("(inferred)")
    schema = Shapes(text.removesuffix("(inferred)").strip()).read(required)
    return describe(schema, ["inferred from names in the code, not confirmed"]) if inferred else schema


def read_types(text):
    types = {}
    for name, body in TYPE.findall(text):
        lines = [line.strip() for line in body.splitlines()]
        shape, notes = lines[0], []
        complete = shape.endswith("(all required)")
        shape = shape.removesuffix("(all required)").strip()
        if re.match(r"\d+ fields", shape):
            types[name] = {"type": "object", "description": sentence(shape)}
            continue
        parents, extra = [], ""
        for line in lines[1:]:
            values = re.match(r"(\w+): ([\w ]+(?: \| [\w ]+)+)$", line)
            if line.startswith("May also have: "):
                extra = line.removeprefix("May also have: ")
            elif line.startswith("Also has every field of "):
                parents.append(line.removeprefix("Also has every field of "))
            elif values:
                shape = re.sub(rf"\b{values[1]}\b(\??)", rf"{values[1]}\1 ({values[2]})", shape, count=1)
            else:
                notes.append(line)
        schema = read_shape(shape, required=complete or "?" in shape)
        if extra:
            schema["properties"] |= {
                name: describe(value, ["not always there"])
                for name, value in read_shape(re.sub(r"(?<=\w) (?=\{)", ": ", extra))["properties"].items()
            }
        if "required" not in schema and "?" not in shape:
            notes.append("which of these fields are always there is not known")
        schema = describe(schema, notes)
        if parents:
            schema = {"allOf": [{"$ref": f"#/components/schemas/{parent}"} for parent in parents] + [schema]}
        types[name] = schema
    return types


def read_endpoints(text):
    for method, path, lines in ENDPOINT.findall(text):
        facts = {}
        for line in lines.splitlines():
            name, value = line.strip().split(":", 1)
            facts.setdefault(name, []).append(value.strip())
        yield method, path, facts


def read_bot_access(text):
    access, verdict = {}, None
    for line in text.splitlines():
        if line.startswith("# "):
            verdict = line.split()[1]
        elif line:
            route, _, reason = line.partition("  # ")
            method, path = route.split()
            access[method, path] = verdict, reason
    return access


def read_names(groups):
    # Turn {"messages": {"send": "POST /channels/{}/messages"}} into the names of each endpoint.
    names = {}
    for group, methods in groups.items():
        for name, endpoint in methods.items():
            names.setdefault(tuple(endpoint.split()), []).append(f"{group}.{name}")
    return names


def python_link(name):
    group, method = name.split(".")
    if group == "bot":
        return f"[`bot.{method}`]({PYTHON_DOCS}/matador.html#Bot.{method})"
    if group == "oauth":
        return f"[`app.{method}`]({PYTHON_DOCS}/matador/oauth.html#OAuthApp.{method})"
    owner = PYTHON_CLASSES.get(name, group.capitalize())
    return f"[`bot.{name}`]({PYTHON_DOCS}/matador/api.html#{owner}.{method})"


def read_events(events):
    # An event that reached a bot had all of its fields, so those are required.
    return {
        name: {
            "schema": {} if event["content"] == UNKNOWN else read_shape(event["content"], event["seen_by"] == "bot"),
            "seen_by": event["seen_by"],
        }
        for name, event in events.items()
    }


def parameter_names(path):
    if path in SPECIAL_PARAMETERS:
        return SPECIAL_PARAMETERS[path]
    parts = path.split("/")
    return [
        PARAMETERS.get(before, f"{before.removesuffix('s')}_id")
        for before, part in zip(parts, parts[1:]) if part == "{}"
    ]


def tag_of(path):
    parts = [part for part in path.split("/") if part not in ("", "{}")]
    if parts[0] == "webhooks":
        return "Webhooks"
    return next((NESTED_TAGS[part] for part in reversed(parts[1:]) if part in NESTED_TAGS), TAGS[parts[0]])


def query_parameters(facts):
    parameters = []
    for line in facts.get("Query", []):
        for name, schema in read_shape(line)["properties"].items():
            note = schema.get("description", "")
            parameter = {"name": name, "in": "query", "schema": {"type": schema.get("type", "string")}}
            if note == "Required.":
                parameter["required"] = True
            elif note != "Optional.":
                parameter["description"] = "Whether this is required is not known."
            parameters.append(parameter)
    return parameters


def request_body(shape, examples, tested):
    if shape == "none":
        return None
    if shape == UNKNOWN:
        return {"description": "**Not known.**", "content": {"application/json": {"schema": {}}}}
    if shape.startswith("the bytes of"):
        return {"description": sentence(shape), "required": True,
                "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}
    kind = "application/json"
    if shape.startswith("form fields: "):
        kind, shape = "application/x-www-form-urlencoded", shape.removeprefix("form fields: ")
    required = shape.endswith("(all required)")
    content = {"schema": read_shape(shape.removesuffix("(all required)"), required)}
    if examples:
        content["examples"] = {"tested": {"summary": tested, "value": json.loads(examples[0])}}
    return {"content": {kind: content}}


def success(shape):
    if shape == UNKNOWN:
        return {"description": "**What it returns is not known.**"}
    if shape == "empty":
        return {"description": "It worked. No content is expected."}
    if shape.startswith("WebSocket"):
        return {"description": "The connection becomes a WebSocket."}
    if shape.startswith("the bytes of"):
        return {"description": sentence(shape),
                "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}
    note = re.search(r"\((its id is confirmed[^)]*)\)$", shape)
    schema = read_shape(shape[:note.start()] if note else shape)
    text = "It worked."
    if note:
        text += f" {sentence(note[1])}"
    return {"description": text, "content": {"application/json": {"schema": schema}}}


def security_of(path, who, notes):
    if who.startswith("anyone") or NO_TOKEN in notes:
        return []
    if who.startswith("oauth"):
        return [{"accessToken": []}] if path in ("/oauth/me", "/oauth/servers") else []
    return [{"botToken": []}]


def tested_with_bot(verdict, reason, tested):
    if tested:
        return sentence(tested)
    if verdict == "yes":
        return "Worked with a bot." + (f" It was {reason}." if reason else "")
    if verdict == "likely":
        return f"Not confirmed: bots are not refused, but the test could not complete it. Matador answered: “{reason}”"
    return "Not tested with a bot, as it does not use the bot token."


def unknown_parts(facts):
    parts = []
    for name in ("Request", "Response"):
        shape = " ".join(facts.get(name, []))
        if shape == UNKNOWN:
            parts.append(name.lower())
        elif "not known" in shape:
            parts.append(f"some {name.lower()} fields")
        elif "inferred" in shape:
            parts.append(f"{name.lower()} only inferred")
    return parts


def make_operation(method, path, facts, access, called):
    verdict, reason = access
    names = parameter_names(path)
    who = facts["For"][0]
    lines = [sentence(note) for note in facts.get("Note", [])]
    lines.append(f"**Bots:** {tested_with_bot(verdict, reason, facts.get('Tested', [''])[0])}")
    if who.startswith("bots"):
        lines.append("**Users:** this is only for bots.")
    if called:
        lines.append(f"**Python:** {', '.join(map(python_link, called))}")
    if unknown_parts(facts):
        lines.append(f"**Not known:** {', '.join(unknown_parts(facts))}")
    statuses = ["101"] if path == "/gateway" else facts.get("Status", ["2XX"])[0].split("/")
    operation = {
        "tags": [tag_of(path)],
        "summary": facts["Does"][0],
        "description": "\n\n".join(lines),
        "operationId": re.sub(r"\W+", "_", f"{method.lower()}{path.format(*names)}").strip("_"),
        "security": security_of(path, who, facts.get("Note", [])),
        "parameters": [
            {"name": name, "in": "path", "required": True, "schema": {"type": "string"}} for name in names
        ] + query_parameters(facts),
        "responses": {
            **{status: success(facts["Response"][0]) for status in statuses},
            "default": {"$ref": "#/components/responses/Error"},
        },
    }
    worked = facts["Tested"][0].startswith("worked") if "Tested" in facts else verdict == "yes"
    tested = "Accepted in a test" if worked else "Read by the server, but the test was not completed"
    body = request_body(facts.get("Request", ["none"])[0], facts.get("Example"), tested)
    if body:
        operation["requestBody"] = body
    if called:
        operation["x-names"] = called
    return operation


def referenced(value):
    if isinstance(value, dict):
        if "$ref" in value:
            yield value["$ref"].rpartition("/")[2]
        value = value.values()
    if isinstance(value, (list, type({}.values()))):
        for item in value:
            yield from referenced(item)


def used_types(paths, introduction, types):
    # The introduction names the types of live events.
    todo = {name for name in referenced(paths) if name in types}
    todo |= {name for name in re.findall(r"`(\w+)`", introduction) if name in types}
    used = set()
    while todo:
        name = todo.pop()
        used.add(name)
        todo |= set(referenced(types[name])) - used
    return {name: types[name] for name in sorted(used)}


def permission_table(permissions):
    rows = [f"| `{name}` | {value} |" for name, value in permissions.items()]
    return "\n".join(["| Permission | Value |", "|---|---|", *rows])


def split_introduction(text, tags):
    # A chapter with the name of a tag goes above the endpoints of that tag.
    start, *chapters = re.split(r"^# (.+)\n", text, flags=re.MULTILINE)
    about = {}
    for title, chapter in zip(chapters[::2], chapters[1::2]):
        if title in tags:
            about[title] = chapter.strip()
        else:
            start += f"# {title}\n{chapter}"
    return start.strip(), about


def included(reference):
    return [endpoint for endpoint in read_endpoints(reference) if "Does" in endpoint[2]]


def build():
    reference = REFERENCE.read_text()
    endpoints, types = reference.split("\nTypes\n")
    access, names = read_bot_access(BOT_ACCESS.read_text()), read_names(json.loads(NAMES.read_text()))
    events, permissions = read_events(json.loads(EVENTS.read_text())), json.loads(PERMISSIONS.read_text())
    introduction = INTRODUCTION.read_text().replace("<!-- permissions -->", permission_table(permissions))
    paths = {}
    for method, path, facts in included(endpoints):
        operation = make_operation(method, path, facts, access[method, path], names.get((method, path)))
        address = path.format(*(f"{{{name}}}" for name in parameter_names(path)))
        paths.setdefault(address, {})[method.lower()] = operation
    tags = sorted({operation["tags"][0] for methods in paths.values() for operation in methods.values()})
    start, about = split_introduction(introduction, tags)
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Matador API (unofficial)",
            "version": re.search(r"^Last checked: (\S+)$", reference, re.MULTILINE)[1],
            "description": start,
        },
        "servers": [{"url": "https://matador.chat/api/v1"}],
        "tags": [{"name": tag, "description": about.get(tag, "")} for tag in tags],
        "paths": paths,
        "components": {
            "securitySchemes": {
                "botToken": {
                    "type": "apiKey", "in": "header", "name": "Authorization",
                    "description": "`Bot <token>`, with the token from **Bot** in the developer portal.",
                },
                "accessToken": {
                    "type": "http", "scheme": "bearer", "description": "The `access_token` from `POST /oauth/token`.",
                },
            },
            "responses": {
                "Error": {
                    "description": "Matador refused the request. Which statuses each endpoint uses is not known. "
                                   "Some errors with the status 400 or 415 are plain text.",
                    "content": {"application/json": {"schema": {
                        "type": "object",
                        "properties": {
                            "code": {"type": "string", "description": "A short name for programs, such as `forbidden`."},
                            "message": {"type": "string", "description": "The explanation for people."},
                        },
                    }}},
                },
            },
            "schemas": used_types([paths, events], introduction, read_types(types)),
        },
        "x-events": events,
        "x-permissions": permissions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "site" / "api")
    parser.add_argument("--unknown", action="store_true", help="only list what is not known about each endpoint")
    args = parser.parse_args()
    if args.unknown:
        for method, path, facts in included(REFERENCE.read_text()):
            if unknown_parts(facts):
                print(f"{method:<7} {path:<44} {', '.join(unknown_parts(facts))}")
        return
    spec = build()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "openapi.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n")
    shutil.copy(PAGE, args.output / "index.html")
    print(f"{sum(map(len, spec['paths'].values()))} endpoints written to {args.output}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Write the generated part of the TypeScript library: the types, API calls, events and permissions.

Run it from the main folder with `python -m generator.typescript` after a change in spec.
"""
import json
import re

from generator.openapi import ROOT, build

OUTPUT = ROOT / "typescript" / "src" / "generated"
HEADER = "// Made by generator/typescript.py. Do not change this file by hand.\n"
BY_HAND = {"bot", "oauth"}  # these groups need more than one request for each method
BASIC = {"string": "string", "integer": "number", "number": "number", "boolean": "boolean"}
BYTES = "Uint8Array"


def camel(name):
    return re.sub(r"_(\w)", lambda match: match[1].upper(), name)


def pascal(name):
    return camel(f"_{name}")


def indent(text):
    return re.sub(r"^(?=.)", "  ", text, flags=re.MULTILINE)


def comment(text):
    return f"/** {' '.join(text.split()).replace('*/', '* /')} */\n" if text else ""


def write_type(schema, sending=False):
    if "$ref" in schema:
        return schema["$ref"].rpartition("/")[2]
    if "anyOf" in schema:
        return " | ".join(write_type(option, sending) for option in schema["anyOf"])
    if "allOf" in schema:
        return " & ".join(write_type(part, sending) for part in schema["allOf"])
    if "enum" in schema:
        return " | ".join(json.dumps(value) for value in schema["enum"])
    kind = schema.get("type")
    if kind == "null":
        return "null"
    if kind == "array":
        item = write_type(schema["items"], sending)
        return f"({item})[]" if re.search(r" [|&] ", re.sub(r"\{.*\}", "", item, flags=re.DOTALL)) else f"{item}[]"
    if kind == "object":
        return write_fields(schema, sending)
    if kind == "string" and sending and "a number" in schema.get("description", "").lower():
        return "string | bigint"
    return BASIC.get(kind, "unknown")


def write_fields(schema, sending):
    if not schema.get("properties"):
        return "Record<string, unknown>"
    required = schema.get("required", ())
    fields = "".join(
        f"{comment(field.get('description'))}{name}{'' if name in required else '?'}: {write_type(field, sending)};\n"
        for name, field in schema["properties"].items()
    )
    return f"{{\n{indent(fields)}}}"


def types_file(spec):
    types = [
        f"{comment(schema.get('description'))}export type {name} = {write_type(schema)};\n"
        for name, schema in spec["components"]["schemas"].items()
    ]
    return "\n".join([HEADER, *types])


def events_file(spec):
    seen = {"person": "A bot did not get this in a test.", "nobody": "This was never seen in a test."}
    fields = "".join(
        f"{comment(seen.get(event['seen_by']))}{name}: {write_type(event['schema'])};\n"
        for name, event in spec["x-events"].items()
    )
    return with_imports(f"export interface EventContents {{\n{indent(fields)}}}\n", spec)


def permissions_file(spec):
    fields = "".join(f"  {name}: {value}n,\n" for name, value in spec["x-permissions"].items())
    return f"{HEADER}\nexport const Permissions = {{\n{fields}}} as const;\n"


def with_imports(text, spec, *others):
    code = re.sub(r"/\*\*.*?\*/", "", text)
    used = [name for name in spec["components"]["schemas"] if re.search(rf"(?<![\w.\"]){name}(?![\w\"?:(])", code)]
    return "\n".join([HEADER, *others, f"import type {{ {', '.join(used)} }} from \"./types.ts\";\n", text])


def response_type(responses):
    response = next(answer for status, answer in responses.items() if status != "default")
    if "content" in response:
        (kind, content), = response["content"].items()
        return BYTES if kind == "application/octet-stream" else write_type(content["schema"])
    return "unknown" if "not known" in response["description"] else "void"


def write_method(group, name, method, path, operation):
    places = [parameter for parameter in operation["parameters"] if parameter["in"] == "path"]
    queries = [parameter for parameter in operation["parameters"] if parameter["in"] == "query"]
    arguments = [f"{camel(place['name'])}: string" for place in places]
    options, extra = [], ""
    if "requestBody" in operation:
        (kind, content), = operation["requestBody"]["content"].items()
        if kind == "application/octet-stream":
            arguments.append(f"data: {BYTES}")
            options.append("raw: data")
        else:
            body = f"{pascal(group)}{pascal(name)}Body"
            schema = content["schema"]
            empty = schema.get("type") == "object" and not schema["properties"]
            extra += f"export type {body} = {write_type(schema, sending=True)};\n\n"
            arguments.append(f"body{'?' if empty else ''}: {body}")
            options.append("body")
    if queries:
        query = f"{pascal(group)}{pascal(name)}Query"
        fields = {"properties": {parameter["name"]: parameter["schema"] for parameter in queries},
                  "required": [parameter["name"] for parameter in queries if parameter.get("required")]}
        extra += f"export type {query} = {write_fields(fields, sending=True)};\n\n"
        arguments.append(f"query{'' if fields['required'] else '?'}: {query}")
        options.append("query")
    route = re.sub(r"\{\w+\}", "{}", path)
    call = [json.dumps(method.upper()), json.dumps(route), f"[{', '.join(camel(place['name']) for place in places)}]"]
    if options:
        call.append(f"{{ {', '.join(options)} }}")
    code = (f"{comment(operation['summary'])}{camel(name)}({', '.join(arguments)}): "
            f"Promise<{response_type(operation['responses'])}> {{\n  return this.http.request({', '.join(call)});\n}}\n")
    return extra, code


def api_file(spec):
    groups = {}
    for path, methods in spec["paths"].items():
        for method, operation in methods.items():
            for full_name in operation.get("x-names", ()):
                group, name = full_name.split(".")
                if group not in BY_HAND:
                    groups.setdefault(group, {})[name] = write_method(group, name, method, path, operation)
    parts = []
    for group, methods in sorted(groups.items()):
        bodies, code = zip(*(methods[name] for name in sorted(methods)))
        parts.append(f"{''.join(bodies)}export class {pascal(group)} extends Group {{\n{indent(chr(10).join(code))}}}\n")
    fields = "".join(f"  readonly {group}: {pascal(group)};\n" for group in sorted(groups))
    made = "".join(f"    this.{group} = new {pascal(group)}(http);\n" for group in sorted(groups))
    parts.append(f"export class Api {{\n  readonly http: Http;\n{fields}\n"
                 f"  constructor(http: Http) {{\n    this.http = http;\n{made}  }}\n}}\n")
    base = ("class Group {\n  protected readonly http: Http;\n\n"
            "  constructor(http: Http) {\n    this.http = http;\n  }\n}\n")
    return with_imports("\n".join([base, *parts]), spec, 'import type { Http } from "../http.ts";')


def files():
    spec = build()
    return {
        "types.ts": types_file(spec), "events.ts": events_file(spec),
        "permissions.ts": permissions_file(spec), "api.ts": api_file(spec),
    }


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, text in files().items():
        (OUTPUT / name).write_text(text)
        print(f"{name}: {text.count(chr(10))} lines")


if __name__ == "__main__":
    main()

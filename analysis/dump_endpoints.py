#!/usr/bin/env python3
import argparse
import re
import struct
import sys
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent

METHODS = {1: "GET", 2: "POST", 3: "PUT", 4: "DELETE", 5: "HEAD", 8: "PATCH"}
# Rust pads the Method enum by repeating its tag byte, which makes stores of it recognisable.
SPLATS = {k * m: v for k, v in METHODS.items() for m in (0x01010101, 0x0101010101010101)}
PATH = re.compile(r"/[a-z][A-Za-z0-9/_.\-]*(\?[a-z&=_]*)?")
PAGES = "login|register|authorize|rustc?|library|art|wear/|badge|download|developers|build\\.txt|emoji\\.txt"
NOT_API = re.compile(rf"/[imps]/|/({PAGES})\b|.*\.(rs|webp|svg|txt|json)$")

SECTION_NAMES, SECTION_IMPORTS, SECTION_CODE, SECTION_DATA = 0, 2, 10, 11
CALL, TAIL_CALL = 0x10, 0x12
I32_CONST, I64_CONST = 0x41, 0x42
END = b"\x0b"
REFERENCE_TYPES = (0x63, 0x64)
FIRST_MEMORY_OP, LAST_MEMORY_OP = 0x28, 0x3E
BLOCK_OPS = (0x02, 0x03, 0x04, 0x06)
# Branches, variables, tables, memory size and exceptions.
ONE_OPERAND_OPS = (
    0x07, 0x08, 0x09, 0x0C, 0x0D, 0x18, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x3F, 0x40, 0xD2, 0xD5, 0xD6,
)
# How many bytes each load instruction reads.
LOAD_SIZE = {
    0x28: 4, 0x29: 8, 0x2C: 1, 0x2D: 1, 0x2E: 2, 0x2F: 2,
    0x30: 1, 0x31: 1, 0x32: 2, 0x33: 2, 0x34: 4, 0x35: 4,
}


class Wasm:
    def __init__(self, data):
        if data[:4] != b"\0asm":
            sys.exit("Not a WebAssembly file")
        self.data = data
        self.imports = 0
        self.bodies, self.segments, self.names = [], [], {}
        p = 8
        while p < len(data):
            kind = data[p]
            size, p = self.unsigned(p + 1)
            if kind == SECTION_IMPORTS:
                self.read_imports(p)
            elif kind == SECTION_CODE:
                self.read_code(p)
            elif kind == SECTION_DATA:
                self.read_data(p)
            elif kind == SECTION_NAMES:
                self.read_names(p, p + size)
            p += size

    # Every reader takes a position and returns the value with the position after it.

    def unsigned(self, p):
        value = shift = 0
        while True:
            byte = self.data[p]
            p += 1
            value |= (byte & 127) << shift
            if byte < 128:
                return value, p
            shift += 7

    def signed(self, p):
        start = p
        value, p = self.unsigned(p)
        bits = 7 * (p - start)
        is_negative = value >> (bits - 1) & 1
        return (value - (1 << bits) if is_negative else value), p

    def skip_numbers(self, p, count):
        for _ in range(count):
            _, p = self.unsigned(p)
        return p

    def read_imports(self, p):
        n, p = self.unsigned(p)
        for _ in range(n):
            for _ in range(2):
                size, p = self.unsigned(p)
                p += size
            kind = self.data[p]
            p += 1
            if kind == 0:
                self.imports += 1
                _, p = self.unsigned(p)
            elif kind == 3:
                p = self.valtype(p) + 1
            elif kind == 4:
                _, p = self.unsigned(p + 1)
            else:
                if kind == 1:
                    p = self.valtype(p)
                flags, p = self.unsigned(p)
                _, p = self.unsigned(p)
                if flags & 1:
                    _, p = self.unsigned(p)

    def valtype(self, p):
        return self.signed(p + 1)[1] if self.data[p] in REFERENCE_TYPES else p + 1

    def read_code(self, p):
        n, p = self.unsigned(p)
        for _ in range(n):
            size, p = self.unsigned(p)
            self.bodies.append((p, p + size))
            p += size

    def read_data(self, p):
        n, p = self.unsigned(p)
        for _ in range(n):
            flags, p = self.unsigned(p)
            base = None
            if flags != 1:
                if flags == 2:
                    _, p = self.unsigned(p)
                if self.data[p] == I32_CONST:
                    base, p = self.signed(p + 1)
                    p += 1
                else:
                    p = self.data.index(END, p) + 1
            size, p = self.unsigned(p)
            if base is not None:
                self.segments.append((base, self.data[p : p + size]))
            p += size

    def read_names(self, p, end):
        size, p = self.unsigned(p)
        name = self.data[p : p + size]
        p += size
        while name == b"name" and p < end:
            kind = self.data[p]
            size, p = self.unsigned(p + 1)
            if kind == 1:
                n, q = self.unsigned(p)
                for _ in range(n):
                    index, q = self.unsigned(q)
                    length, q = self.unsigned(q)
                    self.names[index] = self.data[q : q + length].decode(errors="replace")
                    q += length
            p += size

    def instructions(self, p, end):
        # Yields (opcode, value), where value is a constant, a load/store offset or a called function.
        groups, p = self.unsigned(p)
        for _ in range(groups):
            _, p = self.unsigned(p)
            p = self.valtype(p)
        while p < end:
            op = self.data[p]
            value, p = self.operands(op, p + 1)
            yield op, value

    def operands(self, op, p):
        if op in (I32_CONST, I64_CONST):
            return self.signed(p)
        if FIRST_MEMORY_OP <= op <= LAST_MEMORY_OP:
            align, p = self.unsigned(p)
            if align & 64:
                p = self.skip_numbers(p, 1)
            return self.unsigned(p)
        if op in (CALL, TAIL_CALL):
            return self.unsigned(p)
        return None, self.skip_operands(op, p)

    def skip_operands(self, op, p):
        if op in ONE_OPERAND_OPS:
            return self.skip_numbers(p, 1)
        if op in BLOCK_OPS:
            return self.valtype(p) if self.data[p] in REFERENCE_TYPES else self.signed(p)[1]
        if op in (0x11, 0x13):  # indirect calls
            return self.skip_numbers(p, 2)
        if op == 0x0E:  # br_table
            count, p = self.unsigned(p)
            return self.skip_numbers(p, count + 1)
        if op == 0x1C:  # select with types
            count, p = self.unsigned(p)
            for _ in range(count):
                p = self.valtype(p)
            return p
        if op == 0x1F:  # try_table
            return self.skip_try_table(p)
        if op == 0xD0:  # ref.null
            return self.signed(p)[1]
        if op == 0x43:  # f32.const
            return p + 4
        if op == 0x44:  # f64.const
            return p + 8
        if op == 0xFC:
            return self.skip_bulk_memory(p)
        if op == 0xFD:
            return self.skip_vector(p)
        if op == 0xFE:
            return self.skip_atomic(p)
        if op <= 0x1B or 0x45 <= op <= 0xC4 or op in (0xD1, 0xD3, 0xD4):
            return p
        raise ValueError(f"unknown opcode {op:#x}")

    def skip_try_table(self, p):
        _, p = self.signed(p)
        count, p = self.unsigned(p)
        for _ in range(count):
            has_tag = self.data[p] < 2
            p = self.skip_numbers(p + 1, 2 if has_tag else 1)
        return p

    def skip_bulk_memory(self, p):
        sub, p = self.unsigned(p)
        if sub < 8:
            return p
        return self.skip_numbers(p, 2 if sub in (8, 10, 12, 14) else 1)

    def skip_vector(self, p):
        sub, p = self.unsigned(p)
        uses_memory = sub <= 11 or 84 <= sub <= 93
        if uses_memory:
            has_lane = 84 <= sub <= 91
            return self.skip_numbers(p, 2) + has_lane
        if sub in (12, 13):
            return p + 16
        return p + 1 if 21 <= sub <= 34 else p

    def skip_atomic(self, p):
        sub, p = self.unsigned(p)
        return p + 1 if sub == 3 else self.skip_numbers(p, 2)


class Memory:
    def __init__(self, segments):
        self.segments = sorted(segments)
        self.bases = [b for b, _ in self.segments]
        self.low = self.bases[0]
        self.high = max(b + len(d) for b, d in self.segments)

    def read(self, a, n):
        k = bisect_right(self.bases, a) - 1
        if k < 0:
            return b""
        base, d = self.segments[k]
        return d[a - base : a - base + n]

    def contains(self, address):
        return self.low <= address < self.high

    def template(self, address):
        # Rust stores a format template as a run of (pointer, length) pairs.
        parts = []
        while address % 4 == 0 and len(parts) < 8:
            pair = self.read(address + 8 * len(parts), 8)
            if len(pair) < 8:
                break
            pointer, size = struct.unpack("<II", pair)
            part = "" if (pointer, size) == (1, 0) else self.template_part(pointer, size)
            if part is None:
                break
            parts.append(part)
        return parts

    def template_part(self, pointer, size):
        if not self.contains(pointer) or not 0 < size < 200:
            return None
        text = self.read(pointer, size)
        is_source_file = text.startswith((b"crates/", b"src/", b"/rustc/")) or text.endswith(b".rs")
        if len(text) != size or not text.isascii() or is_source_file:
            return None
        return text.decode()

    def path(self, a):
        m = PATH.match(self.read(a, 100).decode("latin-1"))
        return m[0] if m else None


def join(parts):
    # A template never records a trailing placeholder, so infer it from the last character.
    path = "{}".join(parts)
    return path + "{}" if path[-1] in "/=" else path


def static_path(body, k, start, text, borders, mem):
    # Rust packs strings together without terminators, so work out where this one ends:
    # either its length is a constant nearby, or a load nearby reads its last bytes.
    sizes = {v for op, v in body[max(0, k - 10) : k + 14] if op == I32_CONST}
    for op, v in body[max(0, k - 40) : k + 40]:
        if op in LOAD_SIZE and v and start <= v < start + len(text):
            sizes.add(v + LOAD_SIZE[op] - start)
    sizes = [size for size in sizes if 3 <= size <= len(text)]
    if not sizes:
        return None
    exact = [size for size in sizes if start + size in borders or mem.read(start + size, 1) == b"\0"]
    return text[: min(exact) if exact else max(sizes)]


class Scanner:
    def __init__(self, wasm):
        self.names = wasm.names
        self.mem = Memory(wasm.segments)
        self.failed = 0
        self.code = self.read_functions(wasm)
        self.borders = self.find_borders(wasm)
        self.ours = {
            f for f in self.code if "matador_web::" in self.name(f) and "drop_in_place" not in self.name(f)
        }
        self.fixed_methods = self.find_fixed_methods()

    def name(self, function):
        return self.names.get(function, "")

    def read_functions(self, wasm):
        code = {}
        for number, (start, end) in enumerate(wasm.bodies, wasm.imports):
            try:
                code[number] = [(op, v) for op, v in wasm.instructions(start, end) if v is not None]
            except (ValueError, IndexError):
                self.failed += 1
        return code

    def find_borders(self, wasm):
        # Every address the program refers to is probably the start of something.
        borders = {v for body in self.code.values() for op, v in body if op == I32_CONST}
        for _, data in wasm.segments:
            whole_words = data[: len(data) // 4 * 4]
            borders.update(v for (v,) in struct.iter_unpack("<I", whole_words))
        return {v for v in borders if self.mem.contains(v)}

    def find_fixed_methods(self):
        # Helpers such as dialogs::ask pass a fixed method on to another function.
        fixed = {}
        for f in self.ours:
            body = self.code[f]
            if len(body) < 25 and any(op == CALL and v in self.ours for op, v in body):
                methods = {self.static_method(v) for op, v in body if op == I32_CONST} - {None}
                if len(methods) == 1:
                    fixed[f] = methods.pop()
        return fixed

    def static_method(self, address):
        # A Method in static memory is its tag byte followed by zeros.
        if address % 4 or not self.mem.contains(address):
            return None
        raw = self.mem.read(address, 8)
        return METHODS.get(raw[0]) if len(raw) == 8 and not any(raw[1:]) else None

    def method_name_at(self, address, following):
        # A method written as text, such as "PATCH", with its length in one of the next instructions.
        for op, size in following:
            if op == I32_CONST and 3 <= size <= 6:
                text = self.mem.read(address, size).decode("latin-1")
                if text in METHODS.values():
                    return text
        return None

    def scan(self):
        found = defaultdict(set)
        for function, body in self.code.items():
            events = [event for k in range(len(body)) if (event := self.event_at(body, k))]
            pair(events, found, self.name(function))
        return found

    def event_at(self, body, k):
        # Returns ("path", path), ("method", method) for a loose method, ("call", method) for a sure one, or None.
        op, v = body[k]
        if op in (I32_CONST, I64_CONST) and v in SPLATS:
            return "method", SPLATS[v]
        if op == CALL:
            return self.call_event(body, k, v)
        if (op == I32_CONST or op in LOAD_SIZE) and self.mem.contains(v):
            return self.address_event(body, k, op, v)
        return None

    def address_event(self, body, k, op, address):
        parts = self.mem.template(address) if op == I32_CONST else []
        if parts and PATH.match(parts[0]):
            return ("path", join(parts)) if parts != ["/api/v1"] else None
        for part in parts:
            if part.startswith("/api/v1/"):
                return "path", part
        if op == I32_CONST:
            method = self.method_name_at(address, body[k + 1 : k + 4])
            if method:
                return "call", method
        text = self.mem.path(address)
        if parts or not text:
            return None
        path = static_path(body, k, address, text, self.borders, self.mem)
        return ("path", path) if path else None

    def call_event(self, body, k, function):
        name = self.name(function)
        if "drop_in_place" in name:
            return None
        if helper := re.search(r"::net::(get|post)::", name):
            return "call", helper[1].upper()
        if function in self.fixed_methods:
            return "call", self.fixed_methods[function]
        if function in self.ours:
            for op, v in body[max(0, k - 14) : k]:
                if op == I32_CONST and (method := self.static_method(v)):
                    return "call", method
        return None


def pair(events, found, name):
    # Add each path in one function to found, with the methods that seem to belong to it.
    spots = [k for k, (kind, _) in enumerate(events) if kind == "path"]
    if not spots:
        return
    # Component bodies hold many unrelated constants, so only trust explicit calls there.
    is_big = len(spots) > 8 or "component_view" in name
    has_one_path = len({events[k][1] for k in spots}) == 1

    def values(kind, some_events):
        return [value for event_kind, value in some_events if event_kind == kind]

    methods = set()
    for n, k in reversed(list(enumerate(spots))):
        is_last = n + 1 == len(spots)
        before = events[spots[n - 1] + 1 if n else 0 : k]
        after = events[k + 1 :] if is_last else events[k + 1 : spots[n + 1]]

        methods_of_next_path = methods
        calls = values("call", after)
        if not calls and has_one_path:
            calls = values("call", events)
        if calls:
            methods = {calls[0]}
        elif is_big:
            methods = set()
        else:
            methods = set(values("method", after) or values("method", before))
            # Two paths in a row with nothing between them are alternatives for the same request.
            if not methods and not after and not is_last:
                methods = methods_of_next_path
        found[events[k][1]].update(methods)


def main():
    ap = argparse.ArgumentParser(description="Dump the API endpoints used by a Matador web client build.")
    ap.add_argument("wasm", nargs="?", default=HERE / "matador-web_bg.wasm")
    ap.add_argument("-o", "--output", default=HERE / "endpoints.txt")
    args = ap.parse_args()

    with open(args.wasm, "rb") as f:
        wasm = Wasm(f.read())
    if not wasm.names:
        print("Warning: function names are stripped, so many methods will be missing", file=sys.stderr)
    scanner = Scanner(wasm)
    found = scanner.scan()
    if scanner.failed:
        print(f"Warning: {scanner.failed} functions could not be decoded", file=sys.stderr)

    found = {p: m for p, m in found.items() if not NOT_API.match(p)}
    for p in found:
        if p.endswith("/api/v1/gateway"):
            found[p] = {"WEBSOCKET"}
        elif not found[p] and "?" in p:
            found[p] = {"GET"}
    known = sorted(p for p in found if found[p])
    unknown = sorted(p for p in found if not found[p])
    order = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "WEBSOCKET"]
    with open(args.output, "w") as f:
        f.write("# Paths are relative to /api/v1 unless they already start with it\n")
        for p in known:
            f.write(f"{','.join(sorted(found[p], key=order.index)):<18} {p}\n")
        f.write("\n# Method not determined; some of these are page links, not endpoints\n")
        for p in unknown:
            f.write(f"{'?':<18} {p}\n")
    print(f"{len(known)} endpoints and {len(unknown)} undetermined paths written to {args.output}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""List which API routes exist and which methods they take.

The server answers OPTIONS with 405 and an Allow header for a real route, and 404 otherwise.
No handler runs, so this needs no token and changes nothing.
"""
import argparse
import asyncio
import itertools
import re
from pathlib import Path

import aiohttp

HERE = Path(__file__).parent
SOURCES = [HERE / "documented.txt", HERE / "endpoints.txt"]
TRIES = 5
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]


def read_paths(files):
    paths = set()
    for file in files:
        for line in Path(file).read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                path = line.split()[-1].split("?")[0].removeprefix("/api/v1")
                # The dump's "/{}" stands for the two upload routes in documented.txt.
                if path != "/{}":
                    paths.add(path)
    return paths


def guess_paths(known):
    # The parents of known routes, plus every known sub-resource tried on every kind of object.
    guesses = set()
    for path in known:
        parts = path.split("/")
        guesses.update("/".join(parts[:length]) for length in range(2, len(parts)))

    objects = {match[0] for path in known if (match := re.match(r"/[a-z-]+/\{\}", path))}
    endings = {match[1] for path in known if (match := re.fullmatch(r"/[a-z-]+/\{\}(/[a-z-]+)", path))}
    guesses.update(objects)
    for parent, ending in itertools.product(objects, endings):
        guesses.update((parent + ending, parent + ending + "/{}"))
    return guesses - known


async def probe(session, api, path):
    # Returns the methods of a route, or None if it does not exist.
    for _ in range(TRIES):
        async with session.options(api + path.replace("{}", "0")) as response:
            if response.status == 404:
                return None
            if response.status != 429:
                allowed = re.split(r",\s*", response.headers.get("Allow", ""))
                return [method for method in METHODS if method in allowed] or [f"?{response.status}"]
            delay = float(response.headers.get("Retry-After", 2))
        await asyncio.sleep(delay)
    return ["?429"]


async def probe_all(paths, url, delay, workers):
    api = url.rstrip("/") + "/api/v1"
    queue = iter(sorted(paths))
    methods = {}
    async with aiohttp.ClientSession() as session:
        if await probe(session, api, "/no-such-route"):
            raise SystemExit("The server no longer answers 404 for unknown routes, so results would be wrong")

        async def worker():
            for path in queue:
                methods[path] = await probe(session, api, path)
                await asyncio.sleep(delay)

        await asyncio.gather(*(worker() for _ in range(workers)))
    return methods


def format_report(routes, guessed, missing):
    lines = ["# Paths are relative to /api/v1"]
    for path, methods in sorted(routes.items()):
        note = "  # guessed" if path in guessed else ""
        lines.append(f"{','.join(methods):<24} {path}{note}")
    lines += ["", "# Mentioned by a source, but not a route"]
    lines += [f"# {path}" for path in missing]
    return "\n".join(lines) + "\n"


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sources", nargs="*", default=SOURCES, help="files with one path per line")
    parser.add_argument("--guess", action="store_true", help="also try paths derived from the known ones")
    parser.add_argument("--url", default="https://matador.chat")
    parser.add_argument("--delay", type=float, default=0.25, help="seconds each worker waits between requests")
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("-o", "--output", default=HERE / "routes.txt")
    return parser.parse_args()


async def main():
    args = parse_arguments()
    known = read_paths(args.sources)
    guessed = guess_paths(known) if args.guess else set()
    print(f"Checking {len(known)} known and {len(guessed)} guessed paths")

    methods = await probe_all(known | guessed, args.url, args.delay, args.workers)
    routes = {path: found for path, found in methods.items() if found}
    missing = sorted(known - routes.keys())

    Path(args.output).write_text(format_report(routes, guessed, missing))
    print(f"{len(routes)} routes written to {args.output}; {len(missing)} known paths do not exist")


if __name__ == "__main__":
    asyncio.run(main())

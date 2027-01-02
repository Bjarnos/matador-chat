# matador-chat

Unofficial libraries for bots on [Matador](https://matador.chat). They are not made by or connected to Matador.

| Language | Install | Read more |
|---|---|---|
| Python | `pip install matador-chat` | [README](python/README.md), [documentation](https://matador.bjarnos.dev/) |
| TypeScript and JavaScript | `npm install matador-chat` | [README](typescript/README.md) |

For other languages, there are [docs of the API itself](https://matador.bjarnos.dev/api/).

## Working on the libraries

| Folder | What is in it |
|---|---|
| `python` | The Python library, with its tests and examples |
| `typescript` | The TypeScript library, with its tests and examples |
| `spec` | What is known about the API, and the names that all libraries share |
| `generator` | Makes the API docs and parts of the TypeScript library from `spec` |
| `analysis` | How the list of API routes is made; see its [README](analysis/README.md) |
| `docs` | The pages and styling around the documentation |

Run the tests of the Python library in the `python` folder:

```
python -m unittest tests/test_*.py
```

Run those of the generator in the main folder:

```
python -m unittest generator/tests/test_*.py
```

To preview the Python documentation, run `pip install pdoc` and then, in the `python` folder, `pdoc ./matador matador.api matador.core matador.oauth matador.voice`. `python generator/openapi.py` makes the API docs in `site/api`.

### The spec

| File | What is in it |
|---|---|
| `api_reference.txt` | The endpoints and types. Its top explains how to write them |
| `bot_access.txt` | Which endpoints a bot may use, made by `analysis/bot_access.py` |
| `names.json` | What each endpoint is called in the libraries, such as `messages.send` |
| `events.json` | The content of each live event, written like in `api_reference.txt`, and whether a `bot`, only a `person` or `nobody` got it in a test |
| `permissions.json` | The value of each permission |
| `cases` | How requests, the live connection and the cache have to behave. The tests of every library run these |

`openapi.json` has all of it, with the last three as `x-names`, `x-events` and `x-permissions`. When you add a method, event or permission, change it here and in each library. The tests tell you if you forget one. Then run `python -m generator.typescript` to update the TypeScript library.

### Releasing

```
python scripts/release.py python 1.0.0
python scripts/release.py typescript 1.0.0
```

This runs the tests, asks for release notes, updates the version and pushes a tag such as `python-v1.0.0`. GitHub then publishes to PyPI or npm and creates a release with those notes. For Python it also updates the documentation.

## License

MIT

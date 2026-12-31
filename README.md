# matador-chat

Unofficial libraries for bots on [Matador](https://matador.chat). They are not made by or connected to Matador.

| Language | Install | Read more |
|---|---|---|
| Python | `pip install matador-chat` | [README](python/README.md), [documentation](https://matador.bjarnos.dev/) |

For other languages, there are [docs of the API itself](https://matador.bjarnos.dev/api/).

## Working on the libraries

| Folder | What is in it |
|---|---|
| `python` | The Python library, with its tests and examples |
| `spec` | What is known about the API |
| `generator` | Makes the API docs from `spec` |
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

### Releasing

```
python scripts/release.py python 1.0.0
```

This runs the tests, asks for release notes, updates the version and pushes a tag such as `python-v1.0.0`. GitHub then publishes to PyPI, updates the documentation and creates a release with those notes.

## License

MIT

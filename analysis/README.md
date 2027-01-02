# Finding Matador's API routes

Matador's docs do not list every route, so these scripts work them out. Run them again when Matador changes. Nothing here is part of the installed library.

Run everything from the main folder, in this order:

1. **Download the web client.** It is not kept in git because it is large.
   ```
   curl --compressed -o analysis/matador-web_bg.wasm https://matador.chat/matador-web_bg.wasm
   ```
2. **`python analysis/dump_endpoints.py`** reads the routes the web client uses and writes `endpoints.txt`.
3. **`python analysis/routes.py`** asks the server which of those routes exist and writes `routes.txt`. It changes nothing and needs no token. It also checks `documented.txt`, a list kept by hand of routes that only the docs mention.
4. **`python analysis/bot_access.py --server <id>`** tries each route with a bot token and writes `spec/bot_access.txt`.
5. **Update `spec/api_reference.txt`** by hand, with the date at the top. It has everything known about each route, and its
   top explains how to write it. New events go in `spec/events.json` and `docs/api.md`.
6. **`python -m unittest generator/tests/test_*.py`**, and `python -m unittest tests/test_*.py` in the `python` folder, then show
   what `api_reference.txt` and the library are missing.
7. **`python generator/openapi.py`** makes the API docs in `site/api`. Add `--unknown` to list what is not known yet.

## Before running `bot_access.py`

- It makes and removes real channels, messages, roles and more, so use a private server made for testing.
- Give the bot's role every permission. Otherwise some routes cannot be tested.
- Put the token in `.env` as `BOT_TOKEN`.
- If it prints `LEFT BEHIND`, remove that item by hand.

import inspect

from matador.api import Group

HOOK = "/api/v1/webhooks/1/key"


async def routes_used_by(bot):
    # Call every method of a bot without sending anything, and return its (method, route) pairs.
    used = set()

    async def record(method, route, *ids, **_):
        assert route.count("{}") == len(ids), route
        used.add((method, route))

    bot.http.request = record
    for group in vars(bot).values():
        if not isinstance(group, Group):
            continue
        group._request = record
        for name, method in inspect.getmembers(group, inspect.iscoroutinefunction):
            # connect() makes a real connection; test_voice.py covers it.
            if not name.startswith("_") and name != "connect":
                await method(*(HOOK if arg.name == "address" else "1" for arg in required_arguments(method)))
    await bot.me()
    return used


def required_arguments(method):
    return [
        parameter
        for parameter in inspect.signature(method).parameters.values()
        if parameter.default is parameter.empty and parameter.kind is parameter.POSITIONAL_OR_KEYWORD
    ]

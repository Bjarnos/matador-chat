import inspect

from matador.api import Group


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
            if not name.startswith("_"):
                await method(*("1" for _ in required_arguments(method)))
    await bot.me()
    return used


def required_arguments(method):
    return [
        parameter
        for parameter in inspect.signature(method).parameters.values()
        if parameter.default is parameter.empty and parameter.kind is parameter.POSITIONAL_OR_KEYWORD
    ]

import enum


class Permissions(enum.IntFlag):
    """What a member or role may do.

    Combine them with `|`, and pass them anywhere Matador takes permissions:

    ```python
    await bot.roles.create(server_id, name="Helper", permissions=Permissions.KICK_MEMBERS | Permissions.SPEAK)
    ```

    Matador sends permissions as text. Read them with `Permissions(int(role["permissions"]))`, and
    check one with `Permissions.SPEAK in permissions`.
    """

    ADMINISTRATOR = 1 << 0
    MANAGE_SERVER = 1 << 1
    MANAGE_ROLES = 1 << 2
    MANAGE_CHANNELS = 1 << 3
    CREATE_INVITES = 1 << 4
    KICK_MEMBERS = 1 << 5
    BAN_MEMBERS = 1 << 6
    TIME_OUT_MEMBERS = 1 << 7
    VIEW_AUDIT_LOG = 1 << 8
    MANAGE_WEBHOOKS = 1 << 9
    VIEW_CHANNELS = 1 << 10
    SEND_MESSAGES = 1 << 11
    # The web client has no name for 1 << 12.
    MANAGE_MESSAGES = 1 << 13
    EMBED_LINKS = 1 << 14
    ATTACH_FILES = 1 << 15
    READ_HISTORY = 1 << 16
    MENTION_EVERYONE = 1 << 17
    ADD_REACTIONS = 1 << 18
    USE_APP_COMMANDS = 1 << 19
    CONNECT = 1 << 20
    SPEAK = 1 << 21
    SHARE_SCREEN_AND_CAMERA = 1 << 22
    MUTE_MEMBERS = 1 << 23
    MOVE_MEMBERS = 1 << 24
    MANAGE_EVENTS = 1 << 25
    MANAGE_NICKNAMES = 1 << 26


def permissions_as_text(value):
    # Matador wants permissions as text, but JSON would write them as a number.
    if isinstance(value, Permissions):
        return str(int(value))
    if isinstance(value, dict):
        return {key: permissions_as_text(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [permissions_as_text(item) for item in value]
    return value

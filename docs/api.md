This describes what bots, OAuth apps and webhooks can call on [Matador](https://matador.chat), in any language.
For Python there is a [library](https://matador.bjarnos.dev/). The [OpenAPI file](openapi.json) of this page can
generate clients for other languages.

**This is unofficial** and not made by or connected to Matador, which has [its own docs](https://matador.chat/developers/docs) but
does not document most of this. It comes from the web client and from tests with a bot, so it can be wrong or out of date. The version is the day it was last checked.

What is missing is marked:

- **Not known**: nothing showed what it is
- **Inferred**: a guess from names in the code of the web client, not confirmed
- **Refused** or **not completed**: a bot could not do this in a test, for the reason given
- **Type not known**: the field exists, but not whether it is text, a number or something else

Whether a field can be `null` is mostly not known either. Request fields are those that the web client or the Python library sends. There can be more, and which ones are
required is mostly not known. The `message` of an error often names the one that is missing.

Endpoints that are only for people are left out. Some of the others did not work for a bot in a test either, such as those that
need the owner of a server. Each of them says why.

# Basics

Addresses start with `https://matador.chat/api/v1`. Send and expect JSON, unless an endpoint says otherwise.

Ids are numbers written as text, such as `"1234"`. Buttons, menus and forms have ids that you choose yourself.

## Signing in

Send the token from **Bot** in the developer portal with each request:

```
Authorization: Bot <token>
```

Webhooks have a key in their address instead, and OAuth uses an access token.

## Errors

An error has a `code` for programs, such as `forbidden`, and a `message` for people. OAuth can use `error` and
`error_description` instead. The full list of codes is not known.

Some errors are plain text instead of JSON, so check the Content-Type before you read them. This happens with the status 400 when
something in the query is wrong or missing, and with 415 when a form has the wrong Content-Type.

## Limits

When you send too much, you get the status 429. Wait the number of seconds in the header `Retry-After`, then try again.
The code of the error is `slow_down`. These limits are known:

- A bot can make 1000 requests in 20 seconds
- A bot can send 10 messages in 8 seconds in each channel
- A webhook can post 30 times a minute

## Permissions

Permissions are a number written as text. Add up the values of the ones you want:

<!-- permissions -->

The web client has no name for the value 4096.

# OAuth

This lets people sign in to your website with their Matador account. Add the address they come back to under **OAuth2**
in the developer portal.

1. Make a random `state` and a random `code_verifier`, and keep both for this visitor.
2. Send them to `https://matador.chat/authorize` with this query:
   - `client_id` and `redirect_uri`
   - `response_type`: `code`
   - `scope`: the scopes, with spaces between them
   - `state`
   - `code_challenge`: the SHA-256 hash of `code_verifier`, as base64url without `=`
   - `code_challenge_method`: `S256`
3. They come back to your `redirect_uri` with `code` and `state` in the query, or with `error` if they refused.
   Check that `state` is the one you made. If there is an `iss`, it has to be `https://matador.chat`.
4. Within a minute, send the `code` to `POST /oauth/token`.
5. Send the `access_token` as `Authorization: Bearer <token>`. It works for an hour. The `refresh_token` works once and
   lasts 30 days.

Programs that people run themselves should leave out `client_secret`, as people could read it.

| Scope | What it allows |
|---|---|
| `identify` | Get the name and picture with `GET /oauth/me` |
| `email` | Also get the email address |
| `servers` | List their servers with `GET /oauth/servers` |
| `servers.join` | Add them to a server with `PUT /oauth/servers/{server_id}` |
| `openid` | Also get a signed `id_token` |
| `bot` | Add your bot to a server they pick, with the `permissions` in the query |
| `commands` | Add the commands of your app |

Matador also supports OpenID Connect, so most libraries can read all of this from
`https://matador.chat/.well-known/openid-configuration`.

# Live events

Open a WebSocket to `wss://matador.chat/api/v1/gateway` with the same `Authorization` header. A wrong token gives the
status 401 or 403. There is nothing to send after connecting. Each event is JSON text with its type in `t` and its
content in `d`:

```json
{"t": "SERVER_DELETE", "d": {"id": "1234"}}
```

`READY` comes first, each time you connect. The Python library pings every 30 seconds and connects again after a second
if the connection closes, then waits twice as long each time, up to a minute. Whether Matador needs the pings is not known.
You do not get events that you missed, but the next `READY` has everything the bot can see.

Large bots can spread their servers over several connections with the query `shard=0,4`, for the first of four. Direct messages always go to shard 0.

Turn these on under **Bot** in the developer portal, or parts of the events are left out:

| Setting | Without it |
|---|---|
| Server members | You only see your own bot in the member list |
| Presence | Everyone looks offline |
| Message content | Messages are empty, unless they mention the bot, are sent to it directly or are its own |

These are all the events that the web client knows. The ones marked with ✓ reached a bot in a test, with all the
fields that they had. The others say **Untested** if they were never seen, or **Not seen by a bot** if only a person got them.
Untested ones can have more fields.

## Messages

| Event | Content |
|---|---|
| `MESSAGE_CREATE` ✓ | `Message` |
| `MESSAGE_UPDATE` ✓ | `Message` |
| `MESSAGE_DELETE` ✓ | `channel_id`, `id` |
| `MESSAGE_PURGE` | **Not seen by a bot**. `channel_id`, `ids`: the messages that were removed, such as those of someone who was banned |
| `REACTION_ADD` ✓ | `channel_id`, `message_id`, `user_id`, `emoji` |
| `REACTION_REMOVE` ✓ | `channel_id`, `message_id`, `user_id`, `emoji` |
| `VOTE` ✓ | `channel_id`, `message_id`, `user_id`, `choices`: the positions of all the choices someone has now, so it is empty when they take their vote back |
| `TYPING_START` ✓ | `channel_id`, `user_id` |

## Servers

| Event | Content |
|---|---|
| `SERVER_CREATE` ✓ | `Server`. You joined a server |
| `SERVER_UPDATE` ✓ | `Server`, but with `members` empty |
| `SERVER_DELETE` ✓ | `id` |
| `CHANNEL_CREATE` ✓ | `Channel`. This also comes when a channel or thread changes. `joined`, `last_read` and `pings` are not right for you here |
| `CHANNEL_DELETE` ✓ | `id`, `server_id` |
| `MEMBER_JOIN` ✓ | `server_id`, `member`: `Member` |
| `MEMBER_UPDATE` ✓ | `server_id`, `member`: `Member`. About someone in one server, such as a new nickname |
| `MEMBER_LEAVE` ✓ | `server_id`, `user_id` |

## People

| Event | Content |
|---|---|
| `USER_UPDATE` ✓ | `User`. About their account, such as a new name. You also get this about yourself |
| `PRESENCE_UPDATE` ✓ | `user_id`, `presence` |
| `RELATION_UPDATE` | **Not seen by a bot**, as bots cannot have friends. `user`: `User`, `tie` (such as `friend` or `outgoing`), `presence` |
| `RELATION_REMOVE` | **Not seen by a bot**. `user_id` |

## Direct messages

| Event | Content |
|---|---|
| `DM_CREATE` ✓ | `Dm` |
| `DM_DELETE` ✓ | `id` |
| `RECEIPT` ✓ | `channel_id`, `user_id`, `message_id`: how far someone has read |

## Calls

| Event | Content |
|---|---|
| `VOICE` ✓ | `VoiceState`. Someone joined a call or their state in it changed |
| `VOICE_END` ✓ | `channel_id`, `user_id` |
| `VOICE_MOVE` ✓ | `channel_id`: the call to join instead, or `null` if you were disconnected |
| `RING` ✓ | `channel_id`, `user_id`: who is calling |
| `RING_END` ✓ | `channel_id` |

## This account

| Event | Content |
|---|---|
| `READY` ✓ | `me`: `Me`, `servers`: [`Server`], `dms`: [`Dm`], `relations`: the same as in `RELATION_UPDATE`, `notify`: the same as in `NOTIFY_UPDATE`, `voice`: a list that was empty in the test, probably of `VoiceState` |
| `ME_UPDATE` ✓ | The same as `me` in `READY` |
| `THREAD_JOIN` ✓ | `id` of the thread, `joined`: whether you joined or left |
| `READ` ✓ | `channel_id`, `message_id` |
| `NOTIFY_UPDATE` ✓ | `place_id` (a server or channel), `level` (`null` when it was reset), `until` |
| `SEEN` | **Untested**. Not known. `PUT /activity/seen` did not cause it for a bot |

## Posts

| Event | Content |
|---|---|
| `POST_NEW` | **Untested**. Not known. Making a post did not cause it for the author or for a bot |
| `POST_CHANGE` | **Not seen by a bot**. `id`, `root`, `gone`. The author got this when they deleted a post, but not when they edited or liked it |
| `ACTIVITY` | **Untested**. Not known. A mention in a channel did not cause it |

## Apps

| Event | Content |
|---|---|
| `INTERACTION` ✓ | See the chapter Interactions |
| `PRIVATE` | **Not seen by a bot**. `Message`: a private answer, sent to the person who used the app |

# Interactions

When someone uses a command, button, menu or form, you get the event `INTERACTION`:

| Field | What it is |
|---|---|
| `id`, `token` | Use these in the address of your answer. No other sign-in is needed |
| `app_id` | Your app |
| `kind` | `command`, `button`, `menu`, `form` or `suggest` |
| `name` | The name of the command, or the id of the button, menu or form |
| `options` | What someone filled in for a command or form, as an object. Numbers are numbers, the rest was text |
| `typing` | For `suggest`, the name of the option that someone is typing |
| `values` | A list of what someone picked in a menu |
| `user` | Who did it, a `User` |
| `permissions` | The permissions of that person |
| `server_id`, `channel_id` | Where it happened |
| `message` | The `Message` that the button or menu is on, or that the command was picked from, or `null` |
| `target` | The `User` that the command was picked from, or `null` |

Answer within 5 seconds with `POST /interactions/{interaction_id}/{token}`. If you need longer, answer `{"wait": true}` and
give the real answer with `PATCH` within 15 minutes.

Commands can be typed (`chat`) or be in the menu of a message (`message`) or person (`person`).

All fields of a form have to be filled in. To suggest choices, answer with a list of texts: `{"choices": ["pink", "blue"]}`.

# Endpoints

Instead of a WebSocket, an app can have a web address that Matador sends events to. Set it under **Webhooks** in the
developer portal and pick the events:

| Event | When |
|---|---|
| `command.run` | Someone uses a command, button, menu or form. What you send back is the answer |
| `app.added`, `app.removed` | The app is added to a server or by a person, or taken out again |
| `message.created` | There is a new message that the app can read |
| `member.joined`, `member.left` | Someone joins or leaves |

This chapter comes from the docs of Matador and is not tested. The exact body of the requests is not known, except that
events have an `id`, so you can tell when one comes twice.

Each request has the header `matador-signature: t=1700000000,v1=5f3a…`. To check it, join the time, a full stop and the
exact body, and sign that with your signing key using HMAC SHA-256. Compare it with `v1` in constant time, and refuse anything
older than five minutes.

Any answer but a 2xx counts as a failure. Matador tries again after 10 seconds, 1 minute, 10 minutes, 1 hour and 6 hours.

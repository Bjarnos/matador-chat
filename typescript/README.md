# matador-chat for TypeScript and JavaScript

A library for bots on [Matador](https://matador.chat). It is unofficial and not made by or connected to Matador.

```
npm install matador-chat
```

It needs Node.js 22.18 or newer. This is an early version, so things can still change.

```ts
import { Bot } from "matador-chat";

const bot = new Bot("your bot token");

bot.command("hi", { about: "Say hi" }, (ctx) => ctx.reply("Hello!"));

bot.on("MESSAGE_CREATE", async (message) => {
  if (message.content === "ping") await message.reply("pong");
});

await bot.start();
```

- Starting a bot that has commands **replaces the app's whole command list**. While testing, use `new Bot(token, { testServer: "server id" })` to add them to one server only.
- To read messages that do not mention the bot, turn on **Message content** in the developer portal.
- Keep the token out of your code.

## What you can do

The calls are in the same groups as in the [Python library](https://matador.bjarnos.dev/), such as `bot.messages`, `bot.channels` and `bot.roles`. Methods are in camelCase, and fields have the names that Matador uses:

```ts
import { Permissions } from "matador-chat";

await bot.messages.send(channel, "The report", { files: [{ name: "report.pdf", data: bytes }] });
await bot.roles.create(server, { name: "Helper", permissions: Permissions.KICK_MEMBERS | Permissions.MUTE_MEMBERS });
const answer = await bot.waitFor("MESSAGE_CREATE", (m) => m.channel_id === channel, { timeout: 60 });
```

`bot.cache` has what the bot can see, without a request: `server`, `channel`, `role`, `member`, `voice`, `permissions`, `allowed`, `rank` and more. It is up to date before your handlers run. The second argument of a handler is what an event replaced:

```ts
bot.on("MEMBER_UPDATE", ({ member }, before) => {
  if (before && before.nick !== member.nick) console.log("New nickname");
});
```

Handle buttons, menus and forms with `bot.button(id, handler)`, `bot.menu` and `bot.form`. Permissions are bigints; read those from Matador with `BigInt(role.permissions)`.

For anything else, use `await bot.request("GET", "/channels/{}/pins", [channel])`. When Matador refuses a request, it throws an `ApiError`.

Not here yet: sound in calls, signing in with Matador and user accounts.

## Working on it

```
npm ci
npm run check
npm test
```

`src/generated` is made from `spec`. After a change there, run `python -m generator.typescript` in the main folder. To try the example, run `BOT_TOKEN=... node examples/bot.ts`.

## License

MIT

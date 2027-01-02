import assert from "node:assert/strict";
import { afterEach, beforeEach, mock, test } from "node:test";
import { type WebSocket } from "ws";
import { Bot, ConnectionError, Permissions } from "../src/index.ts";
import { timing } from "../src/timing.ts";
import { FakeMatador, reply } from "./server.ts";

const MESSAGE = { id: "9", channel_id: "5", content: "ping" };
let matador: FakeMatador;
let bot: Bot;
let url: string;

beforeEach(async () => {
  mock.method(console, "warn", () => {});
  matador = new FakeMatador();
  url = await matador.start();
  bot = new Bot(" secret ", { url, app: "7", shard: [0, 4] });
});
afterEach(() => {
  bot.close();
  matador.stop();
  mock.restoreAll();
});

const calls = () => matador.seen.map(({ method, path, json }) => [method, path, json]);

async function connect(target = bot) {
  const connected = Promise.withResolvers<WebSocket>();
  let seen: unknown[] = [];
  matador.connect = (path, { authorization }) => {
    seen = [path, authorization];
    return connected.resolve;
  };
  const stopped = target.start();
  const socket = await Promise.race([connected.promise, stopped.then(() => assert.fail("it stopped"))]);
  return { stopped, seen, send: (t: string, d: unknown) => socket.send(JSON.stringify({ t, d })) };
}

async function until(done: () => boolean) {
  const end = Date.now() + 5000;
  while (!done()) {
    assert(Date.now() < end, "this took too long");
    await new Promise((resolve) => setTimeout(resolve, 5));
  }
}

test("messages can be answered", async () => {
  bot.on("MESSAGE_CREATE", (message) => message.reply("pong", { cards: [{ title: "x" }] }));
  const { stopped, seen, send } = await connect();
  assert.deepEqual(seen, ["/api/v1/gateway?shard=0%2C4", "Bot secret"]);
  send("MESSAGE_CREATE", MESSAGE);
  await until(() => matador.seen.length === 1);
  assert.deepEqual(calls(), [
    ["POST", "/channels/5/messages", { reply_to: "9", content: "pong", cards: [{ title: "x" }] }],
  ]);
  bot.close();
  await stopped;
});

test("commands and components", async () => {
  const fields = { about: "Ask", options: [{ name: "q", required: true }] };
  bot.command("poll", fields, (ctx) => ctx.reply(String(ctx.options.q), { private: true }));
  bot.button("vote", (ctx) => ctx.update(ctx.argument));
  bot.menu("place", (ctx) => ctx.reply(ctx.values[0] ?? ""));
  bot.suggest("poll", (ctx) => ctx.suggest([ctx.typing ?? ""]));
  const { send } = await connect();
  const interact = (data: object) => send("INTERACTION", { id: "1", token: "tok", ...data });
  interact({ kind: "chat", name: "poll", options: { q: "a" } });
  interact({ kind: "button", name: "vote:yes:no" });
  interact({ kind: "menu", name: "place", values: ["north"] });
  interact({ kind: "suggest", name: "poll", typing: "q" });
  interact({ kind: "command", name: "unknown" });
  await until(() => matador.seen.length === 5);
  assert.deepEqual(calls()[0], ["PUT", "/apps/7/commands", [{ name: "poll", ...fields }]]);
  const answers = matador.seen.slice(1).map(({ path, json }) => [path, JSON.stringify(json)]).sort();
  assert.deepEqual(answers, [
    { choices: ["q"] }, { content: "a", private: true }, { content: "north" }, { content: "yes:no", update: true },
  ].map((body) => ["/interactions/1/tok", JSON.stringify(body)]));
});

test("a failing handler does not stop the others", async () => {
  const errors = mock.method(console, "error", () => {});
  let handled = 0;
  bot.on("SERVER_DELETE", () => { throw new Error("oops"); });
  bot.on("SERVER_DELETE", () => handled++);
  const { send } = await connect();
  send("SERVER_DELETE", { id: "1" });
  await until(() => handled === 1);
  assert.equal(errors.mock.callCount(), 1);
});

test("handlers get what was in the cache before", async () => {
  const seen: unknown[] = [];
  bot.on("CHANNEL_CREATE", (channel, before) => {
    const cached = bot.cache.channel(channel.id);
    seen.push([before?.name, cached && "name" in cached && cached.name]);
  });
  const errors = mock.method(console, "error", () => {});
  const { send } = await connect();
  send("READY", { servers: [{ id: "5", channels: [{ id: "6", name: "a" }] }] });
  send("MEMBER_UPDATE", { server_id: "5" });
  send("CHANNEL_CREATE", { id: "6", server_id: "5", name: "b" });
  send("CHANNEL_CREATE", { id: "7", server_id: "5", name: "c" });
  await until(() => seen.length === 2);
  assert.deepEqual(seen, [["a", "b"], [undefined, "c"]]);
  assert.equal(errors.mock.callCount(), 1);
});

test("waiting for an event", async () => {
  const { send } = await connect();
  const answer = bot.waitFor("MESSAGE_CREATE", (message) => message.content === "yes", { timeout: 5 });
  send("MESSAGE_CREATE", MESSAGE);
  send("MESSAGE_CREATE", { ...MESSAGE, id: "10", content: "yes" });
  assert.equal((await answer).id, "10");
  await assert.rejects(bot.waitFor("READY", undefined, { timeout: 0.01 }), { name: "TimeoutError" });
  const failing = bot.waitFor("TYPING_START", () => { throw new Error("bad check"); });
  send("TYPING_START", {});
  await assert.rejects(failing, /bad check/);
});

test("waiting for an interaction keeps it from the handler", async () => {
  let handled = 0;
  bot.button("sure", () => handled++);
  const { send } = await connect();
  const press = bot.waitForInteraction("sure", undefined, { timeout: 5 });
  send("INTERACTION", { id: "1", token: "a", kind: "button", name: "sure:yes" });
  assert.equal((await press).argument, "yes");
  assert.equal(handled, 0);
  send("INTERACTION", { id: "2", token: "b", kind: "button", name: "sure:no" });
  await until(() => handled === 1);
});

test("files are uploaded first", async () => {
  matador.answer = (response) => reply(response, 200, { id: "77" });
  const data = new TextEncoder().encode("Hi");
  await bot.messages.send("5", "look", { files: ["3", { name: "a b.txt", data }] });
  const [upload, message] = matador.seen;
  assert.deepEqual([upload?.path, upload?.query, upload?.raw.toString()], ["/channels/5/files", { name: "a b.txt" }, "Hi"]);
  assert.deepEqual(message?.json, { content: "look", files: ["3", "77"] });
});

test("bytes stay bytes", async () => {
  matador.answer = (response) => void response.writeHead(200, { "Content-Type": "image/png" }).end(Buffer.from([0, 255]));
  assert.deepEqual(await bot.files.media("x"), new Uint8Array([0, 255]));
});

test("permissions are sent as text", async () => {
  await bot.roles.create("1", { name: "Helper", permissions: Permissions.KICK_MEMBERS | Permissions.SPEAK });
  assert.deepEqual(matador.seen[0]?.json, { name: "Helper", permissions: String((1 << 5) | (1 << 21)) });
});

test("starting survives a server error but not a refusal", async () => {
  mock.method(timing, "sleep", async () => {});
  bot.command("x", {}, () => {});
  const statuses = [503, 403];
  matador.answer = (response) => void reply(response, statuses.shift() ?? 200, { code: "no" });
  await assert.rejects(bot.start(), { name: "ApiError", status: 403 });
  assert.equal(matador.seen.length, 2);
});

test("only the first shard sends the commands, and the app is looked up", async () => {
  matador.answer = (response) => void reply(response, 200, { id: "8" });
  for (const index of [1, 0]) {
    const shard = new Bot("secret", { url, shard: [index, 2], testServer: "4" }).command("x", {}, () => {});
    await connect(shard);
    shard.close();
    if (index) assert.equal(matador.seen.length, 0);
  }
  assert.deepEqual(matador.seen.map(({ path, query }) => [path, query]), [
    ["/bot", {}], ["/apps/8/commands", { server: "4" }],
  ]);
});

test("mistakes are refused", async () => {
  for (const shard of [[4, 4], [-1, 4], [0, 0]] as const) assert.throws(() => new Bot("x", { shard }), RangeError);
  bot.button("a", () => {});
  assert.throws(() => bot.button("a", () => {}), /already/);
  matador.stop();
  await assert.rejects(bot.me(), ConnectionError);
});

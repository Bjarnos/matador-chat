import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, describe, mock, test } from "node:test";
import { ApiError, Bot } from "../src/index.ts";
import { timing } from "../src/timing.ts";
import { FakeMatador, reply } from "./server.ts";

const read = (name: string) => JSON.parse(readFileSync(new URL(`../../spec/cases/${name}`, import.meta.url), "utf8"));
const matador = new FakeMatador();
let bot: Bot;
let waits: number[] = [];
let stopAfter = Infinity;

before(async () => {
  bot = new Bot("secret", { url: await matador.start() });
  mock.method(console, "warn", () => {});
  mock.method(timing, "sleep", async (seconds: number) => {
    waits.push(seconds);
    if (waits.length >= stopAfter) bot.close();
  });
});
after(() => matador.stop());

describe("http", () => {
  for (const { name, call, answers, sent, waits: expected, result, error, refused } of read("http.json")) {
    test(name, async () => {
      waits = [];
      matador.seen.length = 0;
      const left = [...answers];
      matador.answer = (response) => {
        const { status, headers, json, text } = left.shift();
        if (text === undefined) reply(response, status, json, headers);
        else response.writeHead(status, { "Content-Type": "text/plain", ...headers }).end(text);
      };
      const request = bot.request(call.method, call.route, call.ids, { query: call.query, body: call.body });
      if (refused) await assert.rejects(request, TypeError);
      else if (error) {
        await assert.rejects(request, (caught) => {
          assert(caught instanceof ApiError);
          const { status, code = null, explanation = null } = caught;
          assert.deepEqual({ status, code, message: explanation }, error);
          return true;
        });
      } else assert.deepEqual((await request) ?? null, result);
      assert.deepEqual(waits, expected);
      assert.equal(left.length, 0);
      if (sent) assert.deepEqual(matador.seen.map(({ path, query, json }) => ({ path, query, json })), [sent]);
    });
  }
});

describe("gateway", () => {
  for (const { name, connections, waits: expected, error } of read("gateway.json")) {
    test(name, async () => {
      waits = [];
      stopAfter = error ? Infinity : expected.length;
      const left = [...connections];
      matador.connect = () => {
        const next = left.shift();
        if (typeof next === "number") return next;
        return (socket) => {
          if (next === "ready") socket.send('{"t": "READY", "d": {}}');
          socket.close();
        };
      };
      if (error) await assert.rejects(bot.start(), { name: "ApiError", status: error });
      else await bot.start();
      assert.deepEqual(waits, expected);
      assert.equal(left.length, 0);
    });
  }
});

import { Cache, type Replaced } from "./cache.ts";
import { type GatewayEvent, listen, type Shard } from "./gateway.ts";
import { Api, type CommandsReplaceBody } from "./generated/api.ts";
import type { EventContents } from "./generated/events.ts";
import type { App, Message } from "./generated/types.ts";
import { ApiError, ConnectionError, Http, type HttpOptions, type RequestOptions, TOO_MANY_REQUESTS } from "./http.ts";
import { Interaction } from "./interaction.ts";
import { type LiveMessage, LiveMessages } from "./messages.ts";
import { MAX_DELAY, timing } from "./timing.ts";

export type EventName = keyof EventContents;
export type EventContent<E extends EventName> =
  E extends "MESSAGE_CREATE" | "MESSAGE_UPDATE" ? LiveMessage : EventContents[E];
/** What the cache had before the event, if anything. */
export type EventBefore<E extends EventName> = E extends keyof Replaced ? Replaced[E] | undefined : undefined;
export type InteractionHandler = (ctx: Interaction) => unknown;
export type CommandFields = Omit<CommandsReplaceBody[number], "name">;

export interface BotOptions extends HttpOptions {
  /** The id of the app. The bot looks it up if you leave it out. */
  app?: string;
  /** Only add the commands to the server with this id. */
  testServer?: string;
  /** For large bots, such as `[0, 4]` for the first of four connections. Only shard 0 sends the commands to Matador. */
  shard?: Shard;
}

interface WaitOptions {
  /** In seconds. */
  timeout?: number;
}

interface Waiter {
  key: string;
  check: (content: any) => unknown;
  resolve: (content: any) => void;
  reject: (error: unknown) => void;
}

// Not an event name, so it cannot be mixed up with one.
const COMPONENT = "component";

function prefixOf(name: string): string {
  return name.split(":", 1)[0] ?? name;
}

/** An official bot, signed in with the token from the developer portal. */
export class Bot extends Api {
  override readonly messages: LiveMessages;
  /** What the bot can see, without a request. */
  readonly cache = new Cache();
  readonly #options: BotOptions;
  readonly #commands: CommandsReplaceBody = [];
  readonly #events = new Map<string, ((content: any, before: any) => unknown)[]>();
  readonly #handlers = new Map<string, InteractionHandler>();
  readonly #waiters = new Set<Waiter>();
  #running: AbortController | undefined;

  constructor(token: string, options: BotOptions = {}) {
    const { shard } = options;
    if (shard && !(shard[0] >= 0 && shard[0] < shard[1])) {
      throw new RangeError(`Shard [${shard.join(", ")}] does not exist, the first of four is [0, 4]`);
    }
    super(new Http(token, options));
    this.#options = options;
    this.messages = new LiveMessages(this.http);
  }

  /** Get the app, with the user of the bot in `bot`. */
  me(): Promise<App> {
    return this.request("GET", "/bot");
  }

  /** Call a route this library does not cover: `request("GET", "/channels/{}/pins", [channel])`. */
  request<T = unknown>(method: string, route: string, ids?: string[], options?: RequestOptions): Promise<T> {
    return this.http.request(method, route, ids, options);
  }

  /**
   * Handle a live event. `READY` comes first, each time the bot connects.
   *
   * `bot.cache` already has the change when your handler runs. For events that replace or remove something,
   * `before` is what it had until then.
   */
  on<E extends EventName>(event: E, handler: (content: EventContent<E>, before: EventBefore<E>) => unknown): this {
    this.#events.set(event, [...(this.#events.get(event) ?? []), handler]);
    return this;
  }

  /**
   * Handle a command. What people fill in is in `ctx.options`.
   * When the bot starts, its commands **replace the whole list** of the app.
   */
  command(name: string, fields: CommandFields, handler: InteractionHandler): this {
    this.#handle("command", name, handler);
    this.#commands.push({ name, ...fields });
    return this;
  }

  /** Handle a button. A handler for `vote` also gets ids such as `vote:yes`. */
  button(id: string, handler: InteractionHandler): this {
    return this.#handle("button", id, handler);
  }

  /** Handle a menu. What someone picked is in `ctx.values`. */
  menu(id: string, handler: InteractionHandler): this {
    return this.#handle("menu", id, handler);
  }

  /** Handle a form. What someone wrote is in `ctx.options`. */
  form(id: string, handler: InteractionHandler): this {
    return this.#handle("form", id, handler);
  }

  /** Offer choices for the options of a command while someone types, with `ctx.suggest`. */
  suggest(command: string, handler: InteractionHandler): this {
    return this.#handle("suggest", command, handler);
  }

  /** Wait for the next live event of a kind that passes the check. */
  waitFor<E extends EventName>(
    event: E, check: (content: EventContent<E>) => unknown = () => true, options: WaitOptions = {},
  ): Promise<EventContent<E>> {
    return this.#wait(event, check, options);
  }

  /** Wait until someone uses a button, menu or form. It then does not go to a handler as well. */
  waitForInteraction(
    id: string, check: InteractionHandler = () => true, options: WaitOptions = {},
  ): Promise<Interaction> {
    const wanted = (ctx: Interaction) => [ctx.name, prefixOf(ctx.name)].includes(id) && check(ctx);
    return this.#wait(COMPONENT, wanted, options);
  }

  /** Connect and handle events until you call `close`. */
  async start(): Promise<void> {
    if (this.#running) throw new Error("The bot is already running");
    const running = new AbortController();
    this.#running = running;
    try {
      await this.#prepare(running.signal);
      await listen(this.http, this.#options.shard, running.signal, (event) => this.#dispatch(event));
    } finally {
      this.#running = undefined;
    }
  }

  /** Disconnect, so that `start` returns. */
  close(): void {
    this.#running?.abort();
  }

  async #prepare(signal: AbortSignal): Promise<void> {
    for (let delay = 1; !signal.aborted; delay = Math.min(delay * 2, MAX_DELAY)) {
      try {
        return await this.#sendCommands();
      } catch (error) {
        const temporary = error instanceof ConnectionError
          || (error instanceof ApiError && (error.status >= 500 || error.status === TOO_MANY_REQUESTS));
        if (!temporary) throw error;
        console.warn(`Could not start: ${error.message}`);
      }
      await timing.sleep(delay, signal);
    }
  }

  async #sendCommands(): Promise<void> {
    const { app, shard, testServer } = this.#options;
    if (!this.#commands.length || (shard && shard[0] !== 0)) return;
    await this.commands.replace(app ?? (await this.me()).id, this.#commands, { server: testServer });
  }

  #handle(kind: string, name: string, handler: InteractionHandler): this {
    const key = `${kind} ${name}`;
    if (this.#handlers.has(key)) throw new Error(`The ${key} already has a handler`);
    this.#handlers.set(key, handler);
    return this;
  }

  #wait<T>(key: string, check: (content: T) => unknown, { timeout }: WaitOptions): Promise<T> {
    return new Promise((resolve, reject) => {
      const settle = <V>(finish: (value: V) => void) => (value: V) => {
        clearTimeout(timer);
        this.#waiters.delete(waiter);
        finish(value);
      };
      const waiter: Waiter = { key, check, resolve: settle(resolve), reject: settle(reject) };
      const timer = timeout === undefined ? undefined : setTimeout(
        () => waiter.reject(new DOMException(`Nothing came within ${timeout} seconds`, "TimeoutError")), timeout * 1000,
      );
      this.#waiters.add(waiter);
    });
  }

  #wake(key: string, content: unknown): boolean {
    let woken = false;
    for (const waiter of [...this.#waiters]) {
      if (waiter.key !== key) continue;
      try {
        if (!waiter.check(content)) continue;
        waiter.resolve(content);
        woken = true;
      } catch (error) {
        waiter.reject(error);
      }
    }
    return woken;
  }

  async #run(handler: () => unknown): Promise<void> {
    try {
      await handler();
    } catch (error) {
      console.error("A handler failed:", error);
    }
  }

  #dispatch({ t: kind, d: data }: GatewayEvent): void {
    let before: unknown;
    try {
      before = this.cache.update(kind as EventName, data as never);
    } catch (error) {
      console.error(`Could not update the cache for ${kind}:`, error);
    }
    const isMessage = kind === "MESSAGE_CREATE" || kind === "MESSAGE_UPDATE";
    const content = isMessage ? this.messages.wrap(data as Message) : data;
    this.#wake(kind, content);
    for (const handler of this.#events.get(kind) ?? []) void this.#run(() => handler(content, before));
    if (kind === "INTERACTION") this.#interact(data as EventContents["INTERACTION"]);
  }

  #interact(data: EventContents["INTERACTION"]): void {
    const ctx = new Interaction(this, data);
    const kind = ["button", "menu", "form", "suggest"].includes(data.kind) ? data.kind : "command";
    if (["button", "menu", "form"].includes(kind) && this.#wake(COMPONENT, ctx)) return;
    const handler = this.#handlers.get(`${kind} ${ctx.name}`) ?? this.#handlers.get(`${kind} ${prefixOf(ctx.name)}`);
    if (handler) void this.#run(() => handler(ctx));
    else console.warn(`No handler for ${kind} ${ctx.name}`);
  }
}

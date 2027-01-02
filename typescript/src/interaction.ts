import type { InteractionsAnswerBody, InteractionsEditBody } from "./generated/api.ts";
import type { EventContents } from "./generated/events.ts";
import type { Form, Message, User } from "./generated/types.ts";
import type { Bot } from "./bot.ts";
import { type LiveMessage, withContent } from "./messages.ts";

/** Someone using a command, button, menu or form. Answer within five seconds, or call `wait` first. */
export class Interaction {
  readonly #bot: Bot;
  /** Everything Matador sent. */
  readonly data: EventContents["INTERACTION"];
  /** The name of the command, or the id of the button, menu or form. */
  readonly name: string;
  /** What someone filled in for a command or form. */
  readonly options: Record<string, unknown>;
  /** What someone picked in a menu. */
  readonly values: string[];
  /** The message that the button or menu is on, or that the command was picked from. */
  readonly message: LiveMessage | undefined;

  constructor(bot: Bot, data: EventContents["INTERACTION"]) {
    this.#bot = bot;
    this.data = data;
    this.name = data.name ?? "";
    this.options = data.options ?? {};
    this.values = data.values ?? [];
    this.message = data.message ? bot.messages.wrap(data.message) : undefined;
  }

  get kind(): EventContents["INTERACTION"]["kind"] {
    return this.data.kind;
  }

  /** Who did it. */
  get user(): User {
    return this.data.user;
  }

  /** The person whose menu the command was picked from. */
  get target(): User | undefined {
    return this.data.target ?? undefined;
  }

  get channelId(): string {
    return this.data.channel_id;
  }

  get serverId(): string | undefined {
    return this.data.server_id ?? undefined;
  }

  /** For a `suggest` handler, the name of the option that someone is typing. */
  get typing(): string | undefined {
    return this.data.typing ?? undefined;
  }

  /** The part after the colon in an id: `yes` for a button with the id `vote:yes`. */
  get argument(): string {
    return this.name.includes(":") ? this.name.slice(this.name.indexOf(":") + 1) : "";
  }

  /** Send an answer with exactly these fields. The methods below are easier. */
  answer(fields: InteractionsAnswerBody): Promise<Message | null> {
    return this.#bot.interactions.answer(this.data.id, this.data.token, fields);
  }

  /** Answer with a message. Use `private: true` to show it only to this person. */
  reply(content: string | InteractionsAnswerBody, fields?: InteractionsAnswerBody): Promise<Message | null> {
    return this.answer(withContent(content, fields));
  }

  /** Say that you are working on it. Give the real answer with `edit` within fifteen minutes. */
  wait(fields?: InteractionsAnswerBody): Promise<Message | null> {
    return this.answer({ ...fields, wait: true });
  }

  /** Change the message that the button is on, instead of sending a new one. */
  update(content: string | InteractionsAnswerBody, fields?: InteractionsAnswerBody): Promise<Message | null> {
    return this.answer({ ...withContent(content, fields), update: true });
  }

  /** Open a form. Handle what people fill in with `bot.form`. */
  showForm(form: Form): Promise<Message | null> {
    return this.answer({ form });
  }

  /** Offer choices while someone types an option. Use this in a `bot.suggest` handler. */
  suggest(choices: string[]): Promise<Message | null> {
    return this.answer({ choices });
  }

  /** Change your answer, or give the real one after `wait`. */
  edit(content: string | InteractionsEditBody, fields?: InteractionsEditBody): Promise<Message> {
    return this.#bot.interactions.edit(this.data.id, this.data.token, withContent(content, fields));
  }

  /** Take your answer back. */
  delete(): Promise<void> {
    return this.#bot.interactions.delete(this.data.id, this.data.token);
  }
}

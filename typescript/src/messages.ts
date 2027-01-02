import {
  Files, Messages, type MessagesEditBody, type MessagesListQuery, type MessagesSendBody,
} from "./generated/api.ts";
import type { Message } from "./generated/types.ts";

export interface Upload {
  name: string;
  data: Uint8Array;
}

/** What you can send. `files` takes files to upload, or the ids of files that you uploaded before. */
export type MessageFields = Omit<MessagesSendBody, "files"> & { files?: (Upload | string)[] };

/** Put text and fields together. */
export function withContent<T extends { content?: string }>(content: string | T, fields?: T): T {
  return typeof content === "string" ? { content, ...fields } as T : { ...content, ...fields };
}

export interface LiveMessage extends Message {}

/** A message as Matador sent it, with methods to act on it. */
export class LiveMessage {
  readonly #messages: LiveMessages;

  constructor(messages: LiveMessages, data: Message) {
    this.#messages = messages;
    Object.assign(this, data);
  }

  /** Answer this message. */
  reply(content: string | MessageFields, fields?: MessageFields): Promise<LiveMessage> {
    return this.#messages.send(this.channel_id, { reply_to: this.id, ...withContent(content, fields) });
  }

  /** Change this message, if it is your own. */
  edit(content: string | MessagesEditBody, fields?: MessagesEditBody): Promise<LiveMessage> {
    return this.#messages.edit(this.channel_id, this.id, content, fields);
  }

  delete(): Promise<void> {
    return this.#messages.delete(this.channel_id, this.id);
  }

  /** Add a reaction, such as `👍`. */
  react(emoji: string): Promise<void> {
    return this.#messages.react(this.channel_id, this.id, emoji);
  }

  unreact(emoji: string): Promise<void> {
    return this.#messages.unreact(this.channel_id, this.id, emoji);
  }
}

export class LiveMessages extends Messages {
  wrap(data: Message): LiveMessage {
    return new LiveMessage(this, data);
  }

  /** List messages, optionally `before`, `after` or `around` the message with that id. */
  override async list(channelId: string, query?: MessagesListQuery): Promise<LiveMessage[]> {
    return ((await super.list(channelId, query)) ?? []).map((message) => this.wrap(message));
  }

  /** Send a message, as text or with fields such as `cards` and `buttons`. */
  override async send(channelId: string, content: string | MessageFields, fields?: MessageFields): Promise<LiveMessage> {
    const { files, ...body } = withContent(content, fields);
    if (!files?.length) return this.wrap(await super.send(channelId, body));
    const uploads = new Files(this.http);
    const ids: string[] = [];
    for (const file of files) {
      if (typeof file === "string") ids.push(file);
      else ids.push((await uploads.upload(channelId, file.data, { name: file.name })).id as string);
    }
    return this.wrap(await super.send(channelId, { ...body, files: ids }));
  }

  /** Change a message. Fields that you leave out stay as they are. */
  override async edit(
    channelId: string, messageId: string, content: string | MessagesEditBody, fields?: MessagesEditBody,
  ): Promise<LiveMessage> {
    return this.wrap(await super.edit(channelId, messageId, withContent(content, fields)));
  }
}

// Made by generator/typescript.py. Do not change this file by hand.

import type { Channel, Dm, Me, Member, Message, Server, User, VoiceState } from "./types.ts";

export interface EventContents {
  MESSAGE_CREATE: Message;
  MESSAGE_UPDATE: Message;
  MESSAGE_DELETE: {
    channel_id: string;
    id: string;
  };
  /** A bot did not get this in a test. */
  MESSAGE_PURGE: {
    channel_id?: string;
    ids?: string[];
  };
  REACTION_ADD: {
    channel_id: string;
    message_id: string;
    user_id: string;
    emoji: string;
  };
  REACTION_REMOVE: {
    channel_id: string;
    message_id: string;
    user_id: string;
    emoji: string;
  };
  VOTE: {
    channel_id: string;
    message_id: string;
    user_id: string;
    /** The positions of all the choices someone has now. */
    choices: number[];
  };
  TYPING_START: {
    channel_id: string;
    user_id: string;
  };
  SERVER_CREATE: Server;
  SERVER_UPDATE: Server;
  SERVER_DELETE: {
    id: string;
  };
  CHANNEL_CREATE: Channel;
  CHANNEL_DELETE: {
    id: string;
    server_id: string;
  };
  MEMBER_JOIN: {
    server_id: string;
    member: Member;
  };
  MEMBER_UPDATE: {
    server_id: string;
    member: Member;
  };
  MEMBER_LEAVE: {
    server_id: string;
    user_id: string;
  };
  USER_UPDATE: User;
  PRESENCE_UPDATE: {
    user_id: string;
    presence: "online" | "idle" | "dnd" | "offline";
  };
  /** A bot did not get this in a test. */
  RELATION_UPDATE: {
    user?: User;
    /** Such as friend or outgoing. */
    tie?: string;
    presence?: "online" | "idle" | "dnd" | "offline";
  };
  /** A bot did not get this in a test. */
  RELATION_REMOVE: {
    user_id?: string;
  };
  DM_CREATE: Dm;
  DM_DELETE: {
    id: string;
  };
  RECEIPT: {
    channel_id: string;
    user_id: string;
    /** How far someone has read. */
    message_id: string;
  };
  VOICE: VoiceState;
  VOICE_END: {
    channel_id: string;
    user_id: string;
  };
  VOICE_MOVE: {
    /** The call to join instead, or null if you were disconnected. */
    channel_id: string | null;
  };
  RING: {
    channel_id: string;
    /** Who is calling. */
    user_id: string;
  };
  RING_END: {
    channel_id: string;
  };
  READY: {
    me: Me;
    servers: Server[];
    dms: Dm[];
    relations: {
      user?: User;
      /** Such as friend or outgoing. */
      tie?: string;
      presence?: "online" | "idle" | "dnd" | "offline";
    }[];
    notify: {
      /** A server or channel. */
      place_id?: string;
      /** Type not known. Null when it was reset. */
      level?: unknown;
      /** Type not known. */
      until?: unknown;
    }[];
    /** It was empty in the test, so this type is a guess. */
    voice: VoiceState[];
  };
  ME_UPDATE: Me;
  THREAD_JOIN: {
    /** Of the thread. */
    id: string;
    joined: boolean;
  };
  READ: {
    channel_id: string;
    message_id: string;
  };
  NOTIFY_UPDATE: {
    /** A server or channel. */
    place_id: string;
    /** Type not known. Null when it was reset. */
    level: unknown;
    /** Type not known. */
    until: unknown;
  };
  /** This was never seen in a test. */
  SEEN: unknown;
  /** This was never seen in a test. */
  POST_NEW: unknown;
  /** A bot did not get this in a test. */
  POST_CHANGE: {
    id?: string;
    /** A post id. */
    root?: string;
    /** Type not known. */
    gone?: unknown;
  };
  /** This was never seen in a test. */
  ACTIVITY: unknown;
  INTERACTION: {
    id: string;
    token: string;
    app_id: string;
    kind: "command" | "button" | "menu" | "form" | "suggest";
    name: string;
    options?: Record<string, unknown>;
    typing?: string;
    values?: string[];
    user: User;
    /** Type not known. */
    permissions: unknown;
    server_id?: string;
    channel_id: string;
    message: Message | null;
    target: User | null;
  };
  /** A bot did not get this in a test. */
  PRIVATE: Message;
}

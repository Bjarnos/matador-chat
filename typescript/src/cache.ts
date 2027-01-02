import type { EventContents } from "./generated/events.ts";
import { Permissions } from "./generated/permissions.ts";
import type { Channel, Dm, Me, Member, Role, Server, User, VoiceState } from "./generated/types.ts";

export type Relation = EventContents["RELATION_UPDATE"];
export type NotifySetting = EventContents["NOTIFY_UPDATE"];

/** What the cache had before an event, for the events that replace or remove something. */
export interface Replaced {
  SERVER_UPDATE: Server;
  SERVER_DELETE: Server;
  CHANNEL_CREATE: Channel;
  CHANNEL_DELETE: Channel;
  MEMBER_UPDATE: Member;
  MEMBER_LEAVE: Member;
  USER_UPDATE: User;
  ME_UPDATE: Me;
  VOICE: VoiceState;
  VOICE_END: VoiceState;
}

type Appliers = { [E in keyof EventContents]?: (data: EventContents[E]) => unknown };

const ALL = Object.values(Permissions).reduce((all: bigint, permission) => all | permission, 0n);

// Matador sends channel changes to everyone, with these fields empty instead of right for this account.
const PERSONAL_FIELDS = ["joined", "last_read", "pings"] as const;

function keepPersonal(channel: Channel, old: Channel | undefined): Channel {
  const kept = PERSONAL_FIELDS.filter((field) => old && field in old).map((field) => [field, old?.[field]]);
  return { ...channel, ...Object.fromEntries(kept) };
}

// Replace the item with the same key, or add it at the end.
function put<T>(items: T[], item: T, key: (item: T) => unknown): void {
  const index = items.findIndex((other) => key(other) === key(item));
  if (index < 0) items.push(item);
  else items[index] = item;
}

function remove<T>(items: T[] | undefined, isGone: (item: T) => boolean): void {
  const index = items?.findIndex(isGone) ?? -1;
  if (index >= 0) items?.splice(index, 1);
}

function take<K, V>(map: Map<K, V> | undefined, key: K): V | undefined {
  const value = map?.get(key);
  map?.delete(key);
  return value;
}

function byId<T>(items: T[] | null | undefined, key: (item: T) => string): Map<string, T> {
  return new Map((items ?? []).map((item) => [key(item), item]));
}

/**
 * What the bot can see, kept up to date by live events. It is empty until `READY`.
 *
 * Everything is as Matador sends it. Do not change it. With `shard`, this only has the servers of this shard.
 * A bot only sees other members if **Server members** is on in the developer portal.
 */
export class Cache {
  /** The user of the bot. */
  me: Me | undefined;
  /** The servers by id, each with its `channels`, `roles`, `members`, `emoji` and `events`. */
  servers = new Map<string, Server>();
  /** The direct messages and group chats by id. */
  dms = new Map<string, Dm>();
  /** Friends and friend requests by the id of the person. */
  relations = new Map<string, Relation>();
  /** The notification settings by the id of the server or channel. */
  notify = new Map<string, NotifySetting>();
  /** Who is in a call, by the id of the person. */
  voice = new Map<string, VoiceState>();
  readonly #channels = new Map<string, Channel>();
  readonly #homes = new Map<string, string>();
  readonly #members = new Map<string, Map<string, Member>>();
  readonly #roles = new Map<string, Map<string, Role>>();

  server(id: string): Server | undefined {
    return this.servers.get(id);
  }

  /** Get a channel or thread of any server, or a direct message. */
  channel(id: string): Channel | Dm | undefined {
    return this.#channels.get(id) ?? this.dms.get(id);
  }

  role(serverId: string, roleId: string): Role | undefined {
    return this.#roles.get(serverId)?.get(roleId);
  }

  member(serverId: string, userId: string): Member | undefined {
    return this.#members.get(serverId)?.get(userId);
  }

  /** Get the id of the server that a channel or thread is in. A direct message has none. */
  serverOf(channelId: string): string | undefined {
    return this.#homes.get(channelId);
  }

  /** List the ids of a channel of a server and everything it is in, such as a thread, its channel and its category. */
  family(channelId: string): string[] {
    const found: string[] = [];
    let channel = this.#channels.get(channelId);
    while (channel && !found.includes(channel.id)) {
      found.push(channel.id);
      channel = channel.parent_id ? this.#channels.get(channel.parent_id) : undefined;
    }
    return found;
  }

  isOwner(serverId: string, userId: string): boolean {
    return this.servers.get(serverId)?.owner_id === userId;
  }

  /**
   * Get the permissions that someone's roles give them in a server.
   *
   * The owner and administrators have all of them, and people the bot does not know have none.
   * This does not look at the overwrites of channels.
   */
  permissions(serverId: string, userId: string): bigint {
    if (this.isOwner(serverId, userId)) return ALL;
    const member = this.member(serverId, userId);
    let held = 0n;
    if (member) {
      // The role that everyone has shares its id with the server.
      for (const id of [serverId, ...(member.roles ?? [])]) held |= BigInt(this.role(serverId, id)?.permissions || 0);
    }
    return held & Permissions.ADMINISTRATOR ? held | ALL : held;
  }

  /** Get the part of the `needed` permissions that someone does not have. */
  missing(serverId: string, userId: string, needed: bigint): bigint {
    const held = this.permissions(serverId, userId);
    return held & Permissions.ADMINISTRATOR ? 0n : needed & ~held;
  }

  /** Whether someone has all the `needed` permissions. */
  allowed(serverId: string, userId: string, needed: bigint): boolean {
    return !this.missing(serverId, userId, needed);
  }

  /** Get the position of someone's highest role, to compare with others. The owner is above everyone. */
  rank(serverId: string, userId: string): number {
    if (this.isOwner(serverId, userId)) return Infinity;
    const roles = this.member(serverId, userId)?.roles ?? [];
    return roles.reduce((highest, id) => Math.max(highest, this.role(serverId, id)?.position ?? highest), 0);
  }

  /** Take in a live event and return what it replaced or removed. The bot does this before it calls your handlers. */
  update<E extends keyof EventContents>(event: E, data: EventContents[E]): unknown {
    return Object.hasOwn(this.#appliers, event) ? this.#appliers[event]?.(data) : undefined;
  }

  #forget(serverId: string): void {
    for (const { id } of this.servers.get(serverId)?.channels ?? []) {
      this.#channels.delete(id);
      this.#homes.delete(id);
    }
    this.#members.delete(serverId);
    this.#roles.delete(serverId);
  }

  #setServer(server: Server): void {
    this.#forget(server.id);
    this.servers.set(server.id, server);
    server.channels ??= [];
    server.roles ??= [];
    server.members ??= [];
    for (const channel of server.channels) {
      this.#channels.set(channel.id, channel);
      this.#homes.set(channel.id, server.id);
    }
    this.#roles.set(server.id, byId(server.roles, (role) => role.id));
    this.#members.set(server.id, byId(server.members, (member) => member.user.id));
  }

  #endCalls(isOver: (state: VoiceState) => boolean): void {
    this.voice = new Map([...this.voice].filter(([, state]) => !isOver(state)));
  }

  #setMember({ server_id, member }: EventContents["MEMBER_UPDATE"]): Member | undefined {
    const server = this.servers.get(server_id);
    if (!server) return undefined;
    const old = this.member(server_id, member.user.id);
    put(server.members, member, (other) => other.user.id);
    this.#members.get(server_id)?.set(member.user.id, member);
    return old;
  }

  readonly #appliers: Appliers = {
    READY: (data) => {
      this.me = data.me;
      for (const index of [this.#channels, this.#homes, this.#members, this.#roles]) index.clear();
      this.servers = new Map();
      for (const server of data.servers ?? []) this.#setServer(server);
      this.dms = byId(data.dms, (dm) => dm.id);
      this.relations = byId(data.relations as Relation[], (relation) => relation.user?.id ?? "");
      this.notify = byId(data.notify as NotifySetting[], (setting) => setting.place_id);
      this.voice = byId(data.voice, (state) => state.user_id);
    },

    ME_UPDATE: (data) => {
      const old = this.me;
      this.me = data;
      return old;
    },

    USER_UPDATE: (data) => {
      let old: User | undefined;
      for (const members of this.#members.values()) {
        const member = members.get(data.id);
        if (member) [old, member.user] = [member.user, data];
      }
      const relation = this.relations.get(data.id);
      if (relation) [old, relation.user] = [relation.user, data];
      for (const { users = [] } of this.dms.values()) {
        const index = users.findIndex((user) => user.id === data.id);
        if (index >= 0) [old, users[index]] = [users[index], data];
      }
      return old;
    },

    PRESENCE_UPDATE: (data) => {
      for (const members of this.#members.values()) {
        const member = members.get(data.user_id);
        if (member) member.presence = data.presence;
      }
      const relation = this.relations.get(data.user_id);
      if (relation) relation.presence = data.presence;
    },

    VOICE: (data) => {
      const old = this.voice.get(data.user_id);
      this.voice.set(data.user_id, data);
      return old;
    },

    VOICE_END: (data) => {
      // When someone moves, the end of the old call can come after the start of the new one.
      if (this.voice.get(data.user_id)?.channel_id === data.channel_id) return take(this.voice, data.user_id);
    },

    RELATION_UPDATE: (data) => {
      if (data.user) this.relations.set(data.user.id, data);
    },

    RELATION_REMOVE: (data) => {
      if (data.user_id) this.relations.delete(data.user_id);
    },

    NOTIFY_UPDATE: (data) => {
      if (data.level === null) this.notify.delete(data.place_id);
      else this.notify.set(data.place_id, data);
    },

    THREAD_JOIN: (data) => {
      const thread = this.#channels.get(data.id);
      if (thread) thread.joined = data.joined;
    },

    READ: (data) => {
      const channel = this.channel(data.channel_id);
      if (channel) channel.last_read = data.message_id;
    },

    RECEIPT: ({ channel_id, user_id, message_id }) => {
      const dm = this.dms.get(channel_id);
      if (dm) put(dm.seen ??= [], { user_id, message_id }, (receipt) => receipt.user_id);
    },

    SERVER_CREATE: (data) => this.#setServer(data),

    SERVER_UPDATE: (data) => {
      const old = this.servers.get(data.id);
      const server = { ...old, ...data };
      // Matador leaves the members empty here and sends changes to them separately.
      server.members = data.members?.length ? data.members : old?.members ?? [];
      server.channels = (server.channels ?? []).map((channel) => keepPersonal(channel, this.#channels.get(channel.id)));
      this.#setServer(server);
      return old;
    },

    SERVER_DELETE: ({ id }) => {
      this.#endCalls((state) => this.serverOf(state.channel_id) === id);
      this.#forget(id);
      return take(this.servers, id);
    },

    CHANNEL_CREATE: (data) => {
      const server = this.servers.get(data.server_id);
      if (!server) return undefined;
      const old = this.#channels.get(data.id);
      const channel = old ? keepPersonal(data, old) : data;
      put(server.channels, channel, (other) => other.id);
      this.#channels.set(data.id, channel);
      this.#homes.set(data.id, server.id);
      return old;
    },

    CHANNEL_DELETE: ({ id, server_id }) => {
      remove(this.servers.get(server_id)?.channels, (channel) => channel.id === id);
      this.#endCalls((state) => state.channel_id === id);
      this.#homes.delete(id);
      return take(this.#channels, id);
    },

    MEMBER_JOIN: (data) => this.#setMember(data),
    MEMBER_UPDATE: (data) => this.#setMember(data),

    MEMBER_LEAVE: ({ server_id, user_id }) => {
      remove(this.servers.get(server_id)?.members, (member) => member.user.id === user_id);
      this.#endCalls((state) => state.user_id === user_id && this.serverOf(state.channel_id) === server_id);
      return take(this.#members.get(server_id), user_id);
    },

    DM_CREATE: (data) => void this.dms.set(data.id, data),
    DM_DELETE: (data) => void this.dms.delete(data.id),
  };
}

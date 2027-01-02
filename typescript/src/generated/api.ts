// Made by generator/typescript.py. Do not change this file by hand.

import type { Http } from "../http.ts";
import type { Activity, AppCard, AuditEntry, Ban, Button, CardInput, Channel, Command, CommandOptionInput, Dm, File, Filters, Form, Happened, HomePost, Hook, Invite, InviteInfo, Listing, Me, Menu, Message, Report, Spotted, Suggested, User, VoiceState } from "./types.ts";

class Group {
  protected readonly http: Http;

  constructor(http: Http) {
    this.http = http;
  }
}

export type AccountEditMeBody = {
  name?: string;
  bio?: string;
  avatar?: string;
  status?: string;
  presence?: "online" | "idle" | "dnd" | "offline";
  banner?: string;
  /** One emoji. */
  mood?: string;
  status_until?: number;
  presence_until?: number;
  /** Two colours. */
  theme?: string;
  deco?: string;
  effect?: string;
  frame?: string;
  activity?: Activity;
  tag?: string;
};

export type AccountSetNotificationsBody = {
  level?: "all" | "mentions" | "none";
  /** Type not known. */
  until?: unknown;
};

export class Account extends Group {
  /** Edit your own profile */
  editMe(body: AccountEditMeBody): Promise<Me> {
    return this.http.request("PATCH", "/me", [], { body });
  }

  /** Get your own profile */
  me(): Promise<Me> {
    return this.http.request("GET", "/me", []);
  }

  /** Reset the notifications of a channel or server */
  resetNotifications(placeId: string): Promise<void> {
    return this.http.request("DELETE", "/notify/{}", [placeId]);
  }

  /** Set the notifications of a channel or server */
  setNotifications(placeId: string, body: AccountSetNotificationsBody): Promise<void> {
    return this.http.request("PUT", "/notify/{}", [placeId], { body });
  }
}

export type ChannelsCreateBody = {
  name?: string;
  kind?: "text" | "voice" | "category" | "announcement" | "forum" | "stage";
  parent_id?: string | null;
  /** Type not known. */
  only?: unknown;
};

export type ChannelsEditBody = {
  name?: string;
  topic?: string;
  /** Seconds. */
  slowmode?: number;
  seats?: number;
};

export type ChannelsFollowBody = {
  /** A channel id. */
  target?: string;
};

export type ChannelsMarkReadBody = {
  message_id?: string;
};

export type ChannelsReorderBody = {
  id?: string;
  parent_id?: string | null;
}[];

export type ChannelsSetOverwriteBody = {
  /** A user or role id. */
  target: string;
  /** True for a member, false for a role. */
  member: boolean;
  /** A number. */
  allow: string | bigint;
  /** A number. */
  deny: string | bigint;
};

export class Channels extends Group {
  /** List the commands people can use in a channel */
  commands(channelId: string): Promise<{
    bot?: User;
    commands?: Command[];
  }[]> {
    return this.http.request("GET", "/channels/{}/commands", [channelId]);
  }

  /** Create a channel */
  create(serverId: string, body: ChannelsCreateBody): Promise<Channel> {
    return this.http.request("POST", "/servers/{}/channels", [serverId], { body });
  }

  /** Delete a channel */
  delete(channelId: string): Promise<void> {
    return this.http.request("DELETE", "/channels/{}", [channelId]);
  }

  /** Remove the overwrite of a member or role */
  deleteOverwrite(channelId: string, target: string): Promise<void> {
    return this.http.request("DELETE", "/channels/{}/overwrites/{}", [channelId, target]);
  }

  /** Edit a channel */
  edit(channelId: string, body: ChannelsEditBody): Promise<void> {
    return this.http.request("PATCH", "/channels/{}", [channelId], { body });
  }

  /** Follow an announcement channel */
  follow(channelId: string, body: ChannelsFollowBody): Promise<void> {
    return this.http.request("POST", "/channels/{}/follow", [channelId], { body });
  }

  /** Mark a channel as read */
  markRead(channelId: string, body: ChannelsMarkReadBody): Promise<void> {
    return this.http.request("PUT", "/channels/{}/read", [channelId], { body });
  }

  /** Mark a channel as unread from a message */
  markUnread(channelId: string, messageId: string): Promise<void> {
    return this.http.request("PUT", "/channels/{}/unread/{}", [channelId, messageId]);
  }

  /** Pin a message */
  pin(channelId: string, messageId: string): Promise<void> {
    return this.http.request("PUT", "/channels/{}/pins/{}", [channelId, messageId]);
  }

  /** List pinned messages */
  pins(channelId: string): Promise<Message[]> {
    return this.http.request("GET", "/channels/{}/pins", [channelId]);
  }

  /** Reorder the channels */
  reorder(serverId: string, body: ChannelsReorderBody): Promise<void> {
    return this.http.request("PUT", "/servers/{}/channels", [serverId], { body });
  }

  /** Set what a member or role may do in a channel */
  setOverwrite(channelId: string, target: string, body: ChannelsSetOverwriteBody): Promise<void> {
    return this.http.request("PUT", "/channels/{}/overwrites/{}", [channelId, target], { body });
  }

  /** Show that you are typing */
  typing(channelId: string): Promise<void> {
    return this.http.request("POST", "/channels/{}/typing", [channelId]);
  }

  /** Unpin a message */
  unpin(channelId: string, messageId: string): Promise<void> {
    return this.http.request("DELETE", "/channels/{}/pins/{}", [channelId, messageId]);
  }
}

export type CommandsCreateBody = {
  name?: string;
  about?: string;
  kind?: "chat" | "message" | "person";
  options?: CommandOptionInput[];
  /** Permissions, a number. */
  needs?: string | bigint;
  /** To add it to one server only. */
  server_id?: string;
};

export type CommandsReplaceBody = {
  name?: string;
  about?: string;
  kind?: "chat" | "message" | "person";
  options?: CommandOptionInput[];
  /** Permissions, a number. */
  needs?: string | bigint;
}[];

export type CommandsReplaceQuery = {
  server?: string;
};

export class Commands extends Group {
  /** Add a command */
  create(appId: string, body: CommandsCreateBody): Promise<Command> {
    return this.http.request("POST", "/apps/{}/commands", [appId], { body });
  }

  /** Delete a command */
  delete(appId: string, commandId: string): Promise<void> {
    return this.http.request("DELETE", "/apps/{}/commands/{}", [appId, commandId]);
  }

  /** List the commands of an app */
  list(appId: string): Promise<Command[]> {
    return this.http.request("GET", "/apps/{}/commands", [appId]);
  }

  /** Replace all commands */
  replace(appId: string, body: CommandsReplaceBody, query?: CommandsReplaceQuery): Promise<Command[]> {
    return this.http.request("PUT", "/apps/{}/commands", [appId], { body, query });
  }
}

export type DmsEditBody = {
  /** Type not known. */
  name?: unknown;
};

export type DmsOpenBody = {
  users?: string[];
};

export class Dms extends Group {
  /** Add someone to a group chat */
  addPerson(dmId: string, userId: string): Promise<void> {
    return this.http.request("PUT", "/dms/{}/users/{}", [dmId, userId]);
  }

  /** Edit a group chat */
  edit(dmId: string, body: DmsEditBody): Promise<void> {
    return this.http.request("PATCH", "/dms/{}", [dmId], { body });
  }

  /** Leave a conversation */
  leave(dmId: string): Promise<void> {
    return this.http.request("DELETE", "/dms/{}", [dmId]);
  }

  /** Open a direct message or group chat */
  open(body: DmsOpenBody): Promise<Dm> {
    return this.http.request("POST", "/dms", [], { body });
  }

  /** Remove someone from a group chat */
  removePerson(dmId: string, userId: string): Promise<unknown> {
    return this.http.request("DELETE", "/dms/{}/users/{}", [dmId, userId]);
  }
}

export type EventsCreateBody = {
  name?: string;
  about?: string;
  place?: string;
  channel_id?: string | null;
  starts?: number;
  /** Starts and ends in seconds since 1970. */
  ends?: number;
};

export type EventsEditBody = {
  name?: string;
  about?: string;
  place?: string;
  channel_id?: string | null;
  starts?: number;
  /** Starts and ends in seconds since 1970. */
  ends?: number;
};

export class Events extends Group {
  /** Plan an event */
  create(serverId: string, body: EventsCreateBody): Promise<void> {
    return this.http.request("POST", "/servers/{}/events", [serverId], { body });
  }

  /** Delete an event */
  delete(serverId: string, eventId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/events/{}", [serverId, eventId]);
  }

  /** Edit an event */
  edit(serverId: string, eventId: string, body: EventsEditBody): Promise<void> {
    return this.http.request("PUT", "/servers/{}/events/{}", [serverId, eventId], { body });
  }

  /** Say that you are going to an event */
  going(serverId: string, eventId: string): Promise<void> {
    return this.http.request("PUT", "/servers/{}/events/{}/going", [serverId, eventId]);
  }

  /** Say that you are not going to an event */
  notGoing(serverId: string, eventId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/events/{}/going", [serverId, eventId]);
  }
}

export type FilesUploadQuery = {
  name: string;
};

export class Files extends Group {
  /** Download a file */
  get(fileId: string, name: string): Promise<Uint8Array> {
    return this.http.request("GET", "/files/{}/{}", [fileId, name]);
  }

  /** Download a picture */
  media(name: string): Promise<Uint8Array> {
    return this.http.request("GET", "/media/{}", [name]);
  }

  /** Upload a file */
  upload(channelId: string, data: Uint8Array, query: FilesUploadQuery): Promise<File> {
    return this.http.request("POST", "/channels/{}/files", [channelId], { raw: data, query });
  }

  /** Upload a picture */
  uploadMedia(data: Uint8Array): Promise<string> {
    return this.http.request("POST", "/media", [], { raw: data });
  }
}

export type HooksCreateBody = {
  name?: string;
  channel_id?: string;
};

export type HooksEditBody = {
  name?: string;
  channel_id?: string;
  /** From POST /media. */
  avatar?: string;
};

export type HooksEditMessageBody = {
  content?: string;
  cards?: CardInput[];
};

export type HooksSendBody = {
  content?: string;
  text?: string;
  cards?: CardInput[];
  name?: string;
};

export class Hooks extends Group {
  /** Create a webhook */
  create(serverId: string, body: HooksCreateBody): Promise<{
    hook?: Hook;
    path?: string;
  }> {
    return this.http.request("POST", "/servers/{}/hooks", [serverId], { body });
  }

  /** Delete a webhook */
  delete(hookId: string): Promise<void> {
    return this.http.request("DELETE", "/hooks/{}", [hookId]);
  }

  /** Delete a message of a webhook */
  deleteMessage(hookId: string, key: string, messageId: string): Promise<void> {
    return this.http.request("DELETE", "/webhooks/{}/{}/messages/{}", [hookId, key, messageId]);
  }

  /** Edit a webhook */
  edit(hookId: string, body: HooksEditBody): Promise<Hook> {
    return this.http.request("PATCH", "/hooks/{}", [hookId], { body });
  }

  /** Edit a message of a webhook */
  editMessage(hookId: string, key: string, messageId: string, body: HooksEditMessageBody): Promise<Message> {
    return this.http.request("PATCH", "/webhooks/{}/{}/messages/{}", [hookId, key, messageId], { body });
  }

  /** List webhooks */
  list(serverId: string): Promise<Hook[]> {
    return this.http.request("GET", "/servers/{}/hooks", [serverId]);
  }

  /** Replace the key of a webhook */
  newKey(hookId: string): Promise<{
    hook?: Hook;
    path?: string;
  }> {
    return this.http.request("POST", "/hooks/{}/key", [hookId]);
  }

  /** Post through a webhook */
  send(hookId: string, key: string, body: HooksSendBody): Promise<Message> {
    return this.http.request("POST", "/webhooks/{}/{}", [hookId, key], { body });
  }
}

export type InteractionsAnswerBody = {
  content?: string;
  cards?: CardInput[];
  buttons?: Button[];
  menus?: Menu[];
  private?: boolean;
  wait?: boolean;
  update?: boolean;
  form?: Form;
  choices?: string[];
};

export type InteractionsEditBody = {
  content?: string;
  cards?: CardInput[];
  buttons?: Button[];
  menus?: Menu[];
};

export class Interactions extends Group {
  /** Answer an interaction */
  answer(interactionId: string, token: string, body: InteractionsAnswerBody): Promise<Message | null> {
    return this.http.request("POST", "/interactions/{}/{}", [interactionId, token], { body });
  }

  /** Delete an answer */
  delete(interactionId: string, token: string): Promise<void> {
    return this.http.request("DELETE", "/interactions/{}/{}", [interactionId, token]);
  }

  /** Edit an answer */
  edit(interactionId: string, token: string, body: InteractionsEditBody): Promise<Message> {
    return this.http.request("PATCH", "/interactions/{}/{}", [interactionId, token], { body });
  }
}

export type InvitesCreateBody = Record<string, unknown>;

export class Invites extends Group {
  /** Create an invite */
  create(serverId: string, body?: InvitesCreateBody): Promise<Invite> {
    return this.http.request("POST", "/servers/{}/invites", [serverId], { body });
  }

  /** Delete an invite */
  delete(code: string): Promise<void> {
    return this.http.request("DELETE", "/invites/{}", [code]);
  }

  /** Get an invite */
  get(code: string): Promise<Invite> {
    return this.http.request("GET", "/invites/{}", [code]);
  }

  /** List invites */
  list(serverId: string): Promise<InviteInfo[]> {
    return this.http.request("GET", "/servers/{}/invites", [serverId]);
  }
}

export type MembersAddBody = {
  access_token?: string;
};

export type MembersBanBody = {
  reason?: string;
  /** Removes their messages. */
  hours?: number;
};

export type MembersEditBody = {
  /** Empty removes it. */
  nick?: string;
  /** Minutes of time out, 0 ends it. */
  quiet?: number;
};

export class Members extends Group {
  /** Add someone to a server */
  add(serverId: string, body: MembersAddBody): Promise<void> {
    return this.http.request("PUT", "/oauth/servers/{}", [serverId], { body });
  }

  /** Give a role */
  addRole(serverId: string, userId: string, roleId: string): Promise<void> {
    return this.http.request("PUT", "/servers/{}/members/{}/roles/{}", [serverId, userId, roleId]);
  }

  /** Ban someone */
  ban(serverId: string, userId: string, body: MembersBanBody): Promise<void> {
    return this.http.request("PUT", "/servers/{}/bans/{}", [serverId, userId], { body });
  }

  /** List bans */
  bans(serverId: string): Promise<Ban[]> {
    return this.http.request("GET", "/servers/{}/bans", [serverId]);
  }

  /** Edit a member */
  edit(serverId: string, userId: string, body: MembersEditBody): Promise<void> {
    return this.http.request("PATCH", "/servers/{}/members/{}", [serverId, userId], { body });
  }

  /** Kick a member */
  kick(serverId: string, userId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/members/{}", [serverId, userId]);
  }

  /** Leave a server */
  leave(serverId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/members/me", [serverId]);
  }

  /** Take a role away */
  removeRole(serverId: string, userId: string, roleId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/members/{}/roles/{}", [serverId, userId, roleId]);
  }

  /** Lift a ban */
  unban(serverId: string, userId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/bans/{}", [serverId, userId]);
  }
}

export type MessagesEditBody = {
  content?: string;
  cards?: CardInput[];
  buttons?: Button[];
  menus?: Menu[];
};

export type MessagesForwardBody = {
  to?: string[];
  note?: string;
};

export type MessagesListQuery = {
  before?: string;
  after?: string;
  around?: string;
};

export type MessagesReportBody = {
  /** Such as Something else. */
  reason?: string;
  /** Details. */
  more?: string;
  /** Empty for the moderators of the server. */
  to?: string;
};

export type MessagesSearchQuery = {
  q?: string;
  channel?: string;
  server?: string;
  before?: string;
};

export type MessagesSendBody = {
  content?: string;
  nonce?: string;
  /** A message id. */
  reply_to?: string;
  files?: string[];
  poll?: {
    question?: string;
    choices?: string[];
    many?: boolean;
    hours?: number;
  };
  cards?: CardInput[];
  buttons?: Button[];
  menus?: Menu[];
};

export type MessagesVoteBody = {
  /** Positions, where 0 is the first choice. */
  choices?: number[];
};

export class Messages extends Group {
  /** Delete a message */
  delete(channelId: string, messageId: string): Promise<void> {
    return this.http.request("DELETE", "/channels/{}/messages/{}", [channelId, messageId]);
  }

  /** Edit a message */
  edit(channelId: string, messageId: string, body: MessagesEditBody): Promise<Message> {
    return this.http.request("PATCH", "/channels/{}/messages/{}", [channelId, messageId], { body });
  }

  /** List earlier versions of a message */
  edits(channelId: string, messageId: string): Promise<{
    content?: string;
    at?: number;
  }[]> {
    return this.http.request("GET", "/channels/{}/messages/{}/edits", [channelId, messageId]);
  }

  /** Forward a message */
  forward(channelId: string, messageId: string, body: MessagesForwardBody): Promise<Message[]> {
    return this.http.request("POST", "/channels/{}/messages/{}/forward", [channelId, messageId], { body });
  }

  /** List messages */
  list(channelId: string, query?: MessagesListQuery): Promise<Message[]> {
    return this.http.request("GET", "/channels/{}/messages", [channelId], { query });
  }

  /** Publish an announcement */
  publish(channelId: string, messageId: string): Promise<void> {
    return this.http.request("POST", "/channels/{}/messages/{}/publish", [channelId, messageId]);
  }

  /** Add a reaction */
  react(channelId: string, messageId: string, emoji: string): Promise<void> {
    return this.http.request("PUT", "/channels/{}/messages/{}/reactions/{}", [channelId, messageId, emoji]);
  }

  /** See who has read a message */
  readers(channelId: string, messageId: string): Promise<{
    on?: boolean;
    read?: User[];
    sent?: User[];
  }> {
    return this.http.request("GET", "/channels/{}/messages/{}/readers", [channelId, messageId]);
  }

  /** Remove the link previews of a message */
  removePreviews(channelId: string, messageId: string): Promise<void> {
    return this.http.request("DELETE", "/channels/{}/messages/{}/previews", [channelId, messageId]);
  }

  /** Report a message */
  report(channelId: string, messageId: string, body: MessagesReportBody): Promise<void> {
    return this.http.request("POST", "/channels/{}/messages/{}/report", [channelId, messageId], { body });
  }

  /** Get whether a message may be reposted */
  repostInfo(channelId: string, messageId: string): Promise<{
    pass?: "everyone" | "ask" | "nobody";
    place?: boolean;
  }> {
    return this.http.request("GET", "/channels/{}/messages/{}/repost", [channelId, messageId]);
  }

  /** Search messages */
  search(query?: MessagesSearchQuery): Promise<{
    message?: Message;
    /** Its name. */
    channel?: string;
    channel_id?: string;
  }[]> {
    return this.http.request("GET", "/search", [], { query });
  }

  /** Send a message */
  send(channelId: string, body: MessagesSendBody): Promise<Message> {
    return this.http.request("POST", "/channels/{}/messages", [channelId], { body });
  }

  /** Remove your reaction */
  unreact(channelId: string, messageId: string, emoji: string): Promise<void> {
    return this.http.request("DELETE", "/channels/{}/messages/{}/reactions/{}", [channelId, messageId, emoji]);
  }

  /** Vote in a poll */
  vote(channelId: string, messageId: string, body: MessagesVoteBody): Promise<void> {
    return this.http.request("PUT", "/channels/{}/messages/{}/votes", [channelId, messageId], { body });
  }
}

export class People extends Group {
  /** Get the public details of a bot */
  botCard(botId: string): Promise<AppCard> {
    return this.http.request("GET", "/bots/{}/card", [botId]);
  }
}

export type PostsActivityQuery = {
  only?: string;
};

export type PostsFeedQuery = {
  view?: string;
  after?: string;
};

export type PostsMarkActivitySeenBody = Record<string, unknown>;

export type PostsStarterFeedQuery = {
  interests?: string;
};

export class Posts extends Group {
  /** List the activity of this account */
  activity(query?: PostsActivityQuery): Promise<Happened[]> {
    return this.http.request("GET", "/activity", [], { query });
  }

  /** Get the feed of posts */
  feed(query?: PostsFeedQuery): Promise<{
    items?: {
      t?: "post" | "servers" | "people";
      /** A HomePost, [Spotted] or [Suggested]. */
      d?: unknown;
    }[];
    /** Send it as after to get more. */
    next?: string | null;
  }> {
    return this.http.request("GET", "/feed", [], { query });
  }

  /** Get a post and its replies */
  get(postId: string): Promise<{
    post?: HomePost;
    replies?: HomePost[];
  }> {
    return this.http.request("GET", "/posts/{}", [postId]);
  }

  /** List who liked a post */
  likes(postId: string): Promise<User[]> {
    return this.http.request("GET", "/posts/{}/likes", [postId]);
  }

  /** Mark the activity as seen */
  markActivitySeen(body?: PostsMarkActivitySeenBody): Promise<void> {
    return this.http.request("PUT", "/activity/seen", [], { body });
  }

  /** Get the feed for new accounts */
  starterFeed(query?: PostsStarterFeedQuery): Promise<{
    servers?: Spotted[];
    people?: Suggested[];
  }> {
    return this.http.request("GET", "/feed/start", [], { query });
  }

  /** Count the unread activity */
  unreadActivity(): Promise<{
    count?: number;
  }> {
    return this.http.request("GET", "/activity/unread", []);
  }
}

export type RolesCreateBody = {
  name?: string;
  /** Such as #fc2673. */
  color?: string | null;
  /** Type not known. */
  icon?: unknown;
  hoist?: boolean;
  /** A number. */
  permissions?: string | bigint;
  mentionable?: boolean;
};

export type RolesEditBody = {
  name?: string;
  /** Such as #fc2673. */
  color?: string | null;
  /** Type not known. */
  icon?: unknown;
  hoist?: boolean;
  /** A number. */
  permissions?: string | bigint;
  mentionable?: boolean;
};

export type RolesReorderBody = string[];

export class Roles extends Group {
  /** Create a role */
  create(serverId: string, body: RolesCreateBody): Promise<string> {
    return this.http.request("POST", "/servers/{}/roles", [serverId], { body });
  }

  /** Delete a role */
  delete(serverId: string, roleId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/roles/{}", [serverId, roleId]);
  }

  /** Edit a role */
  edit(serverId: string, roleId: string, body: RolesEditBody): Promise<void> {
    return this.http.request("PATCH", "/servers/{}/roles/{}", [serverId, roleId], { body });
  }

  /** Reorder the roles */
  reorder(serverId: string, body: RolesReorderBody): Promise<void> {
    return this.http.request("PUT", "/servers/{}/roles", [serverId], { body });
  }
}

export type ServersAddEmojiBody = {
  name?: string;
  /** From POST /media. */
  picture?: string;
};

export type ServersAskProgramBody = {
  badge?: "verified" | "partnered" | "official";
  why?: string;
};

export type ServersEditBody = {
  name?: string;
  icon?: string;
  welcome_id?: string | null;
  about?: string;
  banner?: string;
  splash?: string;
  reposts?: boolean;
};

export type ServersReportBody = {
  reason?: string;
  /** Type not known. */
  more?: unknown;
  /** Type not known. */
  to?: unknown;
};

export type ServersSetFiltersBody = {
  words?: string[];
  invites?: boolean;
  links?: boolean;
  mentions?: number;
  quiet?: number;
  /** Type not known. */
  exempt?: unknown;
};

export type ServersSetListingBody = {
  shown?: boolean;
  picture?: string;
  blurb?: string;
  category?: string;
  /** Type not known. */
  traits?: unknown;
  link?: string;
  counts?: boolean;
};

export type ServersSetTagBody = {
  text?: string;
  kind?: string;
  color?: string;
  /** Type not known. */
  second?: unknown;
  /** Type not known. */
  back?: unknown;
  /** Type not known. */
  effect?: unknown;
};

export type ServersSetVanityBody = {
  word?: string;
};

export type ServersTransferBody = {
  user_id?: string;
};

export class Servers extends Group {
  /** Add an emoji */
  addEmoji(serverId: string, body: ServersAddEmojiBody): Promise<void> {
    return this.http.request("POST", "/servers/{}/emoji", [serverId], { body });
  }

  /** List the apps in a server */
  apps(serverId: string): Promise<AppCard[]> {
    return this.http.request("GET", "/servers/{}/apps", [serverId]);
  }

  /** Request a badge for a server */
  askProgram(serverId: string, body: ServersAskProgramBody): Promise<void> {
    return this.http.request("POST", "/servers/{}/ask", [serverId], { body });
  }

  /** Get the badge request of a server */
  asked(serverId: string): Promise<{
    /** Type not known. */
    badge?: unknown;
    /** Type not known. */
    why?: unknown;
    /** Type not known. */
    at?: unknown;
  } | null> {
    return this.http.request("GET", "/servers/{}/ask", [serverId]);
  }

  /** Read the audit log */
  auditLog(serverId: string): Promise<AuditEntry[]> {
    return this.http.request("GET", "/servers/{}/audit", [serverId]);
  }

  /** Close a report */
  closeReport(serverId: string, reportId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/reports/{}", [serverId, reportId]);
  }

  /** Delete a server */
  delete(serverId: string): Promise<unknown> {
    return this.http.request("DELETE", "/servers/{}", [serverId]);
  }

  /** Delete an emoji */
  deleteEmoji(serverId: string, emojiId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/emoji/{}", [serverId, emojiId]);
  }

  /** Edit a server */
  edit(serverId: string, body: ServersEditBody): Promise<void> {
    return this.http.request("PATCH", "/servers/{}", [serverId], { body });
  }

  /** Get the message filters */
  filters(serverId: string): Promise<Filters> {
    return this.http.request("GET", "/servers/{}/filters", [serverId]);
  }

  /** Follow a server */
  follow(serverId: string): Promise<void> {
    return this.http.request("PUT", "/servers/{}/follow", [serverId]);
  }

  /** Hide a suggested server */
  hideSuggestion(serverId: string): Promise<void> {
    return this.http.request("PUT", "/servers/{}/pass", [serverId]);
  }

  /** Get how a server appears in discovery */
  listing(serverId: string): Promise<Listing> {
    return this.http.request("GET", "/servers/{}/listing", [serverId]);
  }

  /** Mark a server as read */
  markRead(serverId: string): Promise<void> {
    return this.http.request("POST", "/servers/{}/read", [serverId]);
  }

  /** Get the badge program of a server */
  program(serverId: string): Promise<{
    /** Type not known. Null in the test, otherwise probably the same as in GET /servers/{server_id}/ask. */
    ask?: unknown;
    needs?: {
      key?: string;
      ok?: boolean;
      have?: number;
      want?: number;
    }[];
  }> {
    return this.http.request("GET", "/servers/{}/program", [serverId]);
  }

  /** Remove the server tag */
  removeTag(serverId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/tag", [serverId]);
  }

  /** Report a server */
  report(serverId: string, body: ServersReportBody): Promise<void> {
    return this.http.request("POST", "/servers/{}/report", [serverId], { body });
  }

  /** List reports from members */
  reports(serverId: string): Promise<Report[]> {
    return this.http.request("GET", "/servers/{}/reports", [serverId]);
  }

  /** Replace the message filters */
  setFilters(serverId: string, body: ServersSetFiltersBody): Promise<void> {
    return this.http.request("PUT", "/servers/{}/filters", [serverId], { body });
  }

  /** Set how a server appears in discovery */
  setListing(serverId: string, body: ServersSetListingBody): Promise<unknown> {
    return this.http.request("PUT", "/servers/{}/listing", [serverId], { body });
  }

  /** Set the server tag */
  setTag(serverId: string, body: ServersSetTagBody): Promise<unknown> {
    return this.http.request("PUT", "/servers/{}/tag", [serverId], { body });
  }

  /** Set the word in the invite link */
  setVanity(serverId: string, body: ServersSetVanityBody): Promise<unknown> {
    return this.http.request("PUT", "/servers/{}/vanity", [serverId], { body });
  }

  /** Transfer a server */
  transfer(serverId: string, body: ServersTransferBody): Promise<unknown> {
    return this.http.request("PUT", "/servers/{}/owner", [serverId], { body });
  }

  /** Unfollow a server */
  unfollow(serverId: string): Promise<void> {
    return this.http.request("DELETE", "/servers/{}/follow", [serverId]);
  }

  /** Withdraw the badge request */
  withdrawAsk(serverId: string): Promise<unknown> {
    return this.http.request("DELETE", "/servers/{}/ask", [serverId]);
  }
}

export type ThreadsCreateBody = {
  name?: string;
  /** There are more fields. */
  first?: {
    content?: string;
  };
};

export type ThreadsCreateFromMessageBody = {
  name?: string;
};

export type ThreadsEditBody = {
  name?: string;
  closed?: boolean;
};

export class Threads extends Group {
  /** Start a thread or forum post */
  create(channelId: string, body: ThreadsCreateBody): Promise<Channel> {
    return this.http.request("POST", "/channels/{}/threads", [channelId], { body });
  }

  /** Start a thread on a message */
  createFromMessage(channelId: string, messageId: string, body: ThreadsCreateFromMessageBody): Promise<Channel> {
    return this.http.request("POST", "/channels/{}/messages/{}/thread", [channelId, messageId], { body });
  }

  /** Delete a thread */
  delete(threadId: string): Promise<void> {
    return this.http.request("DELETE", "/threads/{}", [threadId]);
  }

  /** Edit or close a thread */
  edit(threadId: string, body: ThreadsEditBody): Promise<void> {
    return this.http.request("PATCH", "/threads/{}", [threadId], { body });
  }

  /** Join a thread */
  join(threadId: string): Promise<void> {
    return this.http.request("PUT", "/threads/{}/me", [threadId]);
  }

  /** Leave a thread */
  leave(threadId: string): Promise<void> {
    return this.http.request("DELETE", "/threads/{}/me", [threadId]);
  }

  /** List threads */
  list(channelId: string): Promise<{
    channel?: Channel;
    count?: number;
    first?: Message;
  }[]> {
    return this.http.request("GET", "/channels/{}/threads", [channelId]);
  }
}

export type VoiceEditPersonBody = {
  /** To move them. */
  channel_id?: string;
  silenced?: boolean;
  deafened?: boolean;
  /** On a stage. */
  speaker?: boolean;
};

export type VoiceJoinBody = {
  /** WebRTC offer as SDP. */
  offer?: string;
  mute?: boolean;
  deaf?: boolean;
};

export type VoiceLeaveQuery = {
  seat?: number;
};

export type VoiceUpdateBody = {
  mute?: boolean;
  deaf?: boolean;
  camera?: boolean;
  screen?: boolean;
  hand?: boolean;
};

export class Voice extends Group {
  /** Decline a ring */
  declineRing(channelId: string): Promise<void> {
    return this.http.request("DELETE", "/channels/{}/ring", [channelId]);
  }

  /** Disconnect someone from a call */
  disconnectPerson(channelId: string, userId: string): Promise<void> {
    return this.http.request("DELETE", "/channels/{}/voice/{}", [channelId, userId]);
  }

  /** Change or move someone in a call */
  editPerson(channelId: string, userId: string, body: VoiceEditPersonBody): Promise<void> {
    return this.http.request("PATCH", "/channels/{}/voice/{}", [channelId, userId], { body });
  }

  /** Join a call */
  join(channelId: string, body: VoiceJoinBody): Promise<{
    /** SDP. */
    answer?: string;
    state?: VoiceState;
  }> {
    return this.http.request("PUT", "/voice/{}", [channelId], { body });
  }

  /** Leave the call */
  leave(query?: VoiceLeaveQuery): Promise<void> {
    return this.http.request("DELETE", "/voice", [], { query });
  }

  /** Ring the others in a direct message */
  ring(channelId: string): Promise<void> {
    return this.http.request("POST", "/channels/{}/ring", [channelId]);
  }

  /** Change your state in a call */
  update(body: VoiceUpdateBody): Promise<VoiceState> {
    return this.http.request("PATCH", "/voice", [], { body });
  }
}

export class Api {
  readonly http: Http;
  readonly account: Account;
  readonly channels: Channels;
  readonly commands: Commands;
  readonly dms: Dms;
  readonly events: Events;
  readonly files: Files;
  readonly hooks: Hooks;
  readonly interactions: Interactions;
  readonly invites: Invites;
  readonly members: Members;
  readonly messages: Messages;
  readonly people: People;
  readonly posts: Posts;
  readonly roles: Roles;
  readonly servers: Servers;
  readonly threads: Threads;
  readonly voice: Voice;

  constructor(http: Http) {
    this.http = http;
    this.account = new Account(http);
    this.channels = new Channels(http);
    this.commands = new Commands(http);
    this.dms = new Dms(http);
    this.events = new Events(http);
    this.files = new Files(http);
    this.hooks = new Hooks(http);
    this.interactions = new Interactions(http);
    this.invites = new Invites(http);
    this.members = new Members(http);
    this.messages = new Messages(http);
    this.people = new People(http);
    this.posts = new Posts(http);
    this.roles = new Roles(http);
    this.servers = new Servers(http);
    this.threads = new Threads(http);
    this.voice = new Voice(http);
  }
}

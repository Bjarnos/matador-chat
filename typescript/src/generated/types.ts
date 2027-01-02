// Made by generator/typescript.py. Do not change this file by hand.

export type Activity = {
  kind: "playing" | "listening" | "watching" | "streaming" | "competing" | "using";
  name: string;
  detail?: string;
  since?: number;
  /** Type not known. */
  until?: unknown;
  /** Type not known. */
  auto?: unknown;
};

export type App = {
  id: string;
  about: string;
  bot: User;
  public: boolean;
  listed: boolean;
  personal: boolean;
  hears: Hears;
  redirects: string[];
  endpoint: string;
  events: unknown[];
  servers: number;
  people: number;
};

export type AppCard = {
  id: string;
  about: string;
  bot: User;
  public: boolean;
  personal: boolean;
  servers: number;
  commands: Command[];
};

/** Action: such as server.edit, channel.create, member.ban. */
export type AuditEntry = {
  id: string;
  actor?: User;
  action: string;
  target: string;
  detail: string;
};

export type Ban = {
  user: User;
  reason: string;
  at: number;
};

/** Which of these fields are always there is not known. */
export type Button = {
  id?: string;
  label?: string;
  url?: string | null;
  main?: boolean;
};

export type Card = {
  title: string;
  text: string;
  url?: string | null;
  /** Such as #fc2673. */
  color?: string | null;
  fields: {
    name?: string;
    value?: string;
  }[];
  footer: string;
  picture?: string;
  preview: boolean;
  /** Type not known. */
  git?: unknown;
};

/** A card to send. It needs a title, text, a picture or fields. */
export type CardInput = {
  title?: string;
  text?: string;
  url?: string | null;
  /** Such as #fc2673. */
  color?: string | null;
  fields?: {
    name?: string;
    value?: string;
  }[];
  footer?: string;
  picture?: string;
  preview?: boolean;
};

export type Channel = {
  id: string;
  server_id: string;
  name: string;
  kind: "text" | "voice" | "category" | "announcement" | "forum" | "stage" | "thread";
  position: number;
  parent_id?: string | null;
  overwrites: Overwrite[];
  topic: string;
  /** Seconds. */
  slowmode: number;
  seats?: number;
  last_message?: string | null;
  last_read?: string | null;
  pings?: number;
  /** Whether you are in the thread. */
  joined?: boolean;
};

export type Command = {
  id?: string;
  app_id?: string;
  server_id?: string | null;
  kind?: "chat" | "message" | "person";
  name: string;
  about?: string;
  options?: CommandOption[];
  /** Permissions, a number. */
  needs?: string;
};

export type CommandOption = {
  name: string;
  about: string;
  kind: "text" | "number" | "flag" | "person" | "channel" | "role";
  required: boolean;
  choices?: string[];
  suggest: boolean;
};

/** An option to send. Without kind it is text. */
export type CommandOptionInput = {
  name: string;
  about?: string;
  kind?: "text" | "number" | "flag" | "person" | "channel" | "role";
  required?: boolean;
  choices?: string[];
  suggest?: boolean;
};

export type Dm = {
  id: string;
  group: boolean;
  name: string;
  owner_id?: string | null;
  users: User[];
  last_message?: string | null;
  last_read?: string | null;
  pings?: number;
  seen?: {
    user_id?: string;
    message_id?: string;
  }[];
  latest?: Message;
};

/** Which of these fields are always there is not known. */
export type Emoji = {
  id?: string;
  name?: string;
  picture?: string;
};

/** Which of these fields are always there is not known. */
export type Event = {
  id?: string;
  creator_id?: string;
  name?: string;
  about?: string;
  place?: string;
  channel_id?: string | null;
  starts?: number;
  ends?: number;
  going?: string[];
};

/** Which of these fields are always there is not known. */
export type File = {
  id?: string;
  name?: string;
  /** Such as image/png. */
  kind?: string;
  /** Bytes. */
  size?: number;
  width?: number | null;
  height?: number | null;
};

export type Filters = {
  words?: string[];
  invites?: boolean;
  links?: boolean;
  mentions?: number;
  quiet?: number;
  exempt?: unknown[];
};

/** Which of these fields are always there is not known. */
export type Form = {
  id?: string;
  title?: string;
  fields?: {
    id?: string;
    label?: string;
    long?: boolean;
  }[];
};

/** The meaning of post, message, server and channel depends on kind. */
export type Happened = {
  /** Type not known. */
  key: unknown;
  /** Type not known. */
  kind: unknown;
  /** Type not known. */
  at: unknown;
  /** Type not known. */
  fresh: unknown;
  users: User[];
  /** Type not known. */
  count: unknown;
  /** Type not known. */
  post?: unknown;
  /** Type not known. */
  message?: unknown;
  /** Type not known. */
  server?: unknown;
  /** Type not known. */
  channel?: unknown;
};

/** Which of these fields are always there is not known. */
export type Hears = {
  members?: boolean;
  presence?: boolean;
  messages?: boolean;
};

export type HomePost = {
  id: string;
  author: User;
  server?: Place;
  content: string;
  /** Type not known. */
  named?: unknown;
  files?: File[];
  cards?: Card[];
  audience: string;
  answers: string;
  /** A post id. */
  reply_to?: string;
  to?: User;
  /** A post id. */
  root: string;
  likes: number;
  replies: number;
  reposts: number;
  liked: boolean;
  reposted: boolean;
  open: boolean;
  following: boolean;
  edited: boolean;
  /** Type not known. */
  gone?: unknown;
  /** Type not known. */
  waiting?: unknown;
  quote?: Quote;
  /** Type not known. */
  passed?: unknown;
  live?: Live;
  crew?: User[];
};

export type Hook = {
  id: string;
  channel_id: string;
  name: string;
  avatar: string;
  /** The name of who made it. */
  creator: string;
};

export type Invite = {
  code: string;
  server_id: string;
  server_name: string;
  server_icon: string;
  members: number;
  online?: number;
  badge?: string | null;
  splash?: string;
  about?: string;
};

export type InviteInfo = {
  code: string;
  creator: User;
  expires: number;
  uses: number;
};

export type Listing = {
  shown?: boolean;
  picture?: string;
  blurb?: string;
  category?: string;
  traits?: string[];
  link?: string;
  counts?: boolean;
};

/** Which of these fields are always there is not known. */
export type Live = {
  /** Type not known. */
  kind?: unknown;
  id?: string;
  /** Type not known. */
  server?: unknown;
  /** Type not known. */
  name?: unknown;
  /** Type not known. */
  users?: unknown;
  /** Type not known. */
  count?: unknown;
  /** Type not known. */
  start?: unknown;
  /** Type not known. */
  over?: unknown;
  /** Type not known. */
  joined?: unknown;
  /** Type not known. */
  picture?: unknown;
};

export type Me = User & {
  email: string;
  verified?: boolean;
  /** Type not known. */
  confirm?: unknown;
  receipts?: boolean;
  social?: Social;
  presence: "online" | "idle" | "dnd" | "offline";
  /** Type not known. */
  presence_until?: unknown;
};

export type Member = {
  user: User;
  roles: string[];
  presence: "online" | "idle" | "dnd" | "offline";
  /** When they joined. */
  joined: number;
  nick?: string;
  /** When their time out ends. */
  quiet?: number;
};

/** Which of these fields are always there is not known. */
export type Menu = {
  id?: string;
  hint?: string;
  choices?: {
    value?: string;
    label?: string;
  }[];
};

export type Message = {
  id: string;
  channel_id: string;
  author: User;
  content: string;
  edited: boolean;
  reply_to?: Reply | null;
  reactions: Reaction[];
  nonce?: string | null;
  pinned?: boolean;
  pings?: string[];
  files?: File[];
  thread?: ThreadLink;
  /** Not always there. */
  poll?: Poll;
  /** Not always there. */
  cards?: Card[];
  /** Not always there. */
  buttons?: Button[];
  /** Not always there. */
  menus?: Menu[];
  /** Not always there. */
  working?: boolean;
  /** Not always there. */
  via?: {
    user_id?: string;
    command?: string;
  };
  /** Not always there. */
  mask?: {
    name?: string;
    avatar?: string;
  };
  /** Not always there. */
  note?: string;
  /** Not always there. */
  forward?: {
    content?: string;
    cards?: Card[];
    server_id?: string;
    channel_id?: string;
    message_id?: string;
  };
  /** Type not known. Not always there. */
  named?: unknown;
};

/** Which of these fields are always there is not known. */
export type Outcome = {
  /** Type not known. */
  interaction?: unknown;
  form?: Form;
  /** Type not known. */
  choices?: unknown;
};

/** Which of these fields are always there is not known. */
export type Overwrite = {
  /** A user or role id. */
  target?: string;
  /** True for a member, false for a role. */
  member?: boolean;
  /** A number. */
  allow?: string;
  /** A number. */
  deny?: string;
};

/** Which of these fields are always there is not known. */
export type Place = {
  id?: string;
  name?: string;
  icon?: string;
  badge?: string | null;
};

/** Which of these fields are always there is not known. */
export type Poll = {
  question?: string;
  choices?: {
    text?: string;
    votes?: string[];
  }[];
  many?: boolean;
  ends?: number;
};

/** Which of these fields are always there is not known. */
export type Quote = {
  /** Type not known. */
  author?: unknown;
  post_id?: string;
  /** Type not known. */
  server?: unknown;
  /** Type not known. */
  channel?: unknown;
  /** Type not known. */
  at?: unknown;
  /** Type not known. */
  content?: unknown;
  /** Type not known. */
  named?: unknown;
  /** Type not known. */
  files?: unknown;
  /** Type not known. */
  cards?: unknown;
  /** Type not known. */
  reactions?: unknown;
  /** Type not known. */
  when?: unknown;
  /** Type not known. */
  gone?: unknown;
};

/** Which of these fields are always there is not known. */
export type Reaction = {
  emoji?: string;
  users?: string[];
};

/** Which of these fields are always there is not known. */
export type Reply = {
  id?: string;
  author_id?: string;
  content?: string;
};

export type Report = {
  id: string;
  channel_id: string;
  message_id: string;
  author: User;
  reporter: User;
  content: string;
  reason: string;
  there: boolean;
};

export type Role = {
  id: string;
  name: string;
  color: string | null;
  position: number;
  /** A number. */
  permissions: string;
  hoist: boolean;
  mentionable: boolean;
  /** Type not known. */
  icon?: unknown;
};

export type Server = {
  id: string;
  name: string;
  icon: string;
  owner_id: string;
  roles: Role[];
  channels: Channel[];
  members: Member[];
  emoji: Emoji[];
  events: Event[];
  welcome_id?: string | null;
  about?: string;
  badge?: string | null;
  banner?: string;
  splash?: string;
  vanity?: string | null;
  tag?: Tag | null;
  reposts?: boolean;
};

/** Which of these fields are always there is not known. */
export type Social = {
  mentions?: string;
  repost_servers?: string;
  repost_dms?: string;
  muted?: unknown[];
  interests?: unknown[];
  started?: boolean;
};

export type Spotted = {
  id: string;
  name: string;
  icon: string;
  badge: string | null;
  picture: string;
  blurb: string;
  about: string;
  category: string;
  traits: string[];
  link: string;
  members: number;
  online?: number | null;
  tag?: Tag;
  featured: boolean;
  joined: boolean;
  following?: boolean;
  friends?: unknown[];
};

export type Suggested = {
  user: User;
  mutual: number;
  followers: number;
};

export type Tag = {
  server_id: string;
  text: string;
  kind: string;
  color: string;
  second?: string;
  back?: string;
  effect?: string;
};

/** Which of these fields are always there is not known. */
export type ThreadLink = {
  id?: string;
  name?: string;
  count?: number;
};

export type User = {
  id: string;
  username: string;
  name: string;
  avatar: string;
  bio: string;
  status?: string;
  bot?: boolean;
  staff?: boolean;
  banner?: string;
  mood?: string;
  /** Type not known. */
  status_until?: unknown;
  tag?: Tag;
  theme?: string;
  deco?: string;
  effect?: string;
  frame?: string;
  early?: boolean;
  hunter?: boolean;
  activity?: Activity;
};

export type VoiceState = {
  user_id: string;
  channel_id: string;
  seat: number;
  mute?: boolean;
  deaf?: boolean;
  camera?: boolean;
  screen?: boolean;
  /** By a moderator. */
  silenced?: boolean;
  /** By a moderator. */
  deafened?: boolean;
  listener?: boolean;
  hand?: boolean;
  since: number;
};

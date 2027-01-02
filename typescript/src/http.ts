import { MAX_DELAY, timing } from "./timing.ts";

export const DEFAULT_URL = "https://matador.chat";
export const TOO_MANY_REQUESTS = 429;

/** Matador refused a request. */
export class ApiError extends Error {
  override readonly name = "ApiError";
  /** The HTTP status, such as 403. */
  readonly status: number;
  /** A short name for programs, such as `forbidden`. */
  readonly code: string | undefined;
  /** The explanation for people. */
  readonly explanation: string | undefined;

  constructor(status: number, code: string | undefined, explanation: string | undefined, where: string) {
    super([`${where}: ${status}`, code, explanation].filter(Boolean).join(" "));
    this.status = status;
    this.code = code;
    this.explanation = explanation;
  }
}

/** Matador could not be reached. */
export class ConnectionError extends Error {
  override readonly name = "ConnectionError";
}

export interface HttpOptions {
  url?: string;
  /** How often to try again when Matador says to slow down. */
  retries?: number;
}

export interface RequestOptions {
  query?: Record<string, string | number | boolean | bigint | undefined>;
  /** Sent as JSON. A bigint, such as from `Permissions`, becomes text. */
  body?: unknown;
  /** Sent as it is. */
  raw?: Uint8Array;
}

function toJson(body: unknown): string {
  return JSON.stringify(body, (_, value) => (typeof value === "bigint" ? String(value) : value));
}

function retryDelay(response: Response): number {
  const header = response.headers.get("Retry-After");
  const delay = header === null || header.trim() === "" ? 1 : Number(header);
  return Number.isNaN(delay) ? 1 : delay;
}

async function read(response: Response, where: string): Promise<unknown> {
  const raw = new Uint8Array(await response.arrayBuffer());
  const text = () => new TextDecoder().decode(raw);
  let data: unknown = raw.length ? raw : undefined;
  if (raw.length && response.headers.get("Content-Type")?.includes("json")) {
    try {
      data = JSON.parse(text());
    } catch {
      // Not JSON after all, so leave it as bytes.
    }
  }
  if (response.status < 400) return data;
  if (data && typeof data === "object" && !(data instanceof Uint8Array) && Object.keys(data).length) {
    const error = data as Record<string, string | undefined>;
    throw new ApiError(response.status, error.code || error.error, error.message || error.error_description, where);
  }
  throw new ApiError(response.status, undefined, text().slice(0, 200), where);
}

export class Http {
  readonly api: string;
  readonly headers: Record<string, string>;
  readonly #retries: number;

  constructor(token: string, { url = DEFAULT_URL, retries = 3 }: HttpOptions = {}) {
    this.api = `${url.replace(/\/+$/, "")}/api/v1`;
    this.headers = { Authorization: `Bot ${token.trim()}` };
    this.#retries = retries;
  }

  /** Fill the ids into the `{}` of a route and call it. */
  async request<T>(method: string, route: string, ids: string[] = [], options: RequestOptions = {}): Promise<T> {
    const where = `${method} ${route}`;
    // These would change which route the address points to.
    if (ids.some((id) => ["", ".", "..", "undefined", "null"].includes(String(id)))) {
      throw new TypeError(`${where}: an id cannot be empty, '.' or '..'`);
    }
    const left = ids.map((id) => encodeURIComponent(id));
    const url = new URL(this.api + route.replaceAll("{}", () => left.shift() ?? ""));
    for (const [name, value] of Object.entries(options.query ?? {})) {
      if (value !== undefined) url.searchParams.set(name, String(value));
    }
    const headers = { ...this.headers };
    let body: string | Uint8Array<ArrayBuffer> | undefined;
    if (options.raw) {
      headers["Content-Type"] = "application/octet-stream";
      body = new Uint8Array(options.raw);
    } else if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      body = toJson(options.body);
    }

    for (let attempt = 0; ; attempt++) {
      let response: Response;
      try {
        response = await fetch(url, { method, headers, body });
      } catch (error) {
        throw new ConnectionError(`${where}: Matador could not be reached`, { cause: error });
      }
      const delay = retryDelay(response);
      if (response.status !== TOO_MANY_REQUESTS || attempt >= this.#retries || delay > MAX_DELAY) {
        return (await read(response, where)) as T;
      }
      await response.body?.cancel();
      console.warn(`${where}: slowed down, trying again in ${delay} seconds`);
      await timing.sleep(delay);
    }
  }
}

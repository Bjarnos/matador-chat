import { once } from "node:events";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";
import { type WebSocket, WebSocketServer } from "ws";

export interface Seen {
  method: string | undefined;
  path: string;
  query: Record<string, string>;
  headers: IncomingMessage["headers"];
  raw: Buffer;
  json: any;
}

/** Stands in for Matador. */
export class FakeMatador {
  readonly seen: Seen[] = [];
  answer: (response: ServerResponse, seen: Seen) => void = (response) => void reply(response, 200, {});
  /** Return a status to refuse the connection. */
  connect: (path: string, headers: IncomingMessage["headers"]) => number | ((socket: WebSocket) => void) = () => 500;
  readonly #sockets = new WebSocketServer({ noServer: true });
  readonly #server = createServer(async (request, response) => {
    const chunks: Buffer[] = [];
    for await (const chunk of request) chunks.push(chunk);
    const raw = Buffer.concat(chunks);
    const [path = "", query] = (request.url ?? "").replace("/api/v1", "").split("?");
    const isJson = request.headers["content-type"] === "application/json";
    const seen = {
      method: request.method, path, query: Object.fromEntries(new URLSearchParams(query)), headers: request.headers, raw,
      json: isJson ? JSON.parse(raw.toString()) : undefined,
    };
    this.seen.push(seen);
    this.answer(response, seen);
  }).on("upgrade", (request, socket, head) => {
    const result = this.connect(request.url ?? "", request.headers);
    if (typeof result === "number") socket.end(`HTTP/1.1 ${result} No\r\nConnection: close\r\nContent-Length: 0\r\n\r\n`);
    else this.#sockets.handleUpgrade(request, socket, head, result);
  });

  async start(): Promise<string> {
    this.#server.listen(0, "127.0.0.1");
    await once(this.#server, "listening");
    return `http://127.0.0.1:${(this.#server.address() as AddressInfo).port}`;
  }

  stop(): void {
    for (const socket of this.#sockets.clients) socket.terminate();
    this.#server.closeAllConnections();
    this.#server.close();
  }
}

export function reply(response: ServerResponse, status: number, json?: unknown, headers: Record<string, string> = {}) {
  if (json === undefined) return response.writeHead(status, headers).end();
  return response.writeHead(status, { "Content-Type": "application/json", ...headers }).end(JSON.stringify(json));
}

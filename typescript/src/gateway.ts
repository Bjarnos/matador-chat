import { WebSocket } from "ws";
import { ApiError, ConnectionError, type Http } from "./http.ts";
import { MAX_DELAY, timing } from "./timing.ts";

const PING_SECONDS = 30;

export interface GatewayEvent {
  t: string;
  d: unknown;
}

function connect(http: Http, shard: Shard | undefined, signal: AbortSignal, receive: (text: string) => void) {
  const url = new URL(`${http.api.replace(/^http/, "ws")}/gateway`);
  if (shard) url.searchParams.set("shard", shard.join(","));

  return new Promise<number>((resolve, reject) => {
    const socket = new WebSocket(url, { headers: http.headers, maxPayload: 0, handshakeTimeout: PING_SECONDS * 1000 });
    let answered = true;
    const pings = setInterval(() => {
      if (!answered) return socket.terminate();
      answered = false;
      if (socket.readyState === WebSocket.OPEN) socket.ping();
    }, PING_SECONDS * 1000);
    const stop = () => socket.terminate();
    const clean = () => {
      clearInterval(pings);
      signal.removeEventListener("abort", stop);
    };

    signal.addEventListener("abort", stop);
    socket.on("open", () => (answered = true));
    socket.on("pong", () => (answered = true));
    socket.on("message", (data, binary) => {
      if (!binary) receive(data.toString());
    });
    socket.on("unexpected-response", (request, response) => {
      clean();
      request.destroy();
      reject(new ApiError(response.statusCode ?? 0, undefined, response.statusMessage, "GET /gateway"));
    });
    socket.on("error", (error) => {
      clean();
      reject(new ConnectionError(error.message, { cause: error }));
    });
    socket.on("close", (code) => {
      clean();
      resolve(code);
    });
  });
}

/** The number of this connection and the total, such as `[0, 4]`. */
export type Shard = readonly [index: number, count: number];

/** Stay connected until the signal stops it, and connect again when needed. */
export async function listen(
  http: Http,
  shard: Shard | undefined,
  signal: AbortSignal,
  dispatch: (event: GatewayEvent) => void,
): Promise<void> {
  let delay = 1;
  const receive = (text: string) => {
    try {
      const event: GatewayEvent = JSON.parse(text);
      dispatch(event);
      if (event.t === "READY") delay = 1;
    } catch (error) {
      console.error("Could not handle a gateway event:", error);
    }
  };

  while (!signal.aborted) {
    try {
      const code = await connect(http, shard, signal, receive);
      if (!signal.aborted) console.warn(`Gateway closed (code ${code})`);
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof ApiError && [401, 403].includes(error.status)) throw error;
      console.warn(`Gateway error: ${(error as Error).message}`);
    }
    await timing.sleep(delay, signal);
    delay = Math.min(delay * 2, MAX_DELAY);
  }
}

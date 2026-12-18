/**
 * WinterCG Sockets API — Node.js implementation of the TC39/WinterCG `connect()` proposal.
 *
 * Adapted from @arrowood.dev/socket (https://github.com/Ethan-Arrowood/socket)
 * Original author: Ethan Arrowood <ethan@arrowood.dev>
 * License: MIT
 *
 * Modifications for Pyodide:
 *   - `node:net`, `node:tls`, and `node:stream` are loaded with
 *     `process.getBuiltinModule()` when a socket is created, to avoid top-level
 *     Node.js dependencies (keeps the module importable in browser builds).
 *   - Merged types.ts and is-socket-address.ts into a single file.
 */

import type { ReadableStream, WritableStream } from "node:stream/web";

/**
 * @hidden
 */
export interface SocketOptions {
  /**
   * Specifies whether or not to use TLS when creating the TCP socket.
   *
   * `off`
   *    Do not use TLS.
   * `on`
   *    Use TLS.
   * `starttls`
   *    Do not use TLS initially, but allow the socket to be
   *    upgraded to use TLS by calling startTls().
   */
  secureTransport?: "off" | "on" | "starttls";
  /**
   * Defines whether the writable side of the TCP socket will automatically
   * close on end-of-file (EOF).
   */
  allowHalfOpen?: boolean;
}

/**
 * @hidden
 */
export interface SocketAddress {
  /** The hostname to connect to. Example: `cloudflare.com`. */
  hostname: string;
  /** The port number to connect to. Example: `5432`. */
  port: number;
}

/**
 * @hidden
 */
export interface SocketInfo {
  remoteAddress?: string;
  localAddress?: string;
}

function isSocketAddress(address: unknown): address is SocketAddress {
  return (
    typeof address === "object" &&
    address !== null &&
    Object.hasOwn(address, "hostname") &&
    Object.hasOwn(address, "port")
  );
}

/**
 * @hidden
 */
export class SocketError extends TypeError {
  constructor(message: string) {
    super(`SocketError: ${message}`);
  }
}

/**
 * @hidden
 */
export type ConnectFunc = (
  address: SocketAddress | string,
  options?: SocketOptions,
) => Socket;

/**
 * @hidden
 */
export function connect(
  address: SocketAddress | string,
  options?: SocketOptions,
): Socket {
  if (typeof address === "string") {
    const url = new URL(`https://${address}`);
    address = {
      hostname: url.hostname,
      port: parseInt(url.port === "" ? "443" : url.port),
    };
  }
  return new Socket(address, options);
}

/**
 * @hidden
 */
export class Socket {
  readable: ReadableStream<unknown>;
  writable: WritableStream<unknown>;
  opened: Promise<SocketInfo>;
  closed: Promise<void>;

  private _socket: import("node:net").Socket | import("node:tls").TLSSocket;
  private allowHalfOpen: boolean;
  private secureTransport: SocketOptions["secureTransport"];
  private openedResolvers = Promise.withResolvers<SocketInfo>();
  private closedResolvers = Promise.withResolvers<void>();
  private startTlsCalled = false;

  constructor(
    addressOrSocket: SocketAddress | import("node:net").Socket,
    options?: SocketOptions,
  ) {
    const net = process.getBuiltinModule("node:net");
    const tls = process.getBuiltinModule("node:tls");
    const { Duplex } = process.getBuiltinModule("node:stream");

    this.secureTransport = options?.secureTransport ?? "off";
    this.allowHalfOpen = options?.allowHalfOpen ?? true;

    this.opened = this.openedResolvers.promise;
    this.closed = this.closedResolvers.promise;

    if (isSocketAddress(addressOrSocket)) {
      const connectOptions: import("node:net").NetConnectOpts = {
        host: addressOrSocket.hostname,
        port: addressOrSocket.port,
        allowHalfOpen: this.allowHalfOpen,
      };
      if (this.secureTransport === "on") {
        this._socket = tls.connect(connectOptions);
      } else {
        this._socket = net.connect(connectOptions);
      }
    } else {
      this._socket = new tls.TLSSocket(addressOrSocket);
    }

    if (this._socket instanceof tls.TLSSocket) {
      this._socket.on("secureConnect", () => {
        this.openedResolvers.resolve({
          remoteAddress: this._socket.remoteAddress,
          localAddress: this._socket.localAddress,
        });
      });
    } else {
      this._socket.on("connect", () => {
        this.openedResolvers.resolve({
          remoteAddress: this._socket.remoteAddress,
          localAddress: this._socket.localAddress,
        });
      });
    }

    this._socket.on("close", (hadError: boolean) => {
      if (!hadError) {
        this.closedResolvers.resolve();
      }
    });

    this._socket.on("error", (err: Error) => {
      const socketError = new SocketError(
        err instanceof Error ? err.message : (err as unknown as string),
      );
      // If `opened` has already settled, this is a no-op.
      this.openedResolvers.reject(socketError);
      this.closedResolvers.reject(socketError);
    });

    // Duplex.toWeb types are wrong in @types/node, so cast the result.
    const { readable, writable } = (Duplex as any).toWeb(this._socket) as {
      readable: ReadableStream<unknown>;
      writable: WritableStream<unknown>;
    };
    this.readable = readable;
    this.writable = writable;
  }

  close(): Promise<void> {
    this._socket.end(() => {
      this.closedResolvers.resolve();
    });
    return this.closed;
  }

  startTls(): Socket {
    if (this.secureTransport !== "starttls") {
      throw new SocketError("secureTransport must be set to 'starttls'");
    }
    if (this.startTlsCalled) {
      throw new SocketError("can only call startTls once");
    } else {
      this.startTlsCalled = true;
    }

    return new Socket(this._socket as import("node:net").Socket, {
      secureTransport: "on",
    });
  }
}

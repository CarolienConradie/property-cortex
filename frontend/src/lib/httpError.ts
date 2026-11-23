/**
 * An API response that was not OK, carrying the status the server sent.
 *
 * apiFetch used to throw a plain Error with only the message, so no caller could
 * tell a 404 — "there is no such thing" — from a 500 or a server still starting.
 */
export class HttpStatusError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "HttpStatusError";
    this.status = status;
  }
}

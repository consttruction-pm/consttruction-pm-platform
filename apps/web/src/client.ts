import { withCsrfHeader } from "./csrf.js";

export const API_REQUEST_TIMEOUT_MS = 45_000;

export type ProjectContext = {
  tenant_id: string;
  project_id: string;
  revision: number;
};

export type ClientError = {
  code: string;
  retryable: boolean;
  message_key: string;
  available_actions: string[];
  /** Structured server detail, e.g. the dependency counts of a blocked delete. */
  details?: unknown;
};

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; error: ClientError };

/** A binary response together with the integrity headers set by the server. */
export type DownloadedBinary = {
  blob: Blob;
  contentType: string;
  contentDisposition: string;
  contentSha256: string;
  documentVersion: string;
};

export interface ApiTransport {
  get<T>(path: string, context: ProjectContext): Promise<ApiResult<T>>;
  post<TRequest, TResponse>(
    path: string,
    request: TRequest,
    context: ProjectContext,
    idempotencyKey?: string,
  ): Promise<ApiResult<TResponse>>;
  patch?<TRequest, TResponse>(path: string, request: TRequest, context: ProjectContext): Promise<ApiResult<TResponse>>;
  put?<TRequest, TResponse>(path: string, request: TRequest, context: ProjectContext): Promise<ApiResult<TResponse>>;
  delete?<TRequest, TResponse>(path: string, request: TRequest, context: ProjectContext): Promise<ApiResult<TResponse>>;
  /** Post a non-JSON body, such as an interchange document, verbatim. */
  postRaw?<TResponse>(
    path: string,
    body: string,
    contentType: string,
    context: ProjectContext,
  ): Promise<ApiResult<TResponse>>;
  /** Post opaque bytes, such as a document upload, without re-encoding them. */
  postBytes?<TResponse>(
    path: string,
    body: Blob,
    contentType: string,
    context: ProjectContext,
    headers?: Record<string, string>,
  ): Promise<ApiResult<TResponse>>;
  /** Read an authenticated binary response with its integrity headers. */
  download?(path: string, context: ProjectContext): Promise<ApiResult<DownloadedBinary>>;
}

export class FetchApiTransport implements ApiTransport {
  constructor(private readonly baseUrl: string) {}

  async get<T>(path: string, context: ProjectContext): Promise<ApiResult<T>> {
    return this.request<T>(path, {
      method: "GET",
      headers: this.contextHeaders(context),
    });
  }

  async post<TRequest, TResponse>(
    path: string,
    request: TRequest,
    context: ProjectContext,
    idempotencyKey?: string,
  ): Promise<ApiResult<TResponse>> {
    const headers = {
      ...this.contextHeaders(context),
      "Content-Type": "application/json",
      ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {}),
    };
    return this.request<TResponse>(path, {
      method: "POST",
      headers,
      body: JSON.stringify(request),
    });
  }

  async patch<TRequest, TResponse>(path: string, request: TRequest, context: ProjectContext): Promise<ApiResult<TResponse>> {
    return this.request<TResponse>(path, {
      method: "PATCH",
      headers: { ...this.contextHeaders(context), "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
  }

  async put<TRequest, TResponse>(path: string, request: TRequest, context: ProjectContext): Promise<ApiResult<TResponse>> {
    return this.request<TResponse>(path, {
      method: "PUT",
      headers: { ...this.contextHeaders(context), "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
  }

  async delete<TRequest, TResponse>(path: string, request: TRequest, context: ProjectContext): Promise<ApiResult<TResponse>> {
    return this.request<TResponse>(path, {
      method: "DELETE",
      headers: { ...this.contextHeaders(context), "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
  }

  async postRaw<TResponse>(
    path: string,
    body: string,
    contentType: string,
    context: ProjectContext,
  ): Promise<ApiResult<TResponse>> {
    return this.request<TResponse>(path, {
      method: "POST",
      headers: {
        ...this.contextHeaders(context),
        "Content-Type": contentType,
      },
      body,
    });
  }

  async postBytes<TResponse>(
    path: string,
    body: Blob,
    contentType: string,
    context: ProjectContext,
    headers: Record<string, string> = {},
  ): Promise<ApiResult<TResponse>> {
    return this.request<TResponse>(path, {
      method: "POST",
      headers: {
        ...this.contextHeaders(context),
        "Content-Type": contentType,
        ...headers,
      },
      body,
    });
  }

  async download(path: string, context: ProjectContext): Promise<ApiResult<DownloadedBinary>> {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), API_REQUEST_TIMEOUT_MS);
    try {
      const response = await fetch(new URL(path, this.baseUrl), {
        method: "GET",
        headers: this.contextHeaders(context),
        signal: controller.signal,
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => null);
        return {
          ok: false,
          error: {
            code: String(payload?.code ?? "API_ERROR"),
            retryable: Boolean(payload?.retryable ?? false),
            message_key: String(payload?.message_key ?? "error.api"),
            available_actions: Array.isArray(payload?.available_actions)
              ? payload.available_actions.map(String)
              : [],
          },
        };
      }
      return {
        ok: true,
        data: {
          blob: await response.blob(),
          contentType: response.headers.get("Content-Type") ?? "application/octet-stream",
          contentDisposition: response.headers.get("Content-Disposition") ?? "",
          contentSha256: response.headers.get("X-Content-SHA256") ?? "",
          documentVersion: response.headers.get("X-Document-Version") ?? "",
        },
      };
    } catch {
      return {
        ok: false,
        error: {
          code: controller.signal.aborted ? "NETWORK_TIMEOUT" : "NETWORK_ERROR",
          retryable: true,
          message_key: "error.network",
          available_actions: ["retry"],
        },
      };
    } finally {
      clearTimeout(timeout);
    }
  }

  private contextHeaders(context: ProjectContext): Record<string, string> {
    return {
      "X-Tenant-Id": context.tenant_id,
      "X-Project-Id": context.project_id,
      "X-Project-Revision": String(context.revision),
    };
  }

  private async request<T>(
    path: string,
    init: RequestInit,
  ): Promise<ApiResult<T>> {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), API_REQUEST_TIMEOUT_MS);
    try {
      const method = String(init.method ?? "GET").toUpperCase();
      const response = await fetch(new URL(path, this.baseUrl), {
        ...init,
        headers: withCsrfHeader(
          method,
          (init.headers ?? {}) as Record<string, string>,
        ),
        signal: controller.signal,
      });
      // A 2xx body that will not parse is not a successful typed read: reporting
      // `data: null` where the type says T makes the first field access crash.
      // It is surfaced as a retryable client error instead.
      let parsed: unknown = null;
      let unparseable = false;
      try {
        parsed = await response.json();
      } catch {
        unparseable = response.status !== 204;
      }

      if (response.ok && !unparseable) {
        return { ok: true, data: parsed as T };
      }
      const payload = (parsed ?? {}) as Record<string, unknown>;
      if (response.ok) {
        return {
          ok: false,
          error: {
            code: "API_RESPONSE_UNPARSEABLE",
            retryable: true,
            message_key: "error.api",
            available_actions: [],
          },
        };
      }

      return {
        ok: false,
        error: {
          code: String(payload?.code ?? "API_ERROR"),
          retryable: Boolean(payload?.retryable ?? false),
          message_key: String(payload?.message_key ?? "error.api"),
          available_actions: Array.isArray(payload?.available_actions)
            ? payload.available_actions.map(String)
            : [],
          ...(payload?.details !== undefined ? { details: payload.details } : {}),
        },
      };
    } catch {
      return {
        ok: false,
        error: {
          code: controller.signal.aborted ? "NETWORK_TIMEOUT" : "NETWORK_ERROR",
          retryable: true,
          message_key: "error.network",
          available_actions: ["retry"],
        },
      };
    } finally {
      clearTimeout(timeout);
    }
  }
}

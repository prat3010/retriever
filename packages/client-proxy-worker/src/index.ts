export interface Env {
  RETRIEVER_API_URL: string;
  RETRIEVER_API_KEY: string;
  SUPABASE_JWT_SECRET?: string;
  JWKS_URL?: string;
  ALLOWED_ORIGINS?: string;
}

interface JwtHeader {
  alg?: string;
  kid?: string;
  typ?: string;
}

interface JwtPayload {
  sub?: string;
  tenant_id?: string;
  exp?: number;
  [key: string]: unknown;
}

const DEFAULT_ALLOWED_ORIGINS = [
  "http://localhost:3000",
  "http://127.0.0.1:3000",
];

function getAllowedOrigins(env: Env): string[] {
  if (env.ALLOWED_ORIGINS && env.ALLOWED_ORIGINS.trim().length > 0) {
    return env.ALLOWED_ORIGINS.split(",")
      .map((o) => o.trim())
      .filter(Boolean);
  }
  return DEFAULT_ALLOWED_ORIGINS;
}

function isOriginAllowed(origin: string | null, env: Env): boolean {
  if (!origin) return true; // Non-browser server/CLI callers without Origin header
  return getAllowedOrigins(env).includes(origin);
}

function base64UrlToUint8Array(input: string): Uint8Array {
  const base64 = input.replace(/-/g, "+").replace(/_/g, "/");
  const padLen = (4 - (base64.length % 4)) % 4;
  const padded = base64 + "=".repeat(padLen);
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes;
}

function decodeBase64UrlJson<T>(segment: string): T | null {
  try {
    const bytes = base64UrlToUint8Array(segment);
    const jsonStr = new TextDecoder().decode(bytes);
    return JSON.parse(jsonStr) as T;
  } catch {
    return null;
  }
}

export async function verifyAndDecodeJwt(
  token: string,
  env: Env
): Promise<JwtPayload | null> {
  const parts = token.split(".");
  if (parts.length !== 3) return null;

  const [headerB64, payloadB64, signatureB64] = parts;
  const header = decodeBase64UrlJson<JwtHeader>(headerB64);
  const payload = decodeBase64UrlJson<JwtPayload>(payloadB64);
  if (!header || !payload) return null;

  const signingInput = new TextEncoder().encode(`${headerB64}.${payloadB64}`);
  const signatureBytes = base64UrlToUint8Array(signatureB64);

  if (header.alg === "HS256") {
    if (!env.SUPABASE_JWT_SECRET) return null;
    const keyBytes = new TextEncoder().encode(env.SUPABASE_JWT_SECRET);
    const cryptoKey = await crypto.subtle.importKey(
      "raw",
      keyBytes,
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["verify"]
    );
    const valid = await crypto.subtle.verify(
      "HMAC",
      cryptoKey,
      signatureBytes as BufferSource,
      signingInput
    );
    return valid ? payload : null;
  }

  if ((header.alg === "RS256" || header.alg === "ES256") && env.JWKS_URL) {
    const jwksRes = await fetch(env.JWKS_URL);
    if (!jwksRes.ok) return null;
    const jwks = (await jwksRes.json()) as {
      keys?: Array<JsonWebKey & { kid?: string }>;
    };
    const jwk =
      jwks.keys?.find((k) => !header.kid || k.kid === header.kid) ??
      jwks.keys?.[0];
    if (!jwk) return null;

    const algorithm =
      header.alg === "RS256"
        ? { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }
        : { name: "ECDSA", namedCurve: "P-256" };
    const verifyAlg =
      header.alg === "RS256"
        ? { name: "RSASSA-PKCS1-v1_5" }
        : { name: "ECDSA", hash: "SHA-256" };

    const cryptoKey = await crypto.subtle.importKey(
      "jwk",
      jwk,
      algorithm,
      false,
      ["verify"]
    );
    const valid = await crypto.subtle.verify(
      verifyAlg,
      cryptoKey,
      signatureBytes as BufferSource,
      signingInput
    );
    return valid ? payload : null;
  }

  return null;
}

export default {
  async fetch(
    request: Request,
    env: Env,
    _ctx?: ExecutionContext
  ): Promise<Response> {
    const origin = request.headers.get("Origin");
    if (!isOriginAllowed(origin, env)) {
      return new Response(
        JSON.stringify({ error: "Forbidden: Origin not allowlisted" }),
        {
          status: 403,
          headers: { "Content-Type": "application/json" },
        }
      );
    }

    if (request.method === "OPTIONS") {
      return handleCorsPreflight(request, env);
    }

    try {
      const url = new URL(request.url);
      const path = url.pathname;

      if (!env.SUPABASE_JWT_SECRET && !env.JWKS_URL) {
        return errorResponse(
          "Service Unavailable: JWT verification is not configured",
          503,
          request,
          env
        );
      }

      const authHeader = request.headers.get("Authorization");
      if (!authHeader || !authHeader.startsWith("Bearer ")) {
        return errorResponse(
          "Unauthorized: Missing or malformed Bearer Token",
          401,
          request,
          env
        );
      }

      const token = authHeader.substring(7);
      const payload = await verifyAndDecodeJwt(token, env);

      if (!payload) {
        return errorResponse(
          "Unauthorized: Invalid or unverified JWT signature",
          401,
          request,
          env
        );
      }

      if (payload.exp && Date.now() >= payload.exp * 1000) {
        return errorResponse("Unauthorized: Token has expired", 401, request, env);
      }

      const userId = payload.sub;
      if (!userId) {
        return errorResponse(
          "Unauthorized: JWT token is missing 'sub' claim",
          401,
          request,
          env
        );
      }

      const tenantId = payload.tenant_id;
      if (!tenantId) {
        return errorResponse(
          "Bad Request: JWT token is missing 'tenant_id' claim",
          400,
          request,
          env
        );
      }

      let targetPath = "";
      if (path === "/chat/sessions") {
        targetPath = `/v1/tenants/${tenantId}/chat/sessions`;
      } else if (path.startsWith("/chat/sessions/") && path.endsWith("/messages")) {
        const sessionId = path.split("/")[3];
        targetPath = `/v1/tenants/${tenantId}/chat/sessions/${sessionId}/messages`;
      } else if (
        path.startsWith("/chat/sessions/") &&
        path.includes("/messages/") &&
        path.endsWith("/feedback")
      ) {
        const parts = path.split("/");
        const sessionId = parts[3];
        const messageId = parts[5];
        targetPath = `/v1/tenants/${tenantId}/chat/sessions/${sessionId}/messages/${messageId}/feedback`;
      } else if (path === "/search") {
        targetPath = `/v1/tenants/${tenantId}/search`;
      } else if (path === "/documents") {
        targetPath = `/v1/tenants/${tenantId}/documents`;
      } else if (path === "/documents/upload") {
        targetPath = `/v1/tenants/${tenantId}/documents`;
      } else if (path.startsWith("/documents/") && path.endsWith("/download")) {
        const docId = path.split("/")[2];
        targetPath = `/v1/tenants/${tenantId}/documents/${docId}/download-url`;
      } else {
        return errorResponse(
          "Not Found: Endpoint not supported by proxy gateway",
          404,
          request,
          env
        );
      }

      const targetUrl = `${env.RETRIEVER_API_URL}${targetPath}${url.search}`;

      const newHeaders = new Headers();
      const contentType = request.headers.get("content-type");
      if (contentType) newHeaders.set("content-type", contentType);
      const accept = request.headers.get("accept");
      if (accept) newHeaders.set("accept", accept);

      newHeaders.set("Authorization", `Bearer ${env.RETRIEVER_API_KEY}`);
      newHeaders.set("X-User-ID", userId);

      const apiResponse = await fetch(targetUrl, {
        method: request.method,
        headers: newHeaders,
        body: request.body,
      });

      const responseHeaders = new Headers(apiResponse.headers);
      setCorsHeaders(responseHeaders, request, env);

      return new Response(apiResponse.body, {
        status: apiResponse.status,
        statusText: apiResponse.statusText,
        headers: responseHeaders,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Unknown error";
      return errorResponse(`Internal Server Error: ${msg}`, 500, request, env);
    }
  },
};

function handleCorsPreflight(request: Request, env: Env): Response {
  const headers = new Headers();
  setCorsHeaders(headers, request, env);
  headers.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  headers.set(
    "Access-Control-Allow-Headers",
    "Content-Type, Authorization, X-Requested-With"
  );
  headers.set("Access-Control-Max-Age", "86400");

  return new Response(null, {
    status: 204,
    headers,
  });
}

function setCorsHeaders(headers: Headers, request: Request, env: Env): void {
  const origin = request.headers.get("Origin");
  if (origin && isOriginAllowed(origin, env)) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Access-Control-Allow-Credentials", "true");
    headers.set("Vary", "Origin");
  }
}

function errorResponse(
  message: string,
  status: number,
  request: Request,
  env: Env
): Response {
  const headers = new Headers({
    "Content-Type": "application/json",
  });
  setCorsHeaders(headers, request, env);
  return new Response(JSON.stringify({ error: message }), {
    status,
    headers,
  });
}

import assert from "node:assert/strict";
import test from "node:test";
import worker from "../src/index.ts";

const SECRET = "super-secret-hs256-test-key-at-least-32-bytes";

function toBase64Url(input) {
  const bytes =
    typeof input === "string" ? new TextEncoder().encode(input) : input;
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function signHs256Jwt(payload, secret) {
  const header = toBase64Url(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const body = toBase64Url(JSON.stringify(payload));
  const data = new TextEncoder().encode(`${header}.${body}`);
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", key, data));
  return `${header}.${body}.${toBase64Url(sig)}`;
}

const baseEnv = {
  RETRIEVER_API_URL: "http://localhost:8000",
  RETRIEVER_API_KEY: "ret_master_test_key",
  SUPABASE_JWT_SECRET: SECRET,
  ALLOWED_ORIGINS: "https://prateeq.in,http://localhost:3000",
};

test("rejects forged/unverified JWT with 401", async () => {
  const forged = await signHs256Jwt(
    {
      sub: "user_1",
      tenant_id: "tn_1",
      exp: Math.floor(Date.now() / 1000) + 300,
    },
    "wrong-secret"
  );
  const req = new Request("https://proxy.example/search", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${forged}`,
      Origin: "https://prateeq.in",
    },
  });
  const res = await worker.fetch(req, baseEnv);
  assert.equal(res.status, 401);
});

test("rejects non-allowlisted Origin with 403", async () => {
  const req = new Request("https://proxy.example/search", {
    method: "POST",
    headers: { Origin: "https://evil.attacker.example" },
  });
  const res = await worker.fetch(req, baseEnv);
  assert.equal(res.status, 403);
});

test("rejects purged /got/plans route with 404", async () => {
  const valid = await signHs256Jwt(
    {
      sub: "user_1",
      tenant_id: "tn_1",
      exp: Math.floor(Date.now() / 1000) + 300,
    },
    SECRET
  );
  const req = new Request("https://proxy.example/got/plans", {
    method: "GET",
    headers: {
      Authorization: `Bearer ${valid}`,
      Origin: "https://prateeq.in",
    },
  });
  const res = await worker.fetch(req, baseEnv);
  assert.equal(res.status, 404);
});

test("proxies valid HS256 JWT and injects RETRIEVER_API_KEY", async () => {
  const valid = await signHs256Jwt(
    {
      sub: "user_1",
      tenant_id: "tn_1",
      exp: Math.floor(Date.now() / 1000) + 300,
    },
    SECRET
  );
  const origFetch = globalThis.fetch;
  let capturedUrl = "";
  let capturedAuth = "";
  globalThis.fetch = async (input, init) => {
    capturedUrl = String(input);
    capturedAuth = new Headers(init?.headers).get("Authorization") ?? "";
    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  };

  try {
    const req = new Request("https://proxy.example/search", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${valid}`,
        Origin: "https://prateeq.in",
      },
      body: JSON.stringify({ query: "hello" }),
    });
    const res = await worker.fetch(req, baseEnv);
    assert.equal(res.status, 200);
    assert.equal(capturedUrl, "http://localhost:8000/v1/tenants/tn_1/search");
    assert.equal(capturedAuth, "Bearer ret_master_test_key");
  } finally {
    globalThis.fetch = origFetch;
  }
});

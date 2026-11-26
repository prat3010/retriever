import { describe, it, expect, vi, beforeEach } from "vitest";
import { api, ApiError } from "@/lib/api";
import { useAuthStore } from "@/store/auth";

describe("api client", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.setState({ adminKey: null });
    sessionStorage.clear();
  });

  it("throws ApiError(401) when no adminKey is configured", async () => {
    await expect(api.get("/v1/admin/tenants")).rejects.toThrow(ApiError);
    await expect(api.get("/v1/admin/tenants")).rejects.toMatchObject({
      status: 401,
    });
  });

  it("injects X-Admin-Master-Key and Content-Type for JSON requests", async () => {
    useAuthStore.getState().setKey("test-master-key");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ items: [] }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const res = await api.post("/v1/admin/tenants", { name: "Acme" });
    expect(res).toEqual({ items: [] });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0];
    expect(init.headers["X-Admin-Master-Key"]).toBe("test-master-key");
    expect(init.headers["Content-Type"]).toBe("application/json");
  });

  it("omits Content-Type for FormData uploads", async () => {
    useAuthStore.getState().setKey("test-master-key");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ ok: true }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const fd = new FormData();
    fd.append("file", new Blob(["hello"]), "test.txt");
    await api.post("/v1/admin/tenants/t1/documents", fd);

    const [, init] = fetchMock.mock.calls[0];
    expect(init.headers["X-Admin-Master-Key"]).toBe("test-master-key");
    expect(init.headers["Content-Type"]).toBeUndefined();
  });

  it("clears adminKey and redirects to /login on 401 response", async () => {
    useAuthStore.getState().setKey("expired-key");
    const originalLocation = window.location;
    Object.defineProperty(window, "location", {
      writable: true,
      value: { href: "http://localhost:3000/dashboard" },
    });

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        statusText: "Unauthorized",
        text: async () => "Invalid admin key",
      }),
    );

    await expect(api.get("/v1/admin/tenants")).rejects.toMatchObject({
      status: 401,
    });
    expect(useAuthStore.getState().adminKey).toBeNull();
    expect(window.location.href).toBe("/login");

    Object.defineProperty(window, "location", {
      writable: true,
      value: originalLocation,
    });
  });
});

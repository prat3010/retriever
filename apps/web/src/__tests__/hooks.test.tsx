import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useTenants, useCreateTenant } from "@/hooks/use-tenants";
import { useDocuments } from "@/hooks/use-documents";
import { useAuthStore } from "@/store/auth";

function createWrapper() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return function Wrapper({ children }: { children: React.ReactNode }) {
    return React.createElement(QueryClientProvider, { client: qc }, children);
  };
}

describe("dashboard data hooks", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.getState().setKey("admin-key-123");
  });

  it("useTenants fetches paginated tenants list", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          items: [{ tenantId: "t1", name: "Tenant One", status: "active", tier: "pro", createdAt: "2026-01-01" }],
          total: 1,
        }),
      }),
    );

    const { result } = renderHook(() => useTenants(), { wrapper: createWrapper() });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.items[0].tenantId).toBe("t1");
  });

  it("useDocuments skips fetch when tenantId is undefined and fetches when provided", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => [{ documentId: "d1", filename: "spec.pdf", fileSize: 1024, mimeType: "application/pdf", status: "ready", createdAt: "", updatedAt: "" }],
    });
    vi.stubGlobal("fetch", fetchMock);

    const { result: disabledResult } = renderHook(() => useDocuments(undefined), { wrapper: createWrapper() });
    expect(disabledResult.current.fetchStatus).toBe("idle");
    expect(fetchMock).not.toHaveBeenCalled();

    const { result: enabledResult } = renderHook(() => useDocuments("t1"), { wrapper: createWrapper() });
    await waitFor(() => expect(enabledResult.current.isSuccess).toBe(true));
    expect(enabledResult.current.data?.[0].filename).toBe("spec.pdf");
  });

  it("useCreateTenant posts payload to /v1/tenants", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ tenantId: "t2", name: "NewCo", status: "active", tier: "starter", createdAt: "" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const { result } = renderHook(() => useCreateTenant(), { wrapper: createWrapper() });
    const created = await result.current.mutateAsync({ name: "NewCo", tier: "starter" });
    expect(created.tenantId).toBe("t2");
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/v1/tenants"),
      expect.objectContaining({ method: "POST" }),
    );
  });
});

import { describe, it, expect, beforeEach } from "vitest";
import { useAuthStore } from "@/store/auth";

describe("useAuthStore", () => {
  beforeEach(() => {
    useAuthStore.setState({ adminKey: null });
    sessionStorage.clear();
  });

  it("reports unauthenticated when adminKey is null", () => {
    expect(useAuthStore.getState().isAuthenticated()).toBe(false);
  });

  it("persists key in sessionStorage on setKey and clears on clearKey", () => {
    useAuthStore.getState().setKey("ret_admin_secret");
    expect(useAuthStore.getState().isAuthenticated()).toBe(true);
    expect(sessionStorage.getItem("admin_key")).toBe("ret_admin_secret");

    useAuthStore.getState().clearKey();
    expect(useAuthStore.getState().isAuthenticated()).toBe(false);
    expect(useAuthStore.getState().adminKey).toBeNull();
    expect(sessionStorage.getItem("admin_key")).toBeNull();
  });
});

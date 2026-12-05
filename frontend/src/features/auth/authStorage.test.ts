import { describe, expect, it } from "vitest";
import { clearStoredSession, getAccessToken, getStoredUser, storeSession } from "./authStorage";

const user = {
  id: 1,
  email: "a@b.c",
  full_name: "Admin",
  company_id: 3,
  roles: ["ADMIN"],
  permissions: ["VIEW_STOCK"],
};

describe("authStorage", () => {
  it("round-trips a session with permissions", () => {
    storeSession("token-1", user);
    expect(getAccessToken()).toBe("token-1");
    expect(getStoredUser()).toEqual(user);
  });

  it("discards tampered user data", () => {
    localStorage.setItem("stockflow.user", JSON.stringify({ ...user, permissions: "ALL" }));
    expect(getStoredUser()).toBeNull();
    expect(localStorage.getItem("stockflow.user")).toBeNull();
  });

  it("clears the session", () => {
    storeSession("token-1", user);
    clearStoredSession();
    expect(getAccessToken()).toBeNull();
    expect(getStoredUser()).toBeNull();
  });
});

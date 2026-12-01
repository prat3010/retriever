import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

const API_BASE = (process.env.API_URL && !process.env.API_URL.startsWith("/"))
  ? process.env.API_URL
  : (process.env.NEXT_PUBLIC_API_URL && !process.env.NEXT_PUBLIC_API_URL.startsWith("/")
    ? process.env.NEXT_PUBLIC_API_URL
    : "http://localhost:8000");

export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;

  if (pathname.startsWith("/_next") || pathname.startsWith("/api")) {
    return NextResponse.next();
  }

  if (pathname === "/login") {
    return NextResponse.next();
  }

  const adminKey = request.cookies.get("admin_key")?.value;

  if (!adminKey) {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 3000);
    const res = await fetch(`${API_BASE}/v1/admin/verify-key`, {
      headers: { "X-Admin-Master-Key": adminKey },
      signal: controller.signal,
    });
    clearTimeout(timeoutId);

    if (!res.ok) {
      const response = NextResponse.redirect(new URL("/login", request.url));
      response.cookies.delete("admin_key");
      return response;
    }

    const response = NextResponse.next();
    response.cookies.set("admin_key", adminKey, {
      path: "/",
      maxAge: 86400,
      httpOnly: false,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
    });
    return response;
  } catch {
    return NextResponse.redirect(new URL("/login", request.url));
  }
}

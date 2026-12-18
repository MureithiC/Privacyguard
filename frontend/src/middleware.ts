import { NextResponse, type NextRequest } from "next/server";

// Checking is free; acting requires an account. Any /app route without a session cookie goes to
// sign-in and comes back afterwards. (The API enforces authentication independently.)
export function middleware(req: NextRequest) {
  if (!req.cookies.get("pg_session")) {
    const url = req.nextUrl.clone();
    url.pathname = "/login";
    url.search = `?next=${encodeURIComponent(req.nextUrl.pathname + req.nextUrl.search)}`;
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = { matcher: ["/app/:path*"] };

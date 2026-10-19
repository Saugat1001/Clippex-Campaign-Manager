import NextAuth from "next-auth"
import { authOptions, lastAuthError } from "@/lib/auth"
import { NextRequest } from "next/server"

const handler = NextAuth(authOptions)

async function handle(req: NextRequest, ctx: any) {
  const res = await handler(req, ctx)
  const location = res.headers.get("location")
  if (location && location.includes("error=OAuthCallback") && lastAuthError) {
    try {
      const url = new URL(location, req.url)
      if (!url.searchParams.has("details")) {
        url.searchParams.set("details", lastAuthError)
        res.headers.set("location", url.toString())
      }
    } catch {
      // ignore URL parse errors
    }
  }
  return res
}

export { handle as GET, handle as POST }

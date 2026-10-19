import { NextAuthOptions } from "next-auth"
import DiscordProvider from "next-auth/providers/discord"

const clientId = (process.env.DISCORD_CLIENT_ID || '1553928211052757103').trim().replace(/^["']|["']$/g, '')
const clientSecret = (process.env.DISCORD_CLIENT_SECRET || '8g9hfiXwXBf8e77ab2fgHMXpBwl4f7ax').trim().replace(/^["']|["']$/g, '')
const nextAuthSecret = (process.env.NEXTAUTH_SECRET || 'super-secret-clippex-key-123').trim().replace(/^["']|["']$/g, '')

export const authOptions: NextAuthOptions = {
  secret: nextAuthSecret,
  providers: [
    DiscordProvider({
      clientId,
      clientSecret,
      authorization: { params: { scope: 'identify guilds' } },
      checks: ["none"],
    }),
  ],
  cookies: {
    sessionToken: {
      name: `next-auth.session-token`,
      options: {
        httpOnly: true,
        sameSite: "lax",
        path: "/",
        secure: process.env.NODE_ENV === "production",
      },
    },
    callbackUrl: {
      name: `next-auth.callback-url`,
      options: {
        sameSite: "lax",
        path: "/",
        secure: process.env.NODE_ENV === "production",
      },
    },
    csrfToken: {
      name: `next-auth.csrf-token`,
      options: {
        httpOnly: true,
        sameSite: "lax",
        path: "/",
        secure: process.env.NODE_ENV === "production",
      },
    },
  },
  callbacks: {
    async jwt({ token, profile, account }) {
      if (account) {
        token.id = account.providerAccountId || token.sub
        if (account.access_token) token.accessToken = account.access_token
      } else if (!token.id && token.sub) {
        token.id = token.sub
      }
      
      const now = Date.now()
      const lastFetched = (token.guildsFetchedAt as number) || 0
      const shouldFetchGuilds = Boolean(token.accessToken && (!token.adminGuilds || now - lastFetched > 60000))

      if (shouldFetchGuilds) {
        try {
          const controller = new AbortController()
          const timer = setTimeout(() => controller.abort(), 3500)
          const res = await fetch('https://discord.com/api/users/@me/guilds', {
            headers: { Authorization: `Bearer ${token.accessToken}` },
            signal: controller.signal,
          });
          clearTimeout(timer)
          if (res.ok) {
            const guilds = await res.json();
            if (Array.isArray(guilds)) {
              // Store ONLY string IDs so the JWT cookie remains compact (< 500 bytes) and won't exceed browser limits
              const adminGuilds = guilds
                .filter(g => g.owner === true || (BigInt(g.permissions || 0) & BigInt(0x8)) === BigInt(0x8) || (BigInt(g.permissions || 0) & BigInt(0x20)) === BigInt(0x20))
                .map(g => g.id.toString());
              token.adminGuilds = adminGuilds;
              token.guildsFetchedAt = now;
            }
          }
        } catch (e) {
          // Non-blocking: fail quietly so login flow never crashes or hangs
          console.error("Non-fatal: failed or timed out fetching guilds in jwt", e);
        }
      }
      return token
    },
    async session({ session, token }) {
      if (token && session.user) {
        // @ts-ignore
        session.user.id = (token.id || token.sub) as string
        // @ts-ignore
        session.user.adminGuilds = token.adminGuilds || []
        
        session.user.name = token.name
        session.user.image = token.picture
      }
      return session
    },
  },
  pages: {
    signIn: "/",
    error: "/",
  },
}

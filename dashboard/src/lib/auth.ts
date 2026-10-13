import { NextAuthOptions } from "next-auth"
import DiscordProvider from "next-auth/providers/discord"

export const authOptions: NextAuthOptions = {
  providers: [
    DiscordProvider({
      clientId: process.env.DISCORD_CLIENT_ID!,
      clientSecret: process.env.DISCORD_CLIENT_SECRET!,
      authorization: { params: { scope: 'identify guilds' } },
    }),
  ],
  callbacks: {
    async jwt({ token, profile, account }) {
      if (account) {
        if (account.providerAccountId) token.id = account.providerAccountId
        if (account.access_token) token.accessToken = account.access_token
      }
      
      const now = Date.now()
      const lastFetched = (token.guildsFetchedAt as number) || 0
      const shouldFetchGuilds = Boolean(token.accessToken && (!token.adminGuilds || now - lastFetched > 30000))

      if (shouldFetchGuilds) {
        try {
          const res = await fetch('https://discord.com/api/users/@me/guilds', {
            headers: { Authorization: `Bearer ${token.accessToken}` },
          });
          if (res.ok) {
            const guilds = await res.json();
            if (Array.isArray(guilds)) {
              // Administrator (0x8), Manage Guild (0x20), or Owner
              const adminGuilds = guilds
                .filter(g => g.owner === true || (BigInt(g.permissions || 0) & BigInt(0x8)) === BigInt(0x8) || (BigInt(g.permissions || 0) & BigInt(0x20)) === BigInt(0x20))
                .map(g => ({ id: g.id, name: g.name, icon: g.icon }));
              token.adminGuilds = adminGuilds;
              token.guildsFetchedAt = now;
            }
          }
        } catch (e) {
          console.error("Failed to fetch user guilds", e);
        }
      }
      return token
    },
    async session({ session, token }) {
      if (token && session.user) {
        // @ts-ignore
        session.user.id = token.id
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
  },
}

import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClippersClient from '@/components/ClippersClient'

export const dynamic = 'force-dynamic'

export default async function ClippersPage() {
  // 1. Authenticate User
  const session = await getServerSession(authOptions)
  
  if (!session || !session.user) {
    return <LoginClient />
  }

  // 2. Authorize Admin dynamically
  // @ts-ignore
  const userAdminGuilds: string[] = session.user.adminGuilds || []
  
  if (userAdminGuilds.length === 0) {
    return <LoginClient error="no-admin-guilds" />
  }

  const validGuildSettings = await prisma.guild_settings.findMany({
    where: { guild_id: { in: userAdminGuilds.map(id => BigInt(id)) } }
  })

  if (validGuildSettings.length === 0) {
    return <LoginClient error="unauthorized" />
  }

  const activeGuildId = validGuildSettings[0].guild_id

  // 3. Fetch Leaderboard Data
  const clippers = await prisma.clippers.findMany({
    where: { guild_id: activeGuildId },
    orderBy: { current_score: 'desc' },
    take: 50
  })

  // Format data
  const formattedClippers = clippers.map(c => ({
    id: c.user_id.toString(),
    discordId: c.user_id.toString(),
    score: c.current_score || 0,
    wallet: c.solana_wallet || 'Not set',
    totalClips: 0 // Could fetch this from submissions table if needed
  }))

  return <ClippersClient 
    clippers={formattedClippers} 
    adminProfile={{ name: session.user.name || 'Admin', image: session.user.image || '' }}
  />
}

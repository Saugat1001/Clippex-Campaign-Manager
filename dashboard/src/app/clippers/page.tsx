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

  // 3. Fetch Leaderboard Data from Submissions
  const acceptedClips = await prisma.submissions.findMany({
    where: { guild_id: activeGuildId, status: 'accepted' },
    select: { user_id: true, user_name: true, current_views: true }
  })

  const userStats = new Map<string, { discordId: string; name: string; score: number; wallet: string; totalClips: number }>()

  for (const clip of acceptedClips) {
    const idStr = clip.user_id.toString()
    if (!userStats.has(idStr)) {
      userStats.set(idStr, {
        discordId: idStr,
        name: clip.user_name || idStr,
        score: 0,
        wallet: 'Not set',
        totalClips: 0
      })
    }
    const stats = userStats.get(idStr)!
    stats.totalClips += 1
    if (clip.current_views) {
      stats.score += Number(clip.current_views)
    }
  }

  // Convert to array and sort by score
  const formattedClippers = Array.from(userStats.values()).sort((a, b) => b.score - a.score).slice(0, 50)
  
  return <ClippersClient 
    clippers={formattedClippers.map(c => ({ id: c.discordId, ...c }))} 
    adminProfile={{ name: session.user.name || 'Admin', image: session.user.image || '' }}
  />
}

import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClippersClient from '@/components/ClippersClient'
import { getDiscordAvatars } from '@/lib/discord'

export const dynamic = 'force-dynamic'

export default async function ClippersPage({ searchParams }: { searchParams: Promise<{ [key: string]: string | undefined }> }) {
  // 1. Authenticate User
  const session = await getServerSession(authOptions)
  
  if (!session || !session.user) {
    return <LoginClient />
  }

  // 2. Authorize Admin dynamically
  // @ts-ignore
  let userAdminGuilds: { id: string, name: string, icon: string }[] = session.user.adminGuilds || []
  
  if (userAdminGuilds.length > 0 && typeof userAdminGuilds[0] === 'string') {
    // @ts-ignore
    userAdminGuilds = userAdminGuilds.map((id: string) => ({ id, name: "Server", icon: "" }))
  }

  if (userAdminGuilds.length === 0) {
    return <LoginClient error="no-admin-guilds" />
  }

  const guildIds = userAdminGuilds.map(g => BigInt(g.id))
  const validGuildSettings = await prisma.guild_settings.findMany({
    where: { guild_id: { in: guildIds } }
  })

  if (validGuildSettings.length === 0) {
    return <LoginClient error="unauthorized" />
  }

  const activeGuildSettingsIds = validGuildSettings.map(g => g.guild_id.toString())
  const activeCampaigns = userAdminGuilds.filter(g => activeGuildSettingsIds.includes(g.id))
  
  const params = await searchParams;
  const selectedGuildId = params.guild || activeCampaigns[0].id
  const activeGuildId = BigInt(selectedGuildId)
  const currentCampaign = activeCampaigns.find(c => c.id === selectedGuildId) || activeCampaigns[0]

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

  // Fetch Discord avatars for all clippers
  const clipperIds = formattedClippers.map(c => c.discordId)
  const avatars = await getDiscordAvatars(clipperIds)
  
  return <ClippersClient 
    clippers={formattedClippers.map(c => ({ id: c.discordId, avatar: avatars[c.discordId] || '', ...c }))} 
    adminProfile={{ name: session.user.name || 'Admin', image: session.user.image || '' }}
    activeCampaigns={activeCampaigns}
    currentCampaign={currentCampaign}
  />
}

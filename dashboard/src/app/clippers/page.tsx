import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClippersClient from '@/components/ClippersClient'
import { getDiscordAvatars } from '@/lib/discord'
import { getAuthorizedCampaigns } from '@/lib/campaigns'

export const dynamic = 'force-dynamic'

export default async function ClippersPage({ searchParams }: { searchParams: Promise<{ [key: string]: string | undefined }> }) {
  // 1. Authenticate User
  const session = await getServerSession(authOptions)
  
  if (!session || !session.user) {
    return <LoginClient />
  }

  // 2. Authorize Admin dynamically
  const params = await searchParams;
  const { activeCampaigns, currentCampaign, activeGuildId, error } = await getAuthorizedCampaigns(session, params.guild)

  if (error || !currentCampaign || !activeGuildId) {
    return <LoginClient error={error || "unauthorized"} />
  }

  // Fetch current season
  const guildSetting = await prisma.guild_settings.findUnique({
    where: { guild_id: activeGuildId },
    select: { current_season: true }
  })
  const currentSeason = guildSetting?.current_season || 1
  const isAllSeasons = params.season === 'all'
  const selectedSeasonNum = params.season && !isAllSeasons ? parseInt(params.season) : currentSeason
  const selectedSeason: number | 'all' = isAllSeasons ? 'all' : (isNaN(selectedSeasonNum) ? currentSeason : selectedSeasonNum)
  const availableSeasons = Array.from({ length: currentSeason }, (_, i) => currentSeason - i)

  const seasonCondition = selectedSeason === 'all' ? {} : { season: Number(selectedSeason) }

  // 3. Fetch Leaderboard Data from Submissions for selected season
  const acceptedClips = await prisma.submissions.findMany({
    where: { guild_id: activeGuildId, status: 'accepted', ...seasonCondition },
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
    currentSeason={currentSeason}
    selectedSeason={selectedSeason}
    availableSeasons={availableSeasons}
  />
}

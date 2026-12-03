import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClippersClient from '@/components/ClippersClient'
import { getDiscordAvatars } from '@/lib/discord'
import { getAuthorizedCampaigns } from '@/lib/campaigns'

export const dynamic = 'force-dynamic'

export default async function ClippersPage({ searchParams }: { searchParams: Promise<{ [key: string]: string | undefined }> }) {
  const params = await searchParams;

  // 1. Authenticate User
  const session = await getServerSession(authOptions)
  
  if (!session || !session.user) {
    return <LoginClient error={params.error} errorDetails={params.details || params.error_description || params.message} />
  }

  // 2. Authorize Admin dynamically
  const { activeCampaigns, currentCampaign, activeGuildId, error } = await getAuthorizedCampaigns(session, params.guild)

  if (error || !currentCampaign || !activeGuildId) {
    // @ts-ignore
    const userIdentifier = session.user.id || session.user.name || "Unknown Admin"
    return <LoginClient error={error || "unauthorized"} userId={userIdentifier} />
  }

  // Fetch current season and thresholds
  const guildSetting = await prisma.guild_settings.findUnique({
    where: { guild_id: activeGuildId },
    select: { current_season: true, min_views_threshold: true, min_total_views_threshold: true }
  })
  const currentSeason = guildSetting?.current_season || 1
  const minViewsThreshold = Number(guildSetting?.min_views_threshold || 0)
  const minTotalViewsThreshold = Number(guildSetting?.min_total_views_threshold || 0)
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

  const userStats = new Map<string, { discordId: string; name: string; score: number; rawViews: number; wallet: string; totalClips: number; qualifyingClips: number }>()

  for (const clip of acceptedClips) {
    const idStr = clip.user_id.toString()
    if (!userStats.has(idStr)) {
      userStats.set(idStr, {
        discordId: idStr,
        name: clip.user_name || idStr,
        score: 0,
        rawViews: 0,
        wallet: 'Not set',
        totalClips: 0,
        qualifyingClips: 0
      })
    }
    const stats = userStats.get(idStr)!
    stats.totalClips += 1
    const viewsNum = clip.current_views ? Number(clip.current_views) : 0
    stats.rawViews += viewsNum

    if (minViewsThreshold <= 0 || viewsNum >= minViewsThreshold) {
      stats.score += viewsNum
      if (viewsNum >= minViewsThreshold) {
        stats.qualifyingClips += 1
      }
    }
  }

  // Convert to array, filter by minTotalViewsThreshold if configured, and sort strictly by score
  const formattedClippers = Array.from(userStats.values())
    .filter(c => minTotalViewsThreshold <= 0 || c.score >= minTotalViewsThreshold)
    .sort((a, b) => b.score - a.score || b.rawViews - a.rawViews)
    .slice(0, 50)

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
    minViewsThreshold={minViewsThreshold}
    minTotalViewsThreshold={minTotalViewsThreshold}
  />
}

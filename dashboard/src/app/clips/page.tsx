import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClipsClient from '@/components/ClipsClient'
import { getAuthorizedCampaigns } from '@/lib/campaigns'

export const dynamic = 'force-dynamic'

export default async function ClipsPage({ searchParams }: { searchParams: Promise<{ [key: string]: string | undefined }> }) {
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

  // Fetch current season for this campaign
  const guildSetting = await prisma.guild_settings.findUnique({
    where: { guild_id: activeGuildId },
    select: { current_season: true, min_views_threshold: true }
  })
  const currentSeason = guildSetting?.current_season || 1
  const minViewsThreshold = Number(guildSetting?.min_views_threshold || 0)
  const isAllSeasons = params.season === 'all'
  const selectedSeasonNum = params.season && !isAllSeasons ? parseInt(params.season) : currentSeason
  const selectedSeason: number | 'all' = isAllSeasons ? 'all' : (isNaN(selectedSeasonNum) ? currentSeason : selectedSeasonNum)
  const availableSeasons = Array.from({ length: currentSeason }, (_, i) => currentSeason - i)

  const seasonCondition = selectedSeason === 'all' ? {} : { season: Number(selectedSeason) }

  // 3. Fetch All Clips for Selected Season
  const allClips = await prisma.submissions.findMany({
    where: { guild_id: activeGuildId, ...seasonCondition },
    orderBy: { created_at: 'desc' },
    select: { 
      id: true, 
      user_name: true, 
      platform: true, 
      url: true, 
      status: true, 
      current_views: true,
      created_at: true,
      reject_reason: true,
      season: true
    }
  })

  const formattedClips = allClips.map(clip => ({
    id: clip.id.toString(),
    name: clip.user_name || 'Unknown Clipper',
    platform: clip.platform.charAt(0).toUpperCase() + clip.platform.slice(1),
    url: clip.url,
    status: clip.status,
    views: clip.current_views ? clip.current_views.toString() : '0',
    date: clip.created_at ? clip.created_at.toLocaleDateString() : 'Unknown',
    rejectReason: clip.reject_reason,
    season: clip.season || 1
  }))

  return <ClipsClient 
    clips={formattedClips} 
    adminProfile={{ name: session.user.name || 'Admin', image: session.user.image || '' }}
    activeCampaigns={activeCampaigns}
    currentCampaign={currentCampaign}
    currentSeason={currentSeason}
    selectedSeason={selectedSeason}
    availableSeasons={availableSeasons}
    initialFilter={params.filter as 'all' | 'accepted' | 'pending' | 'rejected' | undefined}
    minViewsThreshold={minViewsThreshold}
  />
}

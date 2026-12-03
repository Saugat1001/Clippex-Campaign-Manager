import { prisma } from '@/lib/prisma'
import DashboardClient from '@/components/DashboardClient'
import LoginClient from '@/components/LoginClient'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import { getAuthorizedCampaigns } from '@/lib/campaigns'

export const dynamic = 'force-dynamic'

export default async function Page({ searchParams }: { searchParams: Promise<{ [key: string]: string | undefined }> }) {
  const params = await searchParams;

  // 1. Authenticate User
  const session = await getServerSession(authOptions)
  
  if (!session || !session.user) {
    return <LoginClient error={params.error} errorDetails={params.details || params.error_description || params.message} />
  }

  // 2. Authorize Admin and Resolve Campaigns
  const { activeCampaigns, currentCampaign, activeGuildId, error } = await getAuthorizedCampaigns(session, params.guild)

  if (error || !currentCampaign || !activeGuildId) {
    // @ts-ignore
    const userIdentifier = session.user.id || session.user.name || "Unknown Admin"
    return <LoginClient error={error || "unauthorized"} userId={userIdentifier} />
  }

  // Fetch current season and thresholds for this campaign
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

  // Fetch total accepted clips for selected season
  const totalAcceptedClips = await prisma.submissions.count({
    where: { status: 'accepted', guild_id: activeGuildId, ...seasonCondition }
  })

  // Fetch pending review queue count for selected season
  const pendingReviewQueue = await prisma.submissions.count({
    where: { status: 'pending', guild_id: activeGuildId, ...seasonCondition }
  })

  // Calculate total campaign views and views over time for selected season (filtered by per-clip and per-clipper thresholds)
  const acceptedClips = await prisma.submissions.findMany({
    where: { status: 'accepted', guild_id: activeGuildId, ...seasonCondition },
    select: { user_id: true, current_views: true, created_at: true }
  })
  
  const perClipperTotals = new Map<string, bigint>()
  const perClipperClips = new Map<string, Array<{ views: bigint; createdAt: Date | null }>>()

  for (const clip of acceptedClips) {
    if (!clip.current_views) continue
    if (minViewsThreshold <= 0 || clip.current_views >= BigInt(minViewsThreshold)) {
      const uid = clip.user_id.toString()
      perClipperTotals.set(uid, (perClipperTotals.get(uid) ?? BigInt(0)) + clip.current_views)
      const list = perClipperClips.get(uid) ?? []
      list.push({ views: clip.current_views, createdAt: clip.created_at })
      perClipperClips.set(uid, list)
    }
  }

  const dateViews: Record<string, number> = {}
  let totalViews = BigInt(0)
  for (const [uid, userTotal] of perClipperTotals.entries()) {
    if (minTotalViewsThreshold <= 0 || userTotal >= BigInt(minTotalViewsThreshold)) {
      totalViews += userTotal
      for (const item of perClipperClips.get(uid) ?? []) {
        if (item.createdAt) {
          const dateStr = item.createdAt.toISOString().split('T')[0]
          dateViews[dateStr] = (dateViews[dateStr] || 0) + Number(item.views)
        }
      }
    }
  }

  // Sort chronologically and format dates for the chart (Cumulative)
  let cumulativeViews = 0;
  const chartData = Object.entries(dateViews)
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([dateStr, value]) => {
      cumulativeViews += value;
      const d = new Date(dateStr);
      const name = d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
      return { name, value: cumulativeViews };
    })
  
  // Format views (e.g. 1.2M, 340k)
  const formatViews = (views: bigint) => {
    const num = Number(views)
    if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M'
    if (num >= 1000) return (num / 1000).toFixed(1) + 'k'
    return num.toString()
  }

  // Fetch 5 most recent submissions for selected season
  const recent = await prisma.submissions.findMany({
    where: { status: 'pending', guild_id: activeGuildId, ...seasonCondition },
    orderBy: { created_at: 'desc' },
    take: 5
  })
  
  const recentSubmissions = recent.map(clip => {
    const diffMs = Date.now() - (clip.created_at?.getTime() || Date.now())
    const diffMins = Math.floor(diffMs / 60000)
    let timeStr = `${diffMins}m ago`
    if (diffMins > 60) {
      const diffHours = Math.floor(diffMins / 60)
      timeStr = `${diffHours}h ago`
    }
    
    return {
      id: clip.id.toString(),
      name: clip.user_name || 'Unknown',
      platform: clip.platform.charAt(0).toUpperCase() + clip.platform.slice(1),
      time: timeStr,
      views: clip.current_views ? formatViews(clip.current_views) : '0',
      url: clip.url
    }
  })

  return (
    <DashboardClient 
      totalCampaignViews={formatViews(totalViews)}
      totalAcceptedClips={totalAcceptedClips}
      pendingReviewQueue={pendingReviewQueue}
      recentSubmissions={recentSubmissions}
      chartData={chartData}
      adminProfile={{ name: session.user.name || 'Admin', image: session.user.image || '' }}
      activeCampaigns={activeCampaigns}
      currentCampaign={currentCampaign}
      currentSeason={currentSeason}
      selectedSeason={selectedSeason}
      availableSeasons={availableSeasons}
      minViewsThreshold={minViewsThreshold}
      minTotalViewsThreshold={minTotalViewsThreshold}
    />
  )
}

import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClipperDetailClient from '@/components/ClipperDetailClient'
import { getDiscordAvatarUrl } from '@/lib/discord'
import { getAuthorizedCampaigns } from '@/lib/campaigns'

export const dynamic = 'force-dynamic'

export default async function ClipperDetailPage({ params, searchParams }: { params: Promise<{ id: string }>, searchParams: Promise<{ [key: string]: string | undefined }> }) {
  const sp = await searchParams;

  // 1. Authenticate User
  const session = await getServerSession(authOptions)
  
  if (!session || !session.user) {
    return <LoginClient error={sp.error} />
  }

  // 2. Authorize Admin
  const { activeCampaigns, currentCampaign, activeGuildId, error } = await getAuthorizedCampaigns(session, sp.guild)

  if (error || !currentCampaign || !activeGuildId) {
    // @ts-ignore
    const userIdentifier = session.user.id || session.user.name || "Unknown Admin"
    return <LoginClient error={error || "unauthorized"} userId={userIdentifier} />
  }

  // 3. Get clipper's Discord ID from URL
  const resolvedParams = await params;
  const clipperId = BigInt(resolvedParams.id)

  // Fetch current season and threshold
  const guildSetting = await prisma.guild_settings.findUnique({
    where: { guild_id: activeGuildId },
    select: { current_season: true, min_views_threshold: true }
  })
  const currentSeason = guildSetting?.current_season || 1
  const minViewsThreshold = Number(guildSetting?.min_views_threshold || 0)
  const isAllSeasons = sp.season === 'all'
  const selectedSeasonNum = sp.season && !isAllSeasons ? parseInt(sp.season) : currentSeason
  const selectedSeason: number | 'all' = isAllSeasons ? 'all' : (isNaN(selectedSeasonNum) ? currentSeason : selectedSeasonNum)
  const availableSeasons = Array.from({ length: currentSeason }, (_, i) => currentSeason - i)

  // 4. Fetch all submissions by this clipper for this guild
  const clipperSubmissions = await prisma.submissions.findMany({
    where: { guild_id: activeGuildId, user_id: clipperId },
    orderBy: { created_at: 'desc' },
    select: {
      id: true,
      user_name: true,
      url: true,
      platform: true,
      status: true,
      current_views: true,
      views_at_submit: true,
      views_at_accept: true,
      reject_reason: true,
      created_at: true,
    }
  })

  // Get clipper name from first submission
  const clipperName = clipperSubmissions.length > 0 ? (clipperSubmissions[0].user_name || resolvedParams.id) : resolvedParams.id

  // Calculate stats
  const totalClips = clipperSubmissions.length
  const acceptedClips = clipperSubmissions.filter(c => c.status === 'accepted').length
  const pendingClips = clipperSubmissions.filter(c => c.status === 'pending').length
  const rejectedClips = clipperSubmissions.filter(c => c.status === 'rejected').length
  const totalViews = clipperSubmissions.reduce((sum, c) => sum + Number(c.current_views || 0), 0)
  const qualifyingViews = clipperSubmissions
    .filter(c => c.status === 'accepted' && (minViewsThreshold <= 0 || Number(c.current_views || 0) >= minViewsThreshold))
    .reduce((sum, c) => sum + Number(c.current_views || 0), 0)
  const qualifyingClips = clipperSubmissions
    .filter(c => c.status === 'accepted' && (minViewsThreshold <= 0 || Number(c.current_views || 0) >= minViewsThreshold)).length

  const formattedClips = clipperSubmissions.map(clip => ({
    id: clip.id.toString(),
    url: clip.url,
    platform: clip.platform.charAt(0).toUpperCase() + clip.platform.slice(1),
    status: clip.status,
    views: clip.current_views ? Number(clip.current_views).toLocaleString() : '0',
    viewsAtSubmit: clip.views_at_submit ? Number(clip.views_at_submit).toLocaleString() : '-',
    viewsAtAccept: clip.views_at_accept ? Number(clip.views_at_accept).toLocaleString() : '-',
    rejectReason: clip.reject_reason,
    date: clip.created_at ? clip.created_at.toLocaleDateString() : 'Unknown',
  }))

  // Fetch clipper avatar
  const clipperAvatar = await getDiscordAvatarUrl(resolvedParams.id) || ''

  return <ClipperDetailClient
    clipperName={clipperName}
    clipperId={resolvedParams.id}
    clipperAvatar={clipperAvatar}
    clips={formattedClips}
    stats={{ totalClips, acceptedClips, pendingClips, rejectedClips, totalViews, qualifyingViews, qualifyingClips }}
    adminProfile={{ name: session.user.name || 'Admin', image: session.user.image || '' }}
    activeCampaigns={activeCampaigns}
    currentCampaign={currentCampaign}
    currentSeason={currentSeason}
    selectedSeason={selectedSeason}
    minViewsThreshold={minViewsThreshold}
  />
}

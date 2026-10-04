import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClipperDetailClient from '@/components/ClipperDetailClient'
import { getDiscordAvatarUrl } from '@/lib/discord'

export const dynamic = 'force-dynamic'

export default async function ClipperDetailPage({ params, searchParams }: { params: Promise<{ id: string }>, searchParams: Promise<{ [key: string]: string | undefined }> }) {
  // 1. Authenticate User
  const session = await getServerSession(authOptions)
  
  if (!session || !session.user) {
    return <LoginClient />
  }

  // 2. Authorize Admin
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
  
  const sp = await searchParams;
  const selectedGuildId = sp.guild || activeCampaigns[0].id
  const activeGuildId = BigInt(selectedGuildId)
  const currentCampaign = activeCampaigns.find(c => c.id === selectedGuildId) || activeCampaigns[0]

  // 3. Get clipper's Discord ID from URL
  const resolvedParams = await params;
  const clipperId = BigInt(resolvedParams.id)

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
    stats={{ totalClips, acceptedClips, pendingClips, rejectedClips, totalViews }}
    adminProfile={{ name: session.user.name || 'Admin', image: session.user.image || '' }}
    activeCampaigns={activeCampaigns}
    currentCampaign={currentCampaign}
  />
}

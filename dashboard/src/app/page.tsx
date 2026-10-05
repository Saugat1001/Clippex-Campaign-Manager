import { prisma } from '@/lib/prisma'
import DashboardClient from '@/components/DashboardClient'
import LoginClient from '@/components/LoginClient'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"

export const dynamic = 'force-dynamic'

export default async function Page({ searchParams }: { searchParams: Promise<{ [key: string]: string | undefined }> }) {
  // 1. Authenticate User
  const session = await getServerSession(authOptions)
  
  if (!session || !session.user) {
    return <LoginClient />
  }

  // 2. Authorize Admin
  // @ts-ignore
  let userAdminGuilds: { id: string, name: string, icon: string }[] = session.user.adminGuilds || []
  
  // Backward compatibility: If the session has strings instead of objects
  if (userAdminGuilds.length > 0 && typeof userAdminGuilds[0] === 'string') {
    // @ts-ignore
    userAdminGuilds = userAdminGuilds.map((id: string) => ({ id, name: "Server", icon: "" }))
  }

  if (userAdminGuilds.length === 0) {
    return <LoginClient error="unauthorized" userId="No Admin Guilds" />
  }

  // Fetch valid guilds from the database that the user is an admin of
  const guildIds = userAdminGuilds.map(g => BigInt(g.id))
  const validGuildSettings = await prisma.guild_settings.findMany({
    where: {
      guild_id: { in: guildIds }
    }
  })

  if (validGuildSettings.length === 0) {
    return <LoginClient error="unauthorized" userId="No Active Bot Campaign Found" />
  }

  const activeGuildSettingsIds = validGuildSettings.map(g => g.guild_id.toString())
  const activeCampaigns = userAdminGuilds.filter(g => activeGuildSettingsIds.includes(g.id))
  
  // Use selected guild from URL or the first valid guild
  const params = await searchParams;
  const selectedGuildId = params.guild || activeCampaigns[0].id
  const activeGuildId = BigInt(selectedGuildId)
  const currentCampaign = activeCampaigns.find(c => c.id === selectedGuildId) || activeCampaigns[0]

  // Fetch total accepted clips
  const totalAcceptedClips = await prisma.submissions.count({
    where: { status: 'accepted', guild_id: activeGuildId }
  })

  // Fetch pending review queue count
  const pendingReviewQueue = await prisma.submissions.count({
    where: { status: 'pending', guild_id: activeGuildId }
  })

  // Calculate total campaign views and views over time
  const acceptedClips = await prisma.submissions.findMany({
    where: { status: 'accepted', guild_id: activeGuildId },
    select: { current_views: true, created_at: true }
  })
  
  const dateViews: Record<string, number> = {}
  let totalViews = BigInt(0)
  for (const clip of acceptedClips) {
    if (clip.current_views) {
      totalViews += clip.current_views
      if (clip.created_at) {
        // Group by YYYY-MM-DD for correct sorting
        const dateStr = clip.created_at.toISOString().split('T')[0]
        dateViews[dateStr] = (dateViews[dateStr] || 0) + Number(clip.current_views)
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

  // Fetch 5 most recent submissions
  const recent = await prisma.submissions.findMany({
    where: { status: 'pending', guild_id: activeGuildId },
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
    />
  )
}

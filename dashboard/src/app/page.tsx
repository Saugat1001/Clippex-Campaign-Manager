import { prisma } from '@/lib/prisma'
import DashboardClient from '@/components/DashboardClient'

export const dynamic = 'force-dynamic'

export default async function Page() {
  // Fetch total accepted clips
  const totalAcceptedClips = await prisma.submissions.count({
    where: { status: 'accepted' }
  })

  // Fetch pending review queue count
  const pendingReviewQueue = await prisma.submissions.count({
    where: { status: 'pending' }
  })

  // Calculate total campaign views
  const acceptedClips = await prisma.submissions.findMany({
    where: { status: 'accepted' },
    select: { current_views: true }
  })
  
  let totalViews = BigInt(0)
  for (const clip of acceptedClips) {
    if (clip.current_views) totalViews += clip.current_views
  }
  
  // Format views (e.g. 1.2M, 340k)
  const formatViews = (views: bigint) => {
    const num = Number(views)
    if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M'
    if (num >= 1000) return (num / 1000).toFixed(1) + 'k'
    return num.toString()
  }

  // Fetch 5 most recent submissions
  const recent = await prisma.submissions.findMany({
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
      views: clip.current_views ? formatViews(clip.current_views) : '0'
    }
  })

  return (
    <DashboardClient 
      totalCampaignViews={formatViews(totalViews)}
      totalAcceptedClips={totalAcceptedClips}
      pendingReviewQueue={pendingReviewQueue}
      recentSubmissions={recentSubmissions}
    />
  )
}

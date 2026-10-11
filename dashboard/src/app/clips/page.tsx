import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClipsClient from '@/components/ClipsClient'
import { getAuthorizedCampaigns } from '@/lib/campaigns'

export const dynamic = 'force-dynamic'

export default async function ClipsPage({ searchParams }: { searchParams: Promise<{ [key: string]: string | undefined }> }) {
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

  // 3. Fetch All Clips
  const allClips = await prisma.submissions.findMany({
    where: { guild_id: activeGuildId },
    orderBy: { created_at: 'desc' },
    select: { 
      id: true, 
      user_name: true, 
      platform: true, 
      url: true, 
      status: true, 
      current_views: true,
      created_at: true,
      reject_reason: true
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
    rejectReason: clip.reject_reason
  }))

  return <ClipsClient 
    clips={formattedClips} 
    adminProfile={{ name: session.user.name || 'Admin', image: session.user.image || '' }}
    activeCampaigns={activeCampaigns}
    currentCampaign={currentCampaign}
  />
}

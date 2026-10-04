import { prisma } from '@/lib/prisma'
import { getServerSession } from "next-auth/next"
import { authOptions } from "@/lib/auth"
import LoginClient from '@/components/LoginClient'
import ClipsClient from '@/components/ClipsClient'

export const dynamic = 'force-dynamic'

export default async function ClipsPage({ searchParams }: { searchParams: Promise<{ [key: string]: string | undefined }> }) {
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

import { prisma } from '@/lib/prisma'
import { Session } from 'next-auth'

export interface Campaign {
  id: string
  name: string
  icon: string
}

export interface AuthorizedCampaignsResult {
  activeCampaigns: Campaign[]
  currentCampaign: Campaign | null
  activeGuildId: bigint | null
  error?: 'unauthenticated' | 'unauthorized' | 'no-campaigns'
}

export async function getAuthorizedCampaigns(
  session: Session | null,
  selectedGuildParam?: string
): Promise<AuthorizedCampaignsResult> {
  if (!session || !session.user) {
    return { activeCampaigns: [], currentCampaign: null, activeGuildId: null, error: 'unauthenticated' }
  }

  // @ts-ignore
  const userId = session.user.id as string | undefined
  // @ts-ignore
  let userAdminGuilds: { id: string; name: string; icon: string }[] = session.user.adminGuilds || []
  if (userAdminGuilds.length > 0 && typeof userAdminGuilds[0] === 'string') {
    // @ts-ignore
    userAdminGuilds = userAdminGuilds.map((id: string) => ({ id, name: "Server", icon: "" }))
  }

  // Fetch all configured campaigns from the database
  const allGuildSettings = await prisma.guild_settings.findMany({
    orderBy: { created_at: 'desc' }
  })

  if (allGuildSettings.length === 0) {
    return { activeCampaigns: [], currentCampaign: null, activeGuildId: null, error: 'no-campaigns' }
  }

  const adminGuildMap = new Map<string, { id: string; name: string; icon: string }>()
  for (const ug of userAdminGuilds) {
    adminGuildMap.set(ug.id, ug)
  }

  const authorizedList: Campaign[] = []
  const seenIds = new Set<string>()

  for (const gs of allGuildSettings) {
    const gIdStr = gs.guild_id.toString()
    if (seenIds.has(gIdStr)) continue
    seenIds.add(gIdStr)

    const userGuild = adminGuildMap.get(gIdStr)
    const name = gs.guild_name || userGuild?.name || `Campaign (${gIdStr})`
    let icon = ''
    const rawIcon = gs.guild_icon || userGuild?.icon
    if (rawIcon) {
      if (rawIcon.startsWith('http://') || rawIcon.startsWith('https://')) {
        icon = rawIcon
      } else {
        icon = `https://cdn.discordapp.com/icons/${gIdStr}/${rawIcon}.png`
      }
    }
    authorizedList.push({
      id: gIdStr,
      name,
      icon
    })
  }

  if (authorizedList.length === 0) {
    return { activeCampaigns: [], currentCampaign: null, activeGuildId: null, error: 'unauthorized' }
  }

  const selectedCampaign = authorizedList.find(c => c.id === selectedGuildParam) || authorizedList[0]

  return {
    activeCampaigns: authorizedList,
    currentCampaign: selectedCampaign,
    activeGuildId: BigInt(selectedCampaign.id)
  }
}

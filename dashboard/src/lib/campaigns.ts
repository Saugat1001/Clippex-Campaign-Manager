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

const SUPER_ADMIN_IDS = new Set<string>(['755012211877085225'])
if (process.env.SUPER_ADMIN_IDS) {
  process.env.SUPER_ADMIN_IDS.split(',').forEach(id => {
    const trimmed = id.trim()
    if (trimmed) SUPER_ADMIN_IDS.add(trimmed)
  })
}

export async function getAuthorizedCampaigns(
  session: Session | null,
  selectedGuildParam?: string
): Promise<AuthorizedCampaignsResult> {
  if (!session || !session.user) {
    return { activeCampaigns: [], currentCampaign: null, activeGuildId: null, error: 'unauthenticated' }
  }

  // @ts-ignore
  const userId = (session.user.id || session.user.sub) as string | undefined
  const isSuperAdmin = Boolean(userId && SUPER_ADMIN_IDS.has(userId.trim()))

  // @ts-ignore
  let userAdminGuilds: (string | { id: string; name?: string; icon?: string })[] = session.user.adminGuilds || []

  // Fetch all configured campaigns from the database
  let allGuildSettings: Awaited<ReturnType<typeof prisma.guild_settings.findMany>> = []
  try {
    allGuildSettings = await prisma.guild_settings.findMany({
      orderBy: { created_at: 'desc' }
    })
  } catch (dbErr) {
    console.error("Database connection error fetching campaigns:", dbErr)
  }

  if (allGuildSettings.length === 0) {
    return { activeCampaigns: [], currentCampaign: null, activeGuildId: null, error: 'no-campaigns' }
  }

  const adminGuildMap = new Map<string, { id: string; name: string; icon: string }>()
  for (const ug of userAdminGuilds) {
    if (typeof ug === 'string') {
      adminGuildMap.set(ug, { id: ug, name: "Server", icon: "" })
    } else if (ug && ug.id) {
      adminGuildMap.set(ug.id, { id: ug.id, name: ug.name || "Server", icon: ug.icon || "" })
    }
  }

  const authorizedList: Campaign[] = []
  const seenIds = new Set<string>()

  for (const gs of allGuildSettings) {
    const gIdStr = gs.guild_id.toString()
    if (seenIds.has(gIdStr)) continue

    const userGuild = adminGuildMap.get(gIdStr)
    let isAuthorized = isSuperAdmin || Boolean(userGuild)

    // Fallback: If not present in user's OAuth guild cache, verify directly via Discord Bot API for this specific server
    if (!isAuthorized && userId && process.env.DISCORD_TOKEN) {
      try {
        const res = await fetch(`https://discord.com/api/v10/guilds/${gIdStr}/members/${userId}`, {
          headers: { Authorization: `Bot ${process.env.DISCORD_TOKEN}` },
          next: { revalidate: 60 }
        })
        if (res.ok) {
          const member = await res.json()
          // Check 1: User has configured admin_role_id for this campaign
          if (gs.admin_role_id && Array.isArray(member.roles) && member.roles.includes(gs.admin_role_id.toString())) {
            isAuthorized = true
          }

          // Check 2: Check server owner or role administrator permissions
          if (!isAuthorized) {
            const guildRes = await fetch(`https://discord.com/api/v10/guilds/${gIdStr}`, {
              headers: { Authorization: `Bot ${process.env.DISCORD_TOKEN}` },
              next: { revalidate: 300 }
            })
            if (guildRes.ok) {
              const guildData = await guildRes.json()
              if (guildData.owner_id === userId) {
                isAuthorized = true
              } else if (Array.isArray(guildData.roles) && Array.isArray(member.roles)) {
                const memberRoleSet = new Set(member.roles)
                for (const role of guildData.roles) {
                  if (memberRoleSet.has(role.id) && role.permissions) {
                    const p = BigInt(role.permissions)
                    if ((p & BigInt(0x8)) === BigInt(0x8) || (p & BigInt(0x20)) === BigInt(0x20)) {
                      isAuthorized = true
                      break
                    }
                  }
                }
              }
            }
          }
        }
      } catch (err) {
        console.error(`Error checking permissions for guild ${gIdStr}:`, err)
      }
    }

    // Strictly authorize ONLY if user is verified as an admin for this specific campaign
    if (isAuthorized) {
      seenIds.add(gIdStr)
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

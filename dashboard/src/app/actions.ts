"use server"

import { prisma } from "@/lib/prisma"
import { revalidatePath } from "next/cache"
import { sendDiscordDM, deleteDiscordReviewMessage } from "@/lib/discord"

export async function acceptSubmission(submissionId: string) {
  try {
    const id = BigInt(submissionId)
    const sub = await prisma.submissions.findUnique({
      where: { id },
    })

    if (!sub) {
      return { success: false, error: "Submission not found" }
    }

    await prisma.submissions.update({
      where: { id },
      data: { status: 'accepted', updated_at: new Date(), reviewed_at: new Date() }
    })

    // Fetch guild settings to find review/admin channel
    const guildSettings = await prisma.guild_settings.findUnique({
      where: { guild_id: sub.guild_id }
    })

    // 1. Remove from Discord review channel if message ID exists
    const channelId = guildSettings?.admin_channel_id?.toString()
    const messageId = sub.admin_message_id?.toString()
    if (channelId && messageId) {
      await deleteDiscordReviewMessage(channelId, messageId)
    }

    // 2. Send Discord DM notification to the clipper
    const userId = sub.user_id.toString()
    await sendDiscordDM(
      userId,
      `✅ Your clip submission (${sub.url}) was **accepted**!`
    )

    revalidatePath('/')
    revalidatePath('/clips')
    revalidatePath('/clippers')
    return { success: true }
  } catch (error) {
    console.error("Failed to accept:", error)
    return { success: false, error: "Failed to accept submission" }
  }
}

export async function rejectSubmission(submissionId: string, reason: string = "Did not meet requirements") {
  try {
    const id = BigInt(submissionId)
    const sub = await prisma.submissions.findUnique({
      where: { id },
    })

    if (!sub) {
      return { success: false, error: "Submission not found" }
    }

    await prisma.submissions.update({
      where: { id },
      data: { status: 'rejected', reject_reason: reason, updated_at: new Date(), reviewed_at: new Date() }
    })

    // Fetch guild settings to find review/admin channel
    const guildSettings = await prisma.guild_settings.findUnique({
      where: { guild_id: sub.guild_id }
    })

    // 1. Remove from Discord review channel if message ID exists
    const channelId = guildSettings?.admin_channel_id?.toString()
    const messageId = sub.admin_message_id?.toString()
    if (channelId && messageId) {
      await deleteDiscordReviewMessage(channelId, messageId)
    }

    // 2. Send Discord DM notification to the clipper
    const userId = sub.user_id.toString()
    await sendDiscordDM(
      userId,
      `❌ Your clip submission (${sub.url}) was **rejected**.\n**Reason:** ${reason}`
    )

    revalidatePath('/')
    revalidatePath('/clips')
    revalidatePath('/clippers')
    return { success: true }
  } catch (error) {
    console.error("Failed to reject:", error)
    return { success: false, error: "Failed to reject submission" }
  }
}

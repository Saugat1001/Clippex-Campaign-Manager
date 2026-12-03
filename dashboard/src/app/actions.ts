"use server"

import { prisma } from "@/lib/prisma"
import { revalidatePath } from "next/cache"
import { sendDiscordDM, sendDiscordChannelMessage, deleteDiscordReviewMessage, updateDiscordChannelName } from "@/lib/discord"

/**
 * Recalculates campaign spent budget based on current season qualifying views
 * and updates Discord budget voice channel name and budget_finished status.
 */
export async function syncGuildBudget(guildId: bigint) {
  try {
    const gs = await prisma.guild_settings.findUnique({
      where: { guild_id: guildId },
      select: {
        budget_limit: true,
        budget_cpm: true,
        budget_currency: true,
        budget_channel_id: true,
        budget_finished: true,
        current_season: true,
        min_views_threshold: true,
        min_total_views_threshold: true,
      }
    });

    if (!gs || !gs.budget_channel_id || !gs.budget_limit || !gs.budget_cpm) {
      return;
    }

    const currentSeason = gs.current_season ?? 1;
    const threshold = Number(gs.min_views_threshold ?? 0);
    const totalThreshold = Number(gs.min_total_views_threshold ?? 0);

    const rows = await prisma.$queryRaw<Array<{ total_views: bigint | null }>>`
      WITH per_clipper AS (
        SELECT
          user_id,
          COALESCE(SUM(CASE WHEN ${threshold} <= 0 OR current_views >= ${threshold} THEN current_views ELSE 0 END), 0) AS clip_eligible_views
        FROM submissions
        WHERE guild_id = ${guildId}
          AND status = 'accepted'
          AND COALESCE(season, 1) = ${currentSeason}
        GROUP BY user_id
      )
      SELECT COALESCE(SUM(clip_eligible_views), 0)::bigint AS total_views
      FROM per_clipper
      WHERE clip_eligible_views > 0
        AND (${totalThreshold} <= 0 OR clip_eligible_views >= ${totalThreshold})
    `;

    const totalViews = Number(rows[0]?.total_views || 0);
    const limit = Number(gs.budget_limit);
    const cpm = Number(gs.budget_cpm);
    const curr = gs.budget_currency || "$";
    let spent = (totalViews / 1000.0) * cpm;

    if (spent < limit) {
      if (gs.budget_finished) {
        await prisma.guild_settings.update({
          where: { guild_id: guildId },
          data: { budget_finished: false }
        });
      }
    } else {
      spent = limit;
    }

    const spentStr = Math.round(spent).toLocaleString('en-US');
    const limitStr = Math.round(limit).toLocaleString('en-US');
    const newName = `💰 Budget (${curr}) : ${spentStr} / ${limitStr}`;

    await updateDiscordChannelName(gs.budget_channel_id.toString(), newName);
  } catch (err) {
    console.error("Error syncing guild budget from dashboard action:", err);
  }
}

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

    // Fetch guild settings to find review/admin channel and stats channel
    const guildSettings = await prisma.guild_settings.findUnique({
      where: { guild_id: sub.guild_id }
    })

    // 1. Remove from Discord review channel if message ID exists
    const channelId = guildSettings?.admin_channel_id?.toString()
    const messageId = sub.admin_message_id?.toString()
    if (channelId && messageId) {
      await deleteDiscordReviewMessage(channelId, messageId)
    }

    // 2. Send Discord DM notification to the clipper (if open)
    const userId = sub.user_id.toString()
    await sendDiscordDM(
      userId,
      `✅ Your clip submission (${sub.url}) was **accepted**!`
    )

    // 3. Post notification in stats channel for the clipper
    const statsChannelId = guildSettings?.stats_channel_id?.toString()
    if (statsChannelId) {
      await sendDiscordChannelMessage(
        statsChannelId,
        `<@${userId}>`,
        {
          title: "✅ Clip Submission Accepted",
          description: `<@${userId}> your clip submission has been accepted!\n\n**Link:** ${sub.url}`,
          color: 0x22c55e
        }
      )
    }

    // 4. Update Discord budget voice channel & unfreeze budget_finished if needed
    await syncGuildBudget(sub.guild_id);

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

    // 2. Send Discord DM notification to the clipper (if open)
    const userId = sub.user_id.toString()
    await sendDiscordDM(
      userId,
      `❌ Your clip submission (${sub.url}) was **rejected**.\n**Reason:** ${reason}`
    )

    // 3. Post notification in stats channel for the clipper
    const statsChannelId = guildSettings?.stats_channel_id?.toString()
    if (statsChannelId) {
      await sendDiscordChannelMessage(
        statsChannelId,
        `<@${userId}>`,
        {
          title: "❌ Clip Submission Rejected",
          description: `<@${userId}> your clip submission was **rejected**.\n\n**Reason:** ${reason}\n**Link:** ${sub.url}`,
          color: 0xef4444
        }
      )
    }

    // 4. Update Discord budget voice channel & unfreeze budget_finished if needed
    await syncGuildBudget(sub.guild_id);

    revalidatePath('/')
    revalidatePath('/clips')
    revalidatePath('/clippers')
    return { success: true }
  } catch (error) {
    console.error("Failed to reject:", error)
    return { success: false, error: "Failed to reject submission" }
  }
}


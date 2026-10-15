// Fetch Discord user avatar URL using the bot token
export async function getDiscordAvatarUrl(userId: string): Promise<string | null> {
  const botToken = process.env.DISCORD_TOKEN;
  if (!botToken) return null;

  try {
    const res = await fetch(`https://discord.com/api/v10/users/${userId}`, {
      headers: { Authorization: `Bot ${botToken}` },
      next: { revalidate: 3600 }, // Cache for 1 hour
    });

    if (!res.ok) return null;

    const user = await res.json();
    if (user.avatar) {
      const ext = user.avatar.startsWith('a_') ? 'gif' : 'png';
      return `https://cdn.discordapp.com/avatars/${userId}/${user.avatar}.${ext}?size=64`;
    }
    
    // Default Discord avatar
    const defaultIndex = Number((BigInt(userId) >> BigInt(22)) % BigInt(6));
    return `https://cdn.discordapp.com/embed/avatars/${defaultIndex}.png`;
  } catch {
    return null;
  }
}

// Batch fetch avatars for multiple user IDs
export async function getDiscordAvatars(userIds: string[]): Promise<Record<string, string>> {
  const results: Record<string, string> = {};
  
  // Fetch in parallel, max 10 at a time to avoid rate limits
  const batchSize = 10;
  for (let i = 0; i < userIds.length; i += batchSize) {
    const batch = userIds.slice(i, i + batchSize);
    const promises = batch.map(async (id) => {
      const url = await getDiscordAvatarUrl(id);
      if (url) results[id] = url;
    });
    await Promise.all(promises);
  }
  
  return results;
}

// Send a direct message to a Discord user using the bot token
export async function sendDiscordDM(userId: string, content: string): Promise<boolean> {
  const botToken = process.env.DISCORD_TOKEN;
  if (!botToken) return false;

  try {
    // 1. Create DM channel
    const channelRes = await fetch("https://discord.com/api/v10/users/@me/channels", {
      method: "POST",
      headers: {
        Authorization: `Bot ${botToken}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ recipient_id: userId }),
    });

    if (!channelRes.ok) {
      console.error("Failed to create DM channel:", await channelRes.text());
      return false;
    }

    const channel = await channelRes.json();
    const channelId = channel.id;

    // 2. Send message to DM channel
    const msgRes = await fetch(`https://discord.com/api/v10/channels/${channelId}/messages`, {
      method: "POST",
      headers: {
        Authorization: `Bot ${botToken}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ content }),
    });

    if (!msgRes.ok) {
      console.error("Failed to send DM:", await msgRes.text());
      return false;
    }

    return true;
  } catch (err) {
    console.error("Error sending Discord DM:", err);
    return false;
  }
}

// Delete review message from Discord review channel
export async function deleteDiscordReviewMessage(channelId: string, messageId: string): Promise<boolean> {
  const botToken = process.env.DISCORD_TOKEN;
  if (!botToken) return false;

  try {
    const res = await fetch(`https://discord.com/api/v10/channels/${channelId}/messages/${messageId}`, {
      method: "DELETE",
      headers: {
        Authorization: `Bot ${botToken}`,
      },
    });

    if (!res.ok && res.status !== 404) {
      console.error("Failed to delete Discord review message:", await res.text());
      return false;
    }

    return true;
  } catch (err) {
    console.error("Error deleting Discord review message:", err);
    return false;
  }
}

// Send a message to a Discord channel
export async function sendDiscordChannelMessage(
  channelId: string, 
  content: string, 
  embed?: Record<string, unknown>
): Promise<boolean> {
  const botToken = process.env.DISCORD_TOKEN;
  if (!botToken) return false;

  try {
    const body: Record<string, unknown> = { content };
    if (embed) {
      body.embeds = [embed];
    }
    const res = await fetch(`https://discord.com/api/v10/channels/${channelId}/messages`, {
      method: "POST",
      headers: {
        Authorization: `Bot ${botToken}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });

    if (!res.ok) {
      console.error("Failed to send Discord channel message:", await res.text());
      return false;
    }

    return true;
  } catch (err) {
    console.error("Error sending Discord channel message:", err);
    return false;
  }
}

// Update the name of a Discord channel (e.g. Budget Voice Channel tracker)
export async function updateDiscordChannelName(channelId: string, newName: string): Promise<boolean> {
  const botToken = process.env.DISCORD_TOKEN;
  if (!botToken) return false;

  try {
    const res = await fetch(`https://discord.com/api/v10/channels/${channelId}`, {
      method: "PATCH",
      headers: {
        Authorization: `Bot ${botToken}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ name: newName }),
    });

    if (!res.ok) {
      console.error("Failed to update Discord channel name:", await res.text());
      return false;
    }

    return true;
  } catch (err) {
    console.error("Error updating Discord channel name:", err);
    return false;
  }
}


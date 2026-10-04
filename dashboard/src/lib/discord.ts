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

export function getCampaignIconUrl(camp?: { id: string; icon?: string }): string | null {
  if (!camp || !camp.icon || camp.icon.trim() === '') return null;
  const icon = camp.icon.trim();
  if (icon.startsWith('http://') || icon.startsWith('https://')) {
    return icon;
  }
  return `https://cdn.discordapp.com/icons/${camp.id}/${icon}.png`;
}

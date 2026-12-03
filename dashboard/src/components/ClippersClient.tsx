"use client";
import React from 'react';
import Image from 'next/image';
import { LayoutDashboard, Users, Clock, LogOut, ChevronDown, Trophy, Wallet, Film } from 'lucide-react';
import { motion } from 'framer-motion';
import { signOut } from 'next-auth/react';
import { getCampaignIconUrl } from '@/lib/utils';

export interface ClippersProps {
  clippers: Array<{
    id: string;
    discordId: string;
    name: string;
    avatar: string;
    score: number;
    rawViews?: number;
    wallet: string;
    totalClips: number;
    qualifyingClips?: number;
  }>;
  adminProfile: { name: string; image: string };
  activeCampaigns: { id: string; name: string; icon: string }[];
  currentCampaign: { id: string; name: string; icon: string };
  currentSeason?: number;
  selectedSeason?: number | 'all';
  availableSeasons?: number[];
  minViewsThreshold?: number;
  minTotalViewsThreshold?: number;
}

export default function ClippersClient({ 
  clippers, 
  adminProfile, 
  activeCampaigns, 
  currentCampaign,
  currentSeason = 1,
  selectedSeason = 1,
  availableSeasons = [1],
  minViewsThreshold = 0,
  minTotalViewsThreshold = 0
}: ClippersProps) {
  const [isDropdownOpen, setIsDropdownOpen] = React.useState(false);
  return (
    <div className="flex min-h-screen bg-[#09090b] text-[#fafafa] font-sans overflow-hidden relative">
      
      {/* Soft Ambient Background Lighting */}
      <div className="absolute top-[-20%] left-[-10%] w-[50%] h-[50%] rounded-full bg-white/[0.03] blur-[120px] pointer-events-none z-0 hidden md:block"></div>
      <div className="absolute bottom-[-20%] right-[-10%] w-[50%] h-[50%] rounded-full bg-white/[0.02] blur-[120px] pointer-events-none z-0 hidden md:block"></div>

      {/* Sidebar */}
      <aside className="w-72 border-r border-[#27272a] bg-[#09090b]/80 backdrop-blur-2xl flex flex-col justify-between z-10">
        <div>
          <div className="h-24 flex items-center px-8 border-b border-[#27272a]">
            <Image src="/logo.png" alt="Clippex Logo" width={38} height={38} className="object-contain opacity-90" />
            <div className="ml-4">
              <span className="block font-semibold text-lg tracking-wide text-[#fafafa]">Clippex</span>
              <span className="block text-[11px] tracking-[0.15em] text-[#a1a1aa] uppercase font-medium">Manager</span>
            </div>
          </div>
          <nav className="p-6 space-y-2 mt-2">
            <a href={`/?guild=${currentCampaign.id}&season=${selectedSeason}`} className="flex items-center px-4 py-3 text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]/50 rounded-xl font-medium transition-all duration-300">
              <LayoutDashboard size={18} className="mr-3" /> Dashboard
            </a>
            <a href={`/clippers?guild=${currentCampaign.id}&season=${selectedSeason}`} className="flex items-center px-4 py-3 bg-[#fafafa] text-[#09090b] rounded-xl font-semibold transition-transform hover:scale-[1.02] shadow-md">
              <Users size={18} className="mr-3" /> Clippers
            </a>
            <a href={`/clips?guild=${currentCampaign.id}&season=${selectedSeason}`} className="flex items-center px-4 py-3 text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]/50 rounded-xl font-medium transition-all duration-300">
              <Film size={18} className="mr-3" /> All Clips
            </a>
          </nav>
        </div>
        <div className="p-5 border-t border-[#27272a] space-y-4">
          {/* Server Selector */}
          <div className="relative">
            <button 
              onClick={() => setIsDropdownOpen(!isDropdownOpen)}
              className="flex w-full items-center justify-between px-4 py-3 rounded-xl bg-[#18181b] border border-[#27272a] hover:border-[#3f3f46] transition-colors shadow-sm group"
            >
              <div className="flex items-center space-x-3 overflow-hidden">
                {getCampaignIconUrl(currentCampaign) ? (
                  <img 
                    src={getCampaignIconUrl(currentCampaign)!} 
                    className="w-7 h-7 rounded-lg object-cover" 
                    alt="Server Icon"
                    onError={(e) => {
                      e.currentTarget.style.display = 'none';
                      const fallback = e.currentTarget.parentElement?.querySelector('.current-icon-fallback') as HTMLElement;
                      if (fallback) fallback.style.display = 'flex';
                    }}
                  />
                ) : null}
                <div className={`w-7 h-7 rounded-lg bg-[#27272a] flex items-center justify-center current-icon-fallback ${getCampaignIconUrl(currentCampaign) ? 'hidden' : ''}`}>
                  <span className="text-[10px] font-bold text-[#fafafa]">{currentCampaign.name.substring(0,2).toUpperCase()}</span>
                </div>
                <span className="text-sm font-medium text-[#fafafa] truncate">{currentCampaign.name}</span>
              </div>
              <ChevronDown size={16} className="text-[#a1a1aa] group-hover:text-[#fafafa] transition-colors shrink-0" />
            </button>
            
            {isDropdownOpen && (
              <div className="absolute bottom-full mb-2 w-full bg-[#18181b] border border-[#27272a] rounded-xl overflow-hidden shadow-xl z-50">
                {activeCampaigns.map(campaign => (
                  <a 
                    key={campaign.id} 
                    href={`/clippers?guild=${campaign.id}`}
                    className={`flex items-center space-x-3 px-4 py-3 hover:bg-[#27272a] transition-colors ${campaign.id === currentCampaign.id ? 'bg-[#27272a]/50' : ''}`}
                  >
                    {getCampaignIconUrl(campaign) ? (
                      <img 
                        src={getCampaignIconUrl(campaign)!} 
                        className="w-6 h-6 rounded-md object-cover" 
                        alt="Server Icon"
                        onError={(e) => {
                          e.currentTarget.style.display = 'none';
                          const fallback = e.currentTarget.parentElement?.querySelector('.list-icon-fallback') as HTMLElement;
                          if (fallback) fallback.style.display = 'flex';
                        }}
                      />
                    ) : null}
                    <div className={`w-6 h-6 rounded-md bg-[#3f3f46] flex items-center justify-center list-icon-fallback ${getCampaignIconUrl(campaign) ? 'hidden' : ''}`}>
                      <span className="text-[9px] font-bold text-[#fafafa]">{campaign.name.substring(0,2).toUpperCase()}</span>
                    </div>
                    <span className="text-sm font-medium text-[#fafafa] truncate">{campaign.name}</span>
                  </a>
                ))}
              </div>
            )}
          </div>

          {/* Admin Profile */}
          <div className="flex items-center justify-between px-2 pt-1 pb-1">
            <div className="flex items-center space-x-3">
              {adminProfile.image ? (
                <Image src={adminProfile.image} alt={adminProfile.name} width={40} height={40} className="rounded-full border border-[#27272a]" />
              ) : (
                <div className="w-10 h-10 rounded-full bg-[#18181b] border border-[#27272a] flex items-center justify-center">
                  <span className="text-sm font-medium text-[#fafafa]">{adminProfile.name.substring(0,2).toUpperCase()}</span>
                </div>
              )}
              <div className="max-w-[120px] overflow-hidden">
                <p className="text-sm font-semibold text-[#fafafa] leading-tight truncate">{adminProfile.name}</p>
                <p className="text-xs text-[#a1a1aa] font-medium">Administrator</p>
              </div>
            </div>
            
            <button onClick={() => signOut()} className="text-[#a1a1aa] hover:text-[#f87171] transition-colors p-2 rounded-lg hover:bg-[#27272a]/50" title="Logout">
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col h-screen overflow-y-auto relative z-10 p-12 pt-16 max-w-[1200px] mx-auto w-full">
        <div className="mb-12 flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div>
            <div className="flex items-center space-x-3 mb-1.5">
              <h1 className="text-3xl font-bold tracking-tight text-[#fafafa]">{currentCampaign.name}</h1>
              <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-[#27272a] text-[#a1a1aa] border border-[#3f3f46]">
                {selectedSeason === 'all' ? 'All Seasons' : `Season ${selectedSeason}`}
              </span>
            </div>
            <p className="text-[#a1a1aa] text-sm">
              {selectedSeason === 'all' 
                ? '🌐 Leaderboard across all seasons' 
                : selectedSeason === currentSeason 
                  ? '🟢 Active Season Leaderboard' 
                  : `📁 Archived Season ${selectedSeason} Leaderboard`}
            </p>
            {(minViewsThreshold > 0 || minTotalViewsThreshold > 0) && (
              <div className="flex items-center flex-wrap gap-2 mt-2">
                {minViewsThreshold > 0 && (
                  <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    🎯 Per-Clip: ≥ {minViewsThreshold >= 1000 ? `${(minViewsThreshold / 1000).toFixed(0)}k` : minViewsThreshold} views
                  </span>
                )}
                {minTotalViewsThreshold > 0 && (
                  <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold bg-blue-500/10 text-blue-400 border border-blue-500/20">
                    🏆 Clipper Total: ≥ {minTotalViewsThreshold >= 1000 ? `${(minTotalViewsThreshold / 1000).toFixed(0)}k` : minTotalViewsThreshold} views
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Season Toggle Bar */}
          <div className="flex items-center space-x-1.5 bg-[#18181b] p-1.5 rounded-xl border border-[#27272a] shadow-sm">
            <span className="text-xs font-medium text-[#71717a] px-2">Season:</span>
            {availableSeasons && availableSeasons.map(s => (
              <a
                key={s}
                href={`/clippers?guild=${currentCampaign.id}&season=${s}`}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                  selectedSeason === s 
                    ? 'bg-[#fafafa] text-[#09090b] shadow-md scale-[1.02]' 
                    : 'text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]'
                }`}
              >
                Season {s} {s === currentSeason ? '🔥' : ''}
              </a>
            ))}
            <a
              href={`/clippers?guild=${currentCampaign.id}&season=all`}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                selectedSeason === 'all' 
                  ? 'bg-[#fafafa] text-[#09090b] shadow-md scale-[1.02]' 
                  : 'text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]'
              }`}
            >
              All Seasons
            </a>
          </div>
        </div>

        <div className="glass-panel p-2">
          {clippers.length === 0 ? (
            <div className="p-12 text-center text-[#a1a1aa]">No clippers found in this campaign yet.</div>
          ) : (
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#27272a]">
                  <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Rank</th>
                  <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Clipper Name</th>
                  <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">
                    {minViewsThreshold > 0 ? `Qualifying Views (≥${minViewsThreshold >= 1000 ? `${(minViewsThreshold / 1000).toFixed(0)}k` : minViewsThreshold})` : 'Score / Views'}
                  </th>
                  <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider text-right">Wallet</th>
                </tr>
              </thead>
              <tbody>
                {clippers.map((clipper, index) => (
                  <motion.tr 
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.3, delay: index * 0.05 }}
                    key={clipper.id} 
                    className="border-b border-[#27272a]/50 hover:bg-[#27272a]/30 transition-colors group cursor-pointer"
                    onClick={() => window.location.href = `/clippers/${clipper.discordId}?guild=${currentCampaign.id}`}
                  >
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="flex items-center space-x-2">
                        {index < 3 ? (
                          <Trophy size={16} className={index === 0 ? "text-yellow-400" : index === 1 ? "text-gray-400" : "text-amber-700"} />
                        ) : (
                          <span className="text-[#a1a1aa] font-medium text-sm w-4 text-center">{index + 1}</span>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="flex items-center space-x-3">
                        {clipper.avatar ? (
                          <img src={clipper.avatar} alt={clipper.name} className="w-8 h-8 rounded-full border border-[#3f3f46] object-cover" />
                        ) : (
                          <div className="w-8 h-8 rounded-full bg-[#27272a] border border-[#3f3f46] flex items-center justify-center text-xs font-medium">
                            {clipper.name.substring(0, 2).toUpperCase()}
                          </div>
                        )}
                        <div>
                          <span className="text-sm font-medium text-[#fafafa] block">{clipper.name}</span>
                          {minViewsThreshold > 0 && clipper.qualifyingClips !== undefined && (
                            <span className="text-[11px] text-[#71717a] block">
                              {clipper.qualifyingClips} of {clipper.totalClips} clips qualified
                            </span>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <div className="flex flex-col">
                        <span className="text-sm font-semibold text-[#fafafa] bg-[#27272a] px-3 py-1 rounded-full w-fit">
                          {clipper.score.toLocaleString()}
                        </span>
                        {minViewsThreshold > 0 && clipper.rawViews !== undefined && clipper.rawViews !== clipper.score && (
                          <span className="text-[11px] text-[#71717a] mt-1 pl-1">
                            {clipper.rawViews.toLocaleString()} total raw views
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-right text-sm text-[#a1a1aa] font-mono">
                      {clipper.wallet !== 'Not set' ? (
                        <div className="flex items-center justify-end space-x-2">
                          <Wallet size={14} />
                          <span>{clipper.wallet.substring(0, 6)}...{clipper.wallet.substring(clipper.wallet.length - 4)}</span>
                        </div>
                      ) : (
                        <span className="italic opacity-50">Not Set</span>
                      )}
                    </td>
                  </motion.tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </main>
    </div>
  );
}

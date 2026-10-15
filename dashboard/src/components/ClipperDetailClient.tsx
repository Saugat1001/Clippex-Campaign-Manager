"use client";
import React, { useState } from 'react';
import Image from 'next/image';
import { LayoutDashboard, Users, LogOut, ChevronDown, Film, ExternalLink, ArrowLeft, CheckCircle2, XCircle, Clock, Eye } from 'lucide-react';
import { motion } from 'framer-motion';
import { signOut } from 'next-auth/react';
import { getCampaignIconUrl } from '@/lib/utils';

export interface ClipperDetailProps {
  clipperName: string;
  clipperId: string;
  clipperAvatar: string;
  clips: Array<{
    id: string;
    url: string;
    platform: string;
    status: string;
    views: string;
    viewsAtSubmit: string;
    viewsAtAccept: string;
    rejectReason: string | null;
    date: string;
  }>;
  stats: {
    totalClips: number;
    acceptedClips: number;
    pendingClips: number;
    rejectedClips: number;
    totalViews: number;
    qualifyingViews?: number;
    qualifyingClips?: number;
  };
  adminProfile: { name: string; image: string };
  activeCampaigns: { id: string; name: string; icon: string }[];
  currentCampaign: { id: string; name: string; icon: string };
  currentSeason?: number;
  selectedSeason?: number | 'all';
  minViewsThreshold?: number;
}

export default function ClipperDetailClient({ 
  clipperName, 
  clipperId, 
  clipperAvatar, 
  clips, 
  stats, 
  adminProfile, 
  activeCampaigns, 
  currentCampaign,
  currentSeason = 1,
  selectedSeason = 1,
  minViewsThreshold = 0
}: ClipperDetailProps) {
  const [filter, setFilter] = useState<'all' | 'accepted' | 'pending' | 'rejected'>('all');
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);

  const filteredClips = clips.filter(clip => filter === 'all' || clip.status === filter);

  const formatViews = (views: number) => {
    if (views >= 1000000) return (views / 1000000).toFixed(1) + 'M';
    if (views >= 1000) return (views / 1000).toFixed(1) + 'k';
    return views.toString();
  };

  return (
    <div className="flex min-h-screen bg-[#09090b] text-[#fafafa] font-sans overflow-hidden relative">
      
      {/* Ambient Background */}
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
                    href={`/clippers/${clipperId}?guild=${campaign.id}`}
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
      <main className="flex-1 flex flex-col h-screen overflow-y-auto relative z-10 p-12 pt-16 max-w-[1400px] mx-auto w-full">
        
        {/* Back Button + Header */}
        <div className="mb-8">
          <a href={`/clippers?guild=${currentCampaign.id}`} className="inline-flex items-center text-sm text-[#a1a1aa] hover:text-[#fafafa] transition-colors mb-6 group">
            <ArrowLeft size={16} className="mr-2 group-hover:-translate-x-1 transition-transform" /> Back to Leaderboard
          </a>
          
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
            <div className="flex items-center space-x-5">
              <div className="w-16 h-16 rounded-2xl border border-[#3f3f46] flex items-center justify-center text-2xl font-bold text-[#fafafa] overflow-hidden">
                {clipperAvatar ? (
                  <img src={clipperAvatar} alt={clipperName} className="w-full h-full object-cover" />
                ) : (
                  <span>{clipperName.substring(0, 2).toUpperCase()}</span>
                )}
              </div>
              <div>
                <h1 className="text-3xl font-bold tracking-tight text-[#fafafa]">{clipperName}</h1>
                <p className="text-[#a1a1aa] text-sm mt-1">Clipper Profile — {currentCampaign.name}</p>
              </div>
            </div>
          </div>
        </div>

        {/* Stat Cards */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-8">
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 }}
            className="glass-panel p-5">
            <div className="flex items-center space-x-2 mb-2">
              <Film size={14} className="text-[#a1a1aa]" />
              <p className="text-xs text-[#a1a1aa] font-medium">Total Clips</p>
            </div>
            <p className="text-2xl font-bold text-[#fafafa]">{stats.totalClips}</p>
          </motion.div>

          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}
            className="glass-panel p-5">
            <div className="flex items-center space-x-2 mb-2">
              <CheckCircle2 size={14} className="text-green-400" />
              <p className="text-xs text-[#a1a1aa] font-medium">Accepted</p>
            </div>
            <p className="text-2xl font-bold text-green-400">{stats.acceptedClips}</p>
          </motion.div>

          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 }}
            className="glass-panel p-5">
            <div className="flex items-center space-x-2 mb-2">
              <Clock size={14} className="text-yellow-400" />
              <p className="text-xs text-[#a1a1aa] font-medium">Pending</p>
            </div>
            <p className="text-2xl font-bold text-yellow-400">{stats.pendingClips}</p>
          </motion.div>

          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}
            className="glass-panel p-5">
            <div className="flex items-center space-x-2 mb-2">
              <XCircle size={14} className="text-red-400" />
              <p className="text-xs text-[#a1a1aa] font-medium">Rejected</p>
            </div>
            <p className="text-2xl font-bold text-red-400">{stats.rejectedClips}</p>
          </motion.div>

          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.25 }}
            className="glass-panel p-5">
            <div className="flex items-center space-x-2 mb-2">
              <Eye size={14} className="text-[#a1a1aa]" />
              <p className="text-xs text-[#a1a1aa] font-medium">Total Raw Views</p>
            </div>
            <p className="text-2xl font-bold text-[#fafafa]">{formatViews(stats.totalViews)}</p>
          </motion.div>

          {minViewsThreshold > 0 && stats.qualifyingViews !== undefined && (
            <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3 }}
              className="glass-panel p-5 border-emerald-500/20 bg-emerald-500/[0.03]">
              <div className="flex items-center justify-between mb-2">
                <div className="flex items-center space-x-2">
                  <Eye size={14} className="text-emerald-400" />
                  <p className="text-xs text-emerald-400 font-medium">Qualifying Views</p>
                </div>
                <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-400 font-semibold">
                  ≥ {minViewsThreshold >= 1000 ? `${(minViewsThreshold / 1000).toFixed(0)}k` : minViewsThreshold}
                </span>
              </div>
              <p className="text-2xl font-bold text-emerald-400">{formatViews(stats.qualifyingViews)}</p>
              {stats.qualifyingClips !== undefined && (
                <p className="text-[11px] text-[#71717a] mt-1">{stats.qualifyingClips} clips qualified</p>
              )}
            </motion.div>
          )}
        </div>

        {/* Filter Bar */}
        <div className="flex items-center space-x-2 mb-6 bg-[#18181b] p-1.5 rounded-xl border border-[#27272a] w-fit">
          {(['all', 'accepted', 'pending', 'rejected'] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                filter === f 
                  ? 'bg-[#27272a] text-[#fafafa] shadow-sm' 
                  : 'text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]/50'
              }`}
            >
              {f.charAt(0).toUpperCase() + f.slice(1)}
            </button>
          ))}
        </div>

        {/* Clips Table */}
        <div className="glass-panel p-2 flex-1">
          {filteredClips.length === 0 ? (
            <div className="p-20 flex flex-col items-center justify-center text-center">
              <div className="w-16 h-16 rounded-2xl bg-[#27272a] flex items-center justify-center text-[#a1a1aa] mb-4">
                <Film size={24} />
              </div>
              <p className="text-[#fafafa] font-medium mb-1">No clips found</p>
              <p className="text-[#a1a1aa] text-sm">No '{filter}' clips for this clipper.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[900px]">
                <thead>
                  <tr className="border-b border-[#27272a]">
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Clip ID</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Platform</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Status</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider text-right">Current Views</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider text-right">Views at Submit</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Date</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider text-right">Link</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredClips.map((clip, index) => (
                    <motion.tr 
                      initial={{ opacity: 0, y: 10 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.2, delay: index * 0.03 > 0.5 ? 0 : index * 0.03 }}
                      key={clip.id} 
                      className="border-b border-[#27272a]/50 hover:bg-[#27272a]/30 transition-colors group"
                    >
                      <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-[#a1a1aa]">
                        #{clip.id}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <span className="text-sm text-[#fafafa]">{clip.platform}</span>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium border ${
                          clip.status === 'accepted' ? 'bg-green-500/10 text-green-400 border-green-500/20' :
                          clip.status === 'rejected' ? 'bg-red-500/10 text-red-400 border-red-500/20' :
                          'bg-yellow-500/10 text-yellow-400 border-yellow-500/20'
                        }`}>
                          {clip.status.charAt(0).toUpperCase() + clip.status.slice(1)}
                        </span>
                        {clip.status === 'rejected' && clip.rejectReason && (
                          <p className="text-[10px] text-red-400/70 mt-1 max-w-[200px] truncate" title={clip.rejectReason}>
                            Reason: {clip.rejectReason}
                          </p>
                        )}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-right">
                        <span className="text-sm font-semibold text-[#fafafa]">{clip.views}</span>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-right">
                        <span className="text-sm text-[#a1a1aa]">{clip.viewsAtSubmit}</span>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <span className="text-sm text-[#a1a1aa]">{clip.date}</span>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-right">
                        <a 
                          href={clip.url} 
                          target="_blank" 
                          rel="noopener noreferrer"
                          className="inline-flex items-center justify-center p-2 rounded-lg bg-[#18181b] border border-[#3f3f46] text-[#a1a1aa] hover:text-white hover:border-[#fafafa]/30 transition-all"
                          title="Watch Clip"
                        >
                          <ExternalLink size={16} />
                        </a>
                      </td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

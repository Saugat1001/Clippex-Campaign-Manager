"use client";
import React, { useState } from 'react';
import Image from 'next/image';
import { LayoutDashboard, Users, Clock, LogOut, ChevronDown, Film, ExternalLink, Filter, CheckCircle2, X } from 'lucide-react';
import { motion } from 'framer-motion';
import { signOut } from 'next-auth/react';
import { useRouter } from 'next/navigation';
import { acceptSubmission, rejectSubmission } from '@/app/actions';
import { getCampaignIconUrl } from '@/lib/utils';

export interface ClipsProps {
  clips: Array<{
    id: string;
    name: string;
    platform: string;
    url: string;
    status: string;
    views: string;
    date: string;
    rejectReason: string | null;
    season?: number;
  }>;
  adminProfile: { name: string; image: string };
  activeCampaigns: { id: string; name: string; icon: string }[];
  currentCampaign: { id: string; name: string; icon: string };
  currentSeason?: number;
  selectedSeason?: number | 'all';
  availableSeasons?: number[];
  initialFilter?: 'all' | 'accepted' | 'pending' | 'rejected';
  minViewsThreshold?: number;
}

export default function ClipsClient({ 
  clips, 
  adminProfile, 
  activeCampaigns, 
  currentCampaign,
  currentSeason = 1,
  selectedSeason = 1,
  availableSeasons = [1],
  initialFilter = 'all',
  minViewsThreshold = 0
}: ClipsProps) {
  const router = useRouter();
  const [filter, setFilter] = useState<'all' | 'accepted' | 'pending' | 'rejected'>(initialFilter);
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [rejectModal, setRejectModal] = useState<{ isOpen: boolean; clipId: string | null }>({ isOpen: false, clipId: null });
  const [rejectReason, setRejectReason] = useState("Did not meet requirements");
  const [actionLoading, setActionLoading] = useState<string | null>(null);

  const handleRejectConfirm = async () => {
    if (!rejectModal.clipId) return;
    try {
      setActionLoading(rejectModal.clipId);
      const res = await rejectSubmission(rejectModal.clipId, rejectReason);
      if (res.success) {
        setRejectModal({ isOpen: false, clipId: null });
        router.refresh();
      } else {
        alert(res.error || "Failed to reject clip");
      }
    } catch {
      alert("Error rejecting submission");
    } finally {
      setActionLoading(null);
    }
  };

  const handleAccept = async (clipId: string) => {
    try {
      setActionLoading(clipId);
      const res = await acceptSubmission(clipId);
      if (res.success) {
        router.refresh();
      } else {
        alert(res.error || "Failed to accept clip");
      }
    } catch {
      alert("Error accepting submission");
    } finally {
      setActionLoading(null);
    }
  };

  const filteredClips = clips.filter(clip => filter === 'all' || clip.status === filter);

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
            <a href={`/clippers?guild=${currentCampaign.id}&season=${selectedSeason}`} className="flex items-center px-4 py-3 text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]/50 rounded-xl font-medium transition-all duration-300">
              <Users size={18} className="mr-3" /> Clippers
            </a>
            <a href={`/clips?guild=${currentCampaign.id}&season=${selectedSeason}`} className="flex items-center px-4 py-3 bg-[#fafafa] text-[#09090b] rounded-xl font-semibold transition-transform hover:scale-[1.02] shadow-md">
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
                    href={`/clips?guild=${campaign.id}`}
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
        <div className="mb-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
          <div>
            <div className="flex items-center space-x-3 mb-1.5">
              <h1 className="text-3xl font-bold tracking-tight text-[#fafafa]">{currentCampaign.name}</h1>
              <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-[#27272a] text-[#a1a1aa] border border-[#3f3f46]">
                {selectedSeason === 'all' ? 'All Seasons' : `Season ${selectedSeason}`}
              </span>
            </div>
            <p className="text-[#a1a1aa] text-sm">
              {selectedSeason === 'all' 
                ? '🌐 Showing submissions across all seasons' 
                : selectedSeason === currentSeason 
                  ? '🟢 Showing active season clips only' 
                  : `📁 Showing archived Season ${selectedSeason} clips`}
            </p>
          </div>
          
          <div className="flex flex-wrap items-center gap-3">
            {/* Season Toggle Bar */}
            <div className="flex items-center space-x-1.5 bg-[#18181b] p-1.5 rounded-xl border border-[#27272a] shadow-sm">
              <span className="text-xs font-medium text-[#71717a] px-2">Season:</span>
              {availableSeasons && availableSeasons.map(s => (
                <a
                  key={s}
                  href={`/clips?guild=${currentCampaign.id}&season=${s}${filter !== 'all' ? `&filter=${filter}` : ''}`}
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
                href={`/clips?guild=${currentCampaign.id}&season=all${filter !== 'all' ? `&filter=${filter}` : ''}`}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                  selectedSeason === 'all' 
                    ? 'bg-[#fafafa] text-[#09090b] shadow-md scale-[1.02]' 
                    : 'text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]'
                }`}
              >
                All Seasons
              </a>
            </div>

            {/* Status Filter Tabs */}
            <div className="flex items-center space-x-1.5 bg-[#18181b] p-1.5 rounded-xl border border-[#27272a]">
              {(['all', 'accepted', 'pending', 'rejected'] as const).map((f) => (
                <button
                  key={f}
                  onClick={() => setFilter(f)}
                  className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                    filter === f 
                      ? 'bg-[#27272a] text-[#fafafa] shadow-sm' 
                      : 'text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]/50'
                  }`}
                >
                  {f.charAt(0).toUpperCase() + f.slice(1)}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="glass-panel p-2">
          {filteredClips.length === 0 ? (
            <div className="p-24 flex flex-col items-center justify-center text-center">
              <div className="w-16 h-16 rounded-2xl bg-[#27272a] flex items-center justify-center text-[#a1a1aa] mb-4">
                <Filter size={24} />
              </div>
              <p className="text-[#fafafa] font-medium mb-1">No clips found</p>
              <p className="text-[#a1a1aa] text-sm">There are no clips matching the '{filter}' status.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse min-w-[850px]">
                <thead>
                  <tr className="border-b border-[#27272a]">
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Clip ID</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Clipper Name</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Platform</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Status</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider">Date</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider text-right">Views</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider text-right">Link</th>
                    <th className="px-6 py-4 text-xs font-semibold text-[#a1a1aa] uppercase tracking-wider text-right">Actions</th>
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
                        <span className="text-sm font-medium text-[#fafafa]">{clip.name}</span>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <div className="flex items-center space-x-2">
                          <span className="text-sm text-[#a1a1aa]">{clip.platform}</span>
                          <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[#27272a] text-[#a1a1aa] border border-[#3f3f46]">
                            S{clip.season || 1}
                          </span>
                        </div>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium border ${
                          clip.status === 'accepted' ? 'bg-green-500/10 text-green-400 border-green-500/20' :
                          clip.status === 'rejected' ? 'bg-red-500/10 text-red-400 border-red-500/20' :
                          clip.status === 'withdrawn' ? 'bg-gray-500/10 text-gray-400 border-gray-500/20' :
                          'bg-yellow-500/10 text-yellow-400 border-yellow-500/20'
                        }`}>
                          {clip.status.charAt(0).toUpperCase() + clip.status.slice(1)}
                        </span>
                        {clip.rejectReason && (
                          <span className="block text-[11px] text-red-400/80 mt-1 max-w-[150px] truncate" title={clip.rejectReason}>
                            {clip.rejectReason}
                          </span>
                        )}
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap">
                        <span className="text-sm text-[#a1a1aa]">{clip.date}</span>
                      </td>
                      <td className="px-6 py-4 whitespace-nowrap text-right">
                        <span className="text-sm font-medium text-[#fafafa]">{Number(clip.views).toLocaleString()}</span>
                        {minViewsThreshold > 0 && clip.status === 'accepted' && (
                          Number(clip.views) >= minViewsThreshold ? (
                            <span className="block text-[10px] font-semibold text-emerald-400">
                              🎯 Payout Eligible
                            </span>
                          ) : (
                            <span className="block text-[10px] text-[#71717a]">
                              ⏳ Below {minViewsThreshold >= 1000 ? `${(minViewsThreshold / 1000).toFixed(0)}k` : minViewsThreshold}
                            </span>
                          )
                        )}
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
                      <td className="px-6 py-4 whitespace-nowrap text-right">
                        <div className="flex items-center justify-end space-x-2">
                          {clip.status === 'pending' ? (
                            <>
                              <button 
                                type="button"
                                disabled={actionLoading !== null}
                                onClick={() => handleAccept(clip.id)}
                                className="p-2 rounded-lg bg-[#18181b] border border-[#3f3f46] text-[#a1a1aa] hover:text-green-400 hover:border-green-500/40 hover:bg-green-500/10 transition-all disabled:opacity-50"
                                title="Accept Clip"
                              >
                                <CheckCircle2 size={16} />
                              </button>
                              <button 
                                type="button"
                                disabled={actionLoading !== null}
                                onClick={() => setRejectModal({ isOpen: true, clipId: clip.id })}
                                className="p-2 rounded-lg bg-[#18181b] border border-[#3f3f46] text-[#a1a1aa] hover:text-red-400 hover:border-red-500/40 hover:bg-red-500/10 transition-all disabled:opacity-50"
                                title="Reject Clip"
                              >
                                <X size={16} />
                              </button>
                            </>
                          ) : (
                            <span className="text-xs text-[#71717a] font-mono">Reviewed</span>
                          )}
                        </div>
                      </td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </main>

      {/* Reject Modal */}
      {rejectModal.isOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="bg-[#09090b] border border-[#27272a] rounded-2xl p-6 w-[400px] shadow-2xl">
            <h3 className="text-lg font-medium text-[#fafafa] mb-2">Reject Submission</h3>
            <p className="text-sm text-[#a1a1aa] mb-4">Provide a reason for rejection. This will be recorded on the submission.</p>
            <input 
              type="text" 
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              className="w-full bg-[#18181b] border border-[#3f3f46] rounded-xl px-4 py-2 text-sm text-[#fafafa] focus:outline-none focus:border-[#fafafa] transition-colors mb-6"
              placeholder="e.g., Watermark visible"
            />
            <div className="flex justify-end space-x-3">
              <button 
                type="button"
                onClick={() => setRejectModal({ isOpen: false, clipId: null })}
                disabled={actionLoading !== null}
                className="px-4 py-2 rounded-xl text-sm font-medium text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a] transition-colors disabled:opacity-50"
              >
                Cancel
              </button>
              <button 
                type="button"
                onClick={handleRejectConfirm}
                disabled={actionLoading !== null}
                className="px-4 py-2 rounded-xl text-sm font-medium bg-red-500 hover:bg-red-600 text-white transition-colors disabled:opacity-50"
              >
                {actionLoading === rejectModal.clipId ? "Rejecting..." : "Confirm Rejection"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

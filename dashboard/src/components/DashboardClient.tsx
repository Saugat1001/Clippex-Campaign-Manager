"use client";
import React from 'react';

import Image from 'next/image';
import { LayoutDashboard, Users, Clock, Settings, LogOut, ChevronRight, BarChart3, Film, CheckCircle2, ArrowUpRight, ChevronDown } from 'lucide-react';
import { motion } from 'framer-motion';
import AnalyticsChart from './AnalyticsChart';
import { signOut } from 'next-auth/react';
import { useRouter } from 'next/navigation';
import { acceptSubmission, rejectSubmission } from '@/app/actions';
import { getCampaignIconUrl } from '@/lib/utils';

export interface DashboardProps {
  totalCampaignViews: string;
  totalAcceptedClips: number;
  pendingReviewQueue: number;
  chartData: { name: string; value: number }[];
  adminProfile: { name: string; image: string };
  activeCampaigns: { id: string; name: string; icon: string }[];
  currentCampaign: { id: string; name: string; icon: string };
  recentSubmissions: Array<{
    id: string;
    name: string;
    platform: string;
    time: string;
    views: string;
    url: string;
  }>;
  currentSeason?: number;
  selectedSeason?: number | 'all';
  availableSeasons?: number[];
  minViewsThreshold?: number;
  minTotalViewsThreshold?: number;
}

export default function DashboardClient({ 
  totalCampaignViews, 
  totalAcceptedClips, 
  pendingReviewQueue, 
  recentSubmissions,
  chartData,
  adminProfile,
  activeCampaigns,
  currentCampaign,
  currentSeason = 1,
  selectedSeason = 1,
  availableSeasons = [1],
  minViewsThreshold = 0,
  minTotalViewsThreshold = 0
}: DashboardProps) {
  const router = useRouter();
  const [rejectModal, setRejectModal] = React.useState<{ isOpen: boolean; clipId: string | null }>({ isOpen: false, clipId: null });
  const [rejectReason, setRejectReason] = React.useState("Did not meet requirements");
  const [isDropdownOpen, setIsDropdownOpen] = React.useState(false);
  const [actionLoading, setActionLoading] = React.useState<string | null>(null);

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
    } catch (e) {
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
    } catch (e) {
      alert("Error accepting submission");
    } finally {
      setActionLoading(null);
    }
  };

  return (
    <div className="flex min-h-screen bg-[#09090b] text-[#fafafa] font-sans overflow-hidden relative">
      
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
            <a href={`/?guild=${currentCampaign.id}&season=${selectedSeason}`} className="flex items-center px-4 py-3 bg-[#fafafa] text-[#09090b] rounded-xl font-semibold transition-transform hover:scale-[1.02] shadow-md">
              <LayoutDashboard size={18} className="mr-3" /> Dashboard
            </a>
            <a href={`/clippers?guild=${currentCampaign.id}&season=${selectedSeason}`} className="flex items-center px-4 py-3 text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a]/50 rounded-xl font-medium transition-all duration-300">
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
                    href={`/?guild=${campaign.id}`}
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
      <main className="flex-1 flex flex-col h-screen overflow-y-auto relative z-10">
        
        {/* Dashboard Content */}
        <div className="p-12 pt-16 max-w-[1600px] w-full mx-auto">

          {/* Campaign Header & Season Toggle Bar */}
          <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 mb-8">
            <div>
              <div className="flex items-center space-x-3">
                <h1 className="text-2xl font-bold text-[#fafafa] tracking-tight">{currentCampaign.name}</h1>
                <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-[#27272a] text-[#a1a1aa] border border-[#3f3f46]">
                  {selectedSeason === 'all' ? 'All Seasons' : `Season ${selectedSeason}`}
                </span>
              </div>
              <p className="text-xs text-[#a1a1aa] mt-1">
                {selectedSeason === 'all'
                  ? '🌐 Combined All-Time History'
                  : selectedSeason === currentSeason
                    ? '🟢 Active Campaign Phase'
                    : '📁 Archived Season History'}
              </p>
            </div>

            {/* Season Toggle Bar - Always visible */}
            <div className="flex items-center space-x-1.5 bg-[#18181b] p-1.5 rounded-xl border border-[#27272a] shadow-sm">
              <span className="text-xs font-medium text-[#71717a] px-2.5">Season:</span>
              {availableSeasons && availableSeasons.map(s => (
                <a
                  key={s}
                  href={`/?guild=${currentCampaign.id}&season=${s}`}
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
                href={`/?guild=${currentCampaign.id}&season=all`}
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

          {/* Metric Cards */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8 mb-12">
            
            <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.1 }} 
              className="glass-panel p-6 md:p-8 group">
              <div className="flex justify-between items-start mb-6">
                <div className="w-12 h-12 rounded-xl bg-[#27272a] flex items-center justify-center text-[#fafafa] border border-[#3f3f46]">
                  <BarChart3 size={20} />
                </div>
                <span className="flex items-center text-xs font-medium px-3 py-1.5 bg-[#27272a] text-[#fafafa] rounded-full">
                  <ArrowUpRight size={14} className="mr-1" /> +14.2%
                </span>
              </div>
              <div>
                <div className="flex items-center justify-between mb-1 gap-2 flex-wrap">
                  <h3 className="text-[#a1a1aa] text-sm font-medium tracking-wide">Total Campaign Views</h3>
                  <div className="flex items-center gap-1.5 flex-wrap">
                    {minViewsThreshold > 0 && (
                      <span className="text-[10px] font-semibold tracking-wider uppercase px-2 py-0.5 rounded-md bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                        ≥ {minViewsThreshold >= 1000 ? `${(minViewsThreshold / 1000).toFixed(0)}k` : minViewsThreshold}/clip
                      </span>
                    )}
                    {minTotalViewsThreshold > 0 && (
                      <span className="text-[10px] font-semibold tracking-wider uppercase px-2 py-0.5 rounded-md bg-blue-500/10 text-blue-400 border border-blue-500/20">
                        ≥ {minTotalViewsThreshold >= 1000 ? `${(minTotalViewsThreshold / 1000).toFixed(0)}k` : minTotalViewsThreshold} total
                      </span>
                    )}
                  </div>
                </div>
                <p className="text-[2.75rem] font-semibold tracking-tight text-[#fafafa] leading-none">{totalCampaignViews}</p>
                {(minViewsThreshold > 0 || minTotalViewsThreshold > 0) && (
                  <p className="text-xs text-[#71717a] mt-2">
                    {[
                      minViewsThreshold > 0 ? `clips ≥ ${minViewsThreshold.toLocaleString()} views` : '',
                      minTotalViewsThreshold > 0 ? `clippers ≥ ${minTotalViewsThreshold.toLocaleString()} total views` : ''
                    ].filter(Boolean).join(' • ')}
                  </p>
                )}
              </div>
            </motion.div>
            
            <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.2 }}
              className="glass-panel p-8 group">
              <div className="flex justify-between items-start mb-6">
                <div className="w-12 h-12 rounded-xl bg-[#27272a] flex items-center justify-center text-[#fafafa] border border-[#3f3f46]">
                  <CheckCircle2 size={20} />
                </div>
              </div>
              <div>
                <h3 className="text-[#a1a1aa] text-sm font-medium tracking-wide mb-1">Total Accepted Clips</h3>
                <p className="text-[2.75rem] font-semibold tracking-tight text-[#fafafa] leading-none">{totalAcceptedClips.toLocaleString()}</p>
              </div>
            </motion.div>
            
            <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.3 }}
              className="glass-panel p-6 md:p-8 relative overflow-hidden group sm:col-span-2 lg:col-span-1">
              {/* Subtle highlight for the action card */}
              <div className="absolute inset-0 bg-gradient-to-br from-[#fafafa]/5 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-500"></div>
              
              <div className="flex justify-between items-start mb-6 relative z-10">
                <div className="w-12 h-12 rounded-xl bg-[#fafafa] flex items-center justify-center text-[#09090b]">
                  <Film size={20} />
                </div>
                <a 
                  href={`/clips?guild=${currentCampaign.id}&season=${selectedSeason}&filter=pending`}
                  className="flex items-center text-xs font-medium px-3 py-1.5 border border-[#fafafa]/20 text-[#fafafa] rounded-full bg-[#fafafa]/10 hover:bg-[#fafafa]/20 transition-colors"
                >
                  Action Required
                </a>
              </div>
              <div className="relative z-10">
                <h3 className="text-[#a1a1aa] text-sm font-medium tracking-wide mb-1">Pending Review Queue</h3>
                <div className="flex items-center justify-between">
                  <p className="text-[2.75rem] font-semibold tracking-tight text-[#fafafa] leading-none">{pendingReviewQueue}</p>
                  <a 
                    href={`/clips?guild=${currentCampaign.id}&season=${selectedSeason}&filter=pending`}
                    className="flex items-center justify-center w-10 h-10 rounded-full bg-[#27272a] border border-[#3f3f46] text-[#fafafa] group-hover:bg-[#fafafa] group-hover:text-[#09090b] transition-all duration-300"
                  >
                    <ChevronRight size={18} />
                  </a>
                </div>
              </div>
            </motion.div>

          </div>
          
          {/* Main Workspace Area */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.4 }} 
              className="lg:col-span-2 glass-panel p-10 flex flex-col items-center justify-center text-center min-h-[450px]">
              <div className="w-full flex justify-between items-center mb-6">
                <h3 className="text-lg md:text-xl font-medium text-[#fafafa] tracking-tight">Views Over Time</h3>
                <span className="text-xs text-[#a1a1aa] bg-[#27272a] px-3 py-1 rounded-full">Total Views</span>
              </div>
              <AnalyticsChart chartData={chartData} />
            </motion.div>
            
            <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, delay: 0.5 }}
              className="glass-panel p-8">
              <div className="flex items-center justify-between mb-8">
                <h3 className="font-medium text-lg text-[#fafafa] tracking-tight">Recent Submissions</h3>
                <a href={`/clips?guild=${currentCampaign.id}&season=${selectedSeason}`} className="text-xs font-medium text-[#a1a1aa] hover:text-[#fafafa] transition-colors">View All</a>
              </div>
              
              <div className="space-y-3">
                {recentSubmissions.map((clip) => (
                  <div key={clip.id} className="flex items-center justify-between p-3.5 rounded-xl hover:bg-[#27272a]/50 transition-colors group border border-transparent hover:border-[#3f3f46]">
                    <div className="flex items-center space-x-3.5">
                      <div className="w-10 h-10 rounded-lg bg-[#27272a] border border-[#3f3f46] flex items-center justify-center text-[#a1a1aa] group-hover:text-[#fafafa] transition-colors cursor-pointer" onClick={() => window.open(clip.url, '_blank')}>
                        <Film size={16} />
                      </div>
                      <div>
                        <div className="flex items-baseline space-x-2">
                          <p className="text-sm font-medium text-[#fafafa]">{clip.name}</p>
                          <p className="text-xs text-[#a1a1aa]">{clip.views} views</p>
                        </div>
                        <p className="text-[11px] text-[#a1a1aa] mt-0.5">{clip.platform} • {clip.time}</p>
                      </div>
                    </div>
                    
                    <div className="flex space-x-2">
                      <button 
                        type="button"
                        disabled={actionLoading !== null}
                        onClick={() => handleAccept(clip.id)}
                        className="w-8 h-8 rounded-lg bg-[#27272a] hover:bg-green-500/20 text-[#a1a1aa] hover:text-green-400 border border-[#3f3f46] hover:border-green-500/30 flex items-center justify-center transition-all disabled:opacity-50"
                        title="Accept Clip"
                      >
                        <CheckCircle2 size={16} />
                      </button>
                      <button 
                        type="button"
                        disabled={actionLoading !== null}
                        onClick={() => setRejectModal({ isOpen: true, clipId: clip.id })}
                        className="w-8 h-8 rounded-lg bg-[#27272a] hover:bg-red-500/20 text-[#a1a1aa] hover:text-red-400 border border-[#3f3f46] hover:border-red-500/30 flex items-center justify-center transition-all disabled:opacity-50"
                        title="Reject Clip"
                      >
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>
                      </button>
                    </div>
                  </div>
                ))}
                {recentSubmissions.length === 0 && (
                  <div className="text-center py-8">
                    <p className="text-[#a1a1aa] text-sm font-medium">No pending clips to review!</p>
                  </div>
                )}
              </div>
            </motion.div>
          </div>

        </div>
      </main>
    </div>
  );
}

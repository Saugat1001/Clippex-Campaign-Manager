/**
 * TypeScript Type Definitions for reel-scraper (v2.0.0)
 */

export interface TierAttempt {
  tier: 'json' | 'dom';
  status: 'success' | 'failed' | 'circuit_open';
  latencyMs: number;
  error?: string;
}

export interface ScrapeReelResult {
  shortcode: string;
  url: string;
  views: number | null;
  caption: string | null;
  method: 'json' | 'dom' | 'failed';
  tierAttempts: TierAttempt[];
  confidence: number;
  flagged: boolean;
  flagReason: string | null;
  scrapedAt: string;
  durationMs: number;
  success: boolean;
}

export interface TierCircuitStatus {
  state: 'CLOSED' | 'OPEN' | 'HALF_OPEN';
  failureRate: number;
  successRate: number;
  recentSamples: number;
  totalExecutions: number;
  totalSuccesses: number;
  totalFailures: number;
}

export interface ScrapeAccountResult {
  username: string;
  totalScraped: number;
  totalSuccess: number;
  totalFlagged: number;
  averageConfidence: number;
  totalViews: number;
  totalLikes: number;
  totalComments: number;
  averageViews: number;
  averageLikes: number;
  averageComments: number;
  engagementRate: number;
  circuitStatus: {
    json?: TierCircuitStatus;
    dom?: TierCircuitStatus;
    [tier: string]: TierCircuitStatus | undefined;
  };
  timestamp: string;
  durationMs: number;
  reels: ScrapeReelResult[];
  error?: string;
}

export interface ScrapeOptions {
  limit?: number | 'all';
  previousViews?: number | null;
  historicalStats?: Record<string, number>;
  browser?: any;
  page?: any;
  sanityOptions?: {
    minValidViews?: number;
    maxAllowedDropRatio?: number;
    dropCheckThreshold?: number;
  };
}

export interface ScraperInstance {
  config: Record<string, any>;
  circuitBreaker: any;
  getReelsForUsername(username: string, options?: ScrapeOptions): Promise<Array<{ shortcode: string; url: string }>>;
  scrapeReelStats(reelUrlOrShortcode: string, options?: ScrapeOptions): Promise<ScrapeReelResult>;
  scrapeAccountReels(username: string, options?: ScrapeOptions): Promise<ScrapeAccountResult>;
  reloadRules(customPath?: string): Record<string, any>;
}

export function getReelsForUsername(username: string, options?: ScrapeOptions): Promise<Array<{ shortcode: string; url: string }>>;
export function scrapeReelStats(reelUrlOrShortcode: string, options?: ScrapeOptions): Promise<ScrapeReelResult>;
export function scrapeAccountReels(username: string, options?: ScrapeOptions): Promise<ScrapeAccountResult>;
export function createScraper(customConfig?: Record<string, any>): ScraperInstance;
export function calculateConfidence(params: {
  method: 'json' | 'dom' | 'failed';
  views: number | null;
  previousViews?: number | null;
  likes?: number | null;
  comments?: number | null;
  caption?: string | null;
}, options?: Record<string, any>): {
  confidence: number;
  flagged: boolean;
  flagReason: string | null;
  factors: {
    baseScore: number;
    adjustments: Array<{ name: string; value: number; reason: string }>;
  };
};
export function reloadRules(customPath?: string): Record<string, any>;
export function loadExtractionRules(customPath?: string): Record<string, any>;

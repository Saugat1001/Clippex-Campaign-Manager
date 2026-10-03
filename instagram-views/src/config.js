/**
 * Centralized configuration & rules loader for reel-scraper
 */
require('dotenv').config();

const path = require('path');
const fs = require('fs');

// Path to default external rules config
const DEFAULT_RULES_PATH = path.resolve(__dirname, '../config/extraction-rules.v1.json');

/**
 * Load external extraction rules
 * @param {string} [customPath]
 * @returns {Object}
 */
function loadExtractionRules(customPath = null) {
  const filePath = customPath || process.env.EXTRACTION_RULES_PATH || DEFAULT_RULES_PATH;

  try {
    if (fs.existsSync(filePath)) {
      const raw = fs.readFileSync(filePath, 'utf8');
      return JSON.parse(raw);
    }
  } catch (err) {
    console.warn(`[reel-scraper] Warning: Failed to load extraction rules from ${filePath}: ${err.message}. Using built-in defaults.`);
  }

  // Built-in fallback
  return {
    version: '1.0.0-fallback',
    tier1_json: {
      appId: '936619743392459',
      profileEndpoint: 'https://www.instagram.com/api/v1/users/web_profile_info/?username={username}',
      graphqlEdges: ['edge_felix_video_timeline', 'edge_owner_to_timeline_media'],
      viewKeys: ['video_view_count', 'video_play_count', 'play_count', 'view_count'],
      likeKeys: ['edge_media_preview_like.count', 'edge_liked_by.count', 'like_count'],
      commentKeys: ['edge_media_to_comment.count', 'edge_media_preview_comment.count', 'comment_count'],
      captionKeys: ['edge_media_to_caption.edges.0.node.text', 'caption.text', 'caption'],
      ldJson: {
        supportedTypes: ['VideoObject', 'SocialMediaPosting', 'Clip'],
        interactionPatterns: {
          views: 'WatchAction|ViewAction|UserViews',
          likes: 'LikeAction|UserLikes',
          comments: 'CommentAction|UserComments',
        },
      },
      scriptKeywords: ['video_view_count', 'video_play_count', 'play_count', 'view_count'],
    },
    tier2_dom: {
      metaSelectors: ['meta[property="og:description"]', 'meta[name="description"]'],
      selectors: {
        views: ['span[class*="x193iq5w"]', 'section span', 'div[role="button"] span'],
        likes: ['a[href*="/liked_by/"] span', 'span[class*="html-span"]'],
        comments: ['ul li span'],
        caption: ['h1', 'div[data-testid="post-comment-root"] span'],
      },
      patterns: {
        views: ['(?:^|\\s)([\\d.,]+[KMBkmb]?)\\s*(?:views|plays|reproductions)'],
        likes: ['(?:^|\\s)([\\d.,]+[KMBkmb]?)\\s*(?:likes|Me gusta)'],
        comments: ['(?:^|\\s)([\\d.,]+[KMBkmb]?)\\s*(?:comments|comentarios)'],
      },
    },
    circuitBreaker: {
      windowSize: 50,
      failureThresholdRatio: 0.55,
      minRequests: 8,
      cooldownPeriodMs: 180000,
      halfOpenProbes: 3,
    },
    confidence: {
      baseScores: { json: 0.95, dom: 0.75, failed: 0.0 },
      bonuses: { hasLikesAndComments: 0.05, hasValidCaption: 0.05 },
      penalties: { suspiciousDrop: 0.50, unparseableViews: 1.0, nonNumeric: 1.0 },
      flaggedThreshold: 0.60,
    },
  };
}

let cachedRules = loadExtractionRules();

const baseConfig = {
  // Session & Cookies
  cookiesPath: process.env.IG_COOKIES_PATH 
    ? path.resolve(process.cwd(), process.env.IG_COOKIES_PATH) 
    : path.resolve(process.cwd(), 'cookies.json'),

  // Browser settings
  headless: process.env.SCRAPER_HEADLESS !== 'false',
  proxy: process.env.HTTP_PROXY || process.env.HTTPS_PROXY || null,
  navigationTimeoutMs: parseInt(process.env.SCRAPER_NAV_TIMEOUT_MS, 10) || 45000,
  defaultViewport: {
    width: 1280,
    height: 800,
  },
  userAgent: process.env.SCRAPER_USER_AGENT || 
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',

  // Delay & Rate Limiting
  minDelayMs: parseInt(process.env.SCRAPER_MIN_DELAY_MS, 10) || 2000,
  maxDelayMs: parseInt(process.env.SCRAPER_MAX_DELAY_MS, 10) || 5000,
  pollIntervalHours: parseInt(process.env.SCRAPER_POLL_INTERVAL_HOURS, 10) || 3,

  // Logging
  logLevel: process.env.LOG_LEVEL || 'info',
};

/**
 * Merge base config with overrides and extraction rules
 * @param {Object} [overrides={}]
 * @returns {Object}
 */
function getConfig(overrides = {}) {
  return {
    ...baseConfig,
    rules: cachedRules,
    ...overrides,
  };
}

/**
 * Force reload extraction rules from disk
 * @param {string} [customPath]
 */
function reloadRules(customPath) {
  cachedRules = loadExtractionRules(customPath);
  return cachedRules;
}

module.exports = {
  config: baseConfig,
  getConfig,
  loadExtractionRules,
  reloadRules,
};

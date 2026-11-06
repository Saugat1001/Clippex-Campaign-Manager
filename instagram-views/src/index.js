/**
 * reel-scraper v2.0.0 - Fault-Tolerant Instagram Reels View Count Tracker (100% Free)
 * 
 * Features:
 * - 2-Tier Config-Driven Extraction: JSON/GraphQL -> DOM/OpenGraph Heuristics
 * - Per-Tier Sliding-Window Circuit Breakers (CLOSED / OPEN / HALF_OPEN)
 * - Multi-Factor Confidence Scoring (0.00 - 1.00)
 * - Adaptive Backoff & Jitter Controller
 * - Idempotent Postgres / Express Background Worker Ready
 */

const { initBrowser, createPage, closeBrowser } = require('./browser');
const { extractReelData } = require('./extractors');
const { extractShortcode, parseCount } = require('./utils/normalizer');
const { calculateConfidence } = require('./utils/confidence');
const { sanityCheckViews } = require('./utils/sanity');
const { adaptiveDelay, randomDelay } = require('./utils/delays');
const { circuitBreaker } = require('./circuit/circuitBreaker');
const { getConfig, reloadRules, loadExtractionRules } = require('./config');
const { logger, Logger } = require('./logger');

/**
 * Fetch profile metadata and recent reels directly via Instagram's web profile API
 * 
 * @param {import('puppeteer').Page} page
 * @param {string} username
 * @param {Object} [options={}]
 * @returns {Promise<Array<Object>|null>}
 */
async function fetchReelsFromWebProfileApi(page, username, options = {}) {
  const cfg = getConfig(options);
  const jsonRules = cfg.rules?.tier1_json || {};
  const appId = jsonRules.appId || '936619743392459';
  const endpointTemplate = jsonRules.profileEndpoint || 'https://www.instagram.com/api/v1/users/web_profile_info/?username={username}';
  const apiUrl = endpointTemplate.replace('{username}', encodeURIComponent(username));

  try {
    logger.debug(`Fetching web profile API: ${apiUrl}`);

    await page.setExtraHTTPHeaders({
      'x-ig-app-id': appId,
      'Accept': '*/*',
    });

    const response = await page.goto(apiUrl, {
      waitUntil: 'domcontentloaded',
      timeout: 30000,
    });

    if (!response || !response.ok()) {
      logger.debug(`Web profile API returned status: ${response ? response.status() : 'null'}`);
      return null;
    }

    const data = await response.json();
    const user = data?.data?.user;
    if (!user) return null;

    const timelineEdges = user.edge_owner_to_timeline_media?.edges || [];
    const felixEdges = user.edge_felix_video_timeline?.edges || [];
    const allEdges = [...felixEdges, ...timelineEdges];

    const reels = [];
    const seen = new Set();

    for (const edge of allEdges) {
      const node = edge.node;
      if (!node) continue;

      if (node.is_video || node.__typename === 'GraphVideo' || node.video_view_count !== undefined) {
        const shortcode = node.shortcode;
        if (!shortcode || seen.has(shortcode)) continue;
        seen.add(shortcode);

        const views = parseCount(
          node.video_view_count ?? node.video_play_count ?? node.play_count ?? node.view_count
        );
        const likes = parseCount(
          node.edge_media_preview_like?.count ?? node.edge_liked_by?.count ?? node.like_count
        );
        const comments = parseCount(
          node.edge_media_to_comment?.count ?? node.edge_media_preview_comment?.count ?? node.comment_count
        );
        const caption =
          node.edge_media_to_caption?.edges?.[0]?.node?.text ??
          node.caption?.text ??
          node.caption ??
          null;

        reels.push({
          shortcode,
          url: `https://www.instagram.com/reel/${shortcode}/`,
          views,
          likes,
          comments,
          caption: typeof caption === 'string' ? caption.trim() : null,
          method: 'json',
          scrapedAt: new Date().toISOString(),
        });
      }
    }

    logger.info(`Extracted ${reels.length} reels directly via Instagram profile JSON API for @${username}`);
    return reels;
  } catch (err) {
    logger.debug(`Web profile API fetch error for @${username}: ${err.message}`);
    return null;
  }
}

/**
 * Compute aggregate engagement metrics for a collection of scraped reel objects
 */
function calculateAccountAggregates(reels = []) {
  let totalViews = 0;
  let totalLikes = 0;
  let totalComments = 0;
  let reelsWithViews = 0;
  let reelsWithLikes = 0;
  let reelsWithComments = 0;

  for (const r of reels) {
    if (typeof r.views === 'number' && !isNaN(r.views)) {
      totalViews += r.views;
      reelsWithViews++;
    }
    if (typeof r.likes === 'number' && !isNaN(r.likes)) {
      totalLikes += r.likes;
      reelsWithLikes++;
    }
    if (typeof r.comments === 'number' && !isNaN(r.comments)) {
      totalComments += r.comments;
      reelsWithComments++;
    }
  }

  const averageViews = reelsWithViews > 0 ? Math.round(totalViews / reelsWithViews) : 0;
  const averageLikes = reelsWithLikes > 0 ? Math.round(totalLikes / reelsWithLikes) : 0;
  const averageComments = reelsWithComments > 0 ? Math.round(totalComments / reelsWithComments) : 0;
  const engagementRate = totalViews > 0
    ? Number((((totalLikes + totalComments) / totalViews) * 100).toFixed(2))
    : 0.0;

  return {
    totalViews,
    totalLikes,
    totalComments,
    averageViews,
    averageLikes,
    averageComments,
    engagementRate,
  };
}

/**
 * Extract recent Reel URLs and Shortcodes from a public Instagram profile
 * 
 * @param {string} username - Instagram handle (e.g. 'instagram' or '@instagram')
 * @param {Object} [options={}]
 * @param {import('puppeteer').Browser} [options.browser] - Reuse existing browser
 * @param {import('puppeteer').Page} [options.page] - Reuse existing page
 * @param {number|string} [options.limit=12] - Max number of recent reels to return or 'all'
 * @returns {Promise<Array<{ shortcode: string, url: string }>>}
 */
async function getReelsForUsername(username, options = {}) {
  const cleanUsername = username.replace(/^@/, '').trim();
  const isAll = options.limit === 'all' || options.limit === 0 || options.limit === '0' || options.limit === Infinity;
  const limit = isAll ? Infinity : (parseInt(options.limit, 10) || 12);
  const cfg = getConfig(options);

  let browser = options.browser;
  let page = options.page;
  let shouldCloseBrowser = false;

  logger.info(`Fetching Reels for user @${cleanUsername} (limit: ${isAll ? 'ALL' : limit})...`);

  try {
    if (!browser) {
      browser = await initBrowser(cfg);
      shouldCloseBrowser = true;
    }

    if (!page) {
      page = await createPage(browser, cfg);
    }

    // 1. Try direct API retrieval first
    const directReels = await fetchReelsFromWebProfileApi(page, cleanUsername, options);
    if (directReels && directReels.length > 0 && !isAll) {
      return directReels.slice(0, limit).map((r) => ({ shortcode: r.shortcode, url: r.url }));
    }

    // 2. Fallback: navigate profile /reels/ page, then root profile if needed
    await page.setExtraHTTPHeaders({
      'Accept-Language': 'en-US,en;q=0.9',
    });

    const candidateUrls = [
      `https://www.instagram.com/${cleanUsername}/reels/`,
      `https://www.instagram.com/${cleanUsername}/`,
    ];

    let extractedReels = [];

    for (const reelsUrl of candidateUrls) {
      if (extractedReels.length >= limit) break;

      logger.debug(`Navigating to ${reelsUrl}`);
      try {
        await page.goto(reelsUrl, {
          waitUntil: 'domcontentloaded',
          timeout: cfg.navigationTimeoutMs,
        });

        // Fast wait for reel links to appear
        try {
          await page.waitForSelector('a[href*="/reel/"], a[href*="/p/"]', { timeout: 3000 });
        } catch (e) {}

        // Dismiss login overlay/dialog if present
        try {
          await page.evaluate(() => {
            const closeBtn = document.querySelector('svg[aria-label="Close"], [aria-label="Dismiss"], div[role="button"]');
            if (closeBtn) closeBtn.click();
          });
        } catch (e) {}

        const seen = new Set();
        let unchangedCount = 0;
        const maxScrollAttempts = isAll ? 60 : (limit <= 12 ? 1 : Math.ceil((limit - 12) / 3) + 4);

        for (let scroll = 0; scroll < maxScrollAttempts; scroll++) {
          const batch = await page.evaluate(() => {
            const links = Array.from(document.querySelectorAll('a[href*="/reel/"], a[href*="/p/"]'));
            const res = [];
            for (const link of links) {
              const href = link.getAttribute('href') || '';
              const match = href.match(/\/(?:reel|p)\/([A-Za-z0-9_-]+)/i);
              if (match) {
                const shortcode = match[1];
                const rawViews = link.innerText?.trim() || '';
                const spans = Array.from(link.querySelectorAll('span')).map(s => s.innerText.trim()).filter(Boolean);
                const img = link.querySelector('img');
                const rawAlt = img ? (img.getAttribute('alt') || '') : '';
                const aria = link.getAttribute('aria-label') || '';
                
                let caption = null;
                if (rawAlt) {
                  const clean = rawAlt.replace(/^Photo by [^.]+\./i, '').replace(/^May be an image of [^.]+\./i, '').trim();
                  caption = clean || rawAlt;
                } else if (aria) {
                  caption = aria;
                }

                res.push({
                  shortcode,
                  url: `https://www.instagram.com/reel/${shortcode}/`,
                  rawViews,
                  spans,
                  caption,
                });
              }
            }
            return res;
          });

          const prevCount = seen.size;
          for (const item of batch) {
            if (!seen.has(item.shortcode)) {
              seen.add(item.shortcode);
              extractedReels.push(item);
              if (extractedReels.length >= limit) break;
            }
          }

          if (extractedReels.length >= limit) break;

          if (seen.size === prevCount) {
            unchangedCount++;
            if (unchangedCount >= 3) break;
          } else {
            unchangedCount = 0;
          }

          // Scroll to the bottom to trigger Instagram's row loader
          await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
          await randomDelay(450, 750);
        }

        if (extractedReels.length > 0) {
          break;
        }
      } catch (err) {
        logger.debug(`Failed navigating to ${reelsUrl}: ${err.message}`);
      }
    }

    logger.info(`Found ${extractedReels.length} reels for @${cleanUsername}`);
    return extractedReels;
  } catch (err) {
    logger.error(`Failed to get reels for @${cleanUsername}: ${err.message}`);
    return [];
  } finally {
    if (shouldCloseBrowser && browser) {
      await closeBrowser(browser);
    }
  }
}

/**
 * Scrapes view count and metadata for a single Instagram Reel URL or Shortcode.
 * 
 * @param {string} reelUrlOrShortcode - Full reel URL or shortcode string
 * @param {Object} [options={}]
 * @param {string} [options.username] - Optional username for telemetry logging
 * @param {number} [options.previousViews=null] - Previous view count for confidence & sanity
 * @param {import('puppeteer').Browser} [options.browser] - Reuse existing browser
 * @param {import('puppeteer').Page} [options.page] - Reuse existing page
 * @param {Object} [options.sanityOptions] - Custom thresholds for sanity validation
 * @returns {Promise<{
 *   shortcode: string,
 *   url: string,
 *   views: number|null,
 *   caption: string|null,
 *   method: 'json'|'dom'|'failed',
 *   tierAttempts: Array<Object>,
 *   confidence: number,
 *   flagged: boolean,
 *   flagReason: string|null,
 *   scrapedAt: string,
 *   durationMs: number,
 *   success: boolean
 * }>}
 */
async function scrapeReelStats(reelUrlOrShortcode, options = {}) {
  const startTime = Date.now();
  const shortcode = extractShortcode(reelUrlOrShortcode);
  const cfg = getConfig(options);
  const scrapedAt = new Date().toISOString();

  if (!shortcode) {
    const errorMsg = `Invalid Reel URL or shortcode provided: ${reelUrlOrShortcode}`;
    logger.error(errorMsg);
    return {
      shortcode: reelUrlOrShortcode,
      url: reelUrlOrShortcode,
      views: null,
      caption: null,
      method: 'failed',
      tierAttempts: [],
      confidence: 0.0,
      flagged: true,
      flagReason: errorMsg,
      scrapedAt,
      durationMs: Date.now() - startTime,
      success: false,
    };
  }

  const reelUrl = `https://www.instagram.com/reel/${shortcode}/`;
  let browser = options.browser;
  let page = options.page;
  let shouldCloseBrowser = false;

  logger.info(`Scraping stats for Reel: ${shortcode}`);

  try {
    if (!browser) {
      browser = await initBrowser(cfg);
      shouldCloseBrowser = true;
    }

    if (!page) {
      page = await createPage(browser, cfg);
    }

    // Navigate to Reel page
    await page.goto(reelUrl, {
      waitUntil: 'domcontentloaded',
      timeout: cfg.navigationTimeoutMs,
    });

    await randomDelay(1000, 2000);

    // 2-Tier extraction protected by Circuit Breakers
    const extractedData = await extractReelData(page, options);

    // If view count is missing on standalone reel page, resolve via creator's profile reels grid
    if (extractedData.views === null) {
      try {
        const creator = await page.evaluate(() => {
          // 1. Check direct profile links in the DOM (e.g. /username/reels/)
          const links = Array.from(document.querySelectorAll('a[href*="/reels/"]'));
          for (const a of links) {
            const m = a.getAttribute('href')?.match(/\/([A-Za-z0-9_.]+)\/reels\/?/i);
            if (m && !['audio', 'reels', 'explore', 'direct', 'p'].includes(m[1].toLowerCase())) {
              return m[1].trim();
            }
          }

          // 2. Check author header or link to user's profile
          const authorEl = document.querySelector('header a[role="link"], header a[href^="/"]');
          if (authorEl) {
            const href = authorEl.getAttribute('href') || '';
            const matchHref = href.match(/^\/([A-Za-z0-9_.]+)/);
            if (matchHref && !['p', 'reel', 'reels', 'explore', 'direct'].includes(matchHref[1].toLowerCase())) {
              return matchHref[1].trim();
            }
          }

          // 3. Fallback meta description
          const meta = document.querySelector('meta[property="og:description"]')?.getAttribute('content') ||
                       document.querySelector('meta[name="description"]')?.getAttribute('content') || '';
          const match = meta.match(/-\s*([A-Za-z0-9_.]+)\s+on\s+/i) || meta.match(/[-\s]+([A-Za-z0-9_.]+)$/i);
          if (match && !['p', 'reel', 'reels', 'explore', 'direct'].includes(match[1].toLowerCase())) {
            return match[1].trim();
          }

          // 4. Fallback og:title
          const ogTitle = document.querySelector('meta[property="og:title"]')?.getAttribute('content') || '';
          const titleMatch = ogTitle.match(/^([A-Za-z0-9_.]+)\s+on\s+Instagram/i);
          if (titleMatch && !['p', 'reel', 'reels', 'explore', 'direct'].includes(titleMatch[1].toLowerCase())) {
            return titleMatch[1].trim();
          }

          return null;
        });

        if (creator && creator !== 'p' && creator !== 'reel') {
          logger.info(`Single reel: looking up view count on @${creator}'s profile grid...`);
          await page.goto(`https://www.instagram.com/${creator}/reels/`, { waitUntil: 'domcontentloaded' });
          await page.waitForSelector('a[href*="/reel/"]', { timeout: 3500 }).catch(() => {});

          let gridItem = await page.evaluate((code) => {
            const links = Array.from(document.querySelectorAll('a[href*="/reel/"]'));
            for (const link of links) {
              if (link.getAttribute('href')?.includes(code)) {
                return {
                  rawViews: link.innerText?.trim(),
                  spans: Array.from(link.querySelectorAll('span')).map((s) => s.innerText.trim()),
                };
              }
            }
            return null;
          }, shortcode);

          // If not in the initial 12 reels, scroll down to load older reels
          if (!gridItem) {
            for (let scroll = 0; scroll < 4; scroll++) {
              await page.evaluate(() => window.scrollBy(0, 1800));
              await new Promise(r => setTimeout(r, 1200));
              gridItem = await page.evaluate((code) => {
                const links = Array.from(document.querySelectorAll('a[href*="/reel/"]'));
                for (const link of links) {
                  if (link.getAttribute('href')?.includes(code)) {
                    return {
                      rawViews: link.innerText?.trim(),
                      spans: Array.from(link.querySelectorAll('span')).map((s) => s.innerText.trim()),
                    };
                  }
                }
                return null;
              }, shortcode);
              if (gridItem) break;
            }
          }

          if (gridItem?.rawViews) {
            const parsedViews = parseCount(gridItem.rawViews);
            if (parsedViews !== null && parsedViews > 0) {
              extractedData.views = parsedViews;
              extractedData.method = 'dom';
              extractedData.success = true;
              extractedData.tierAttempts.push({ tier: 'creator_grid', status: 'success', latencyMs: 0 });
              logger.info(`Resolved views for ${shortcode} from @${creator} profile: ${parsedViews.toLocaleString()}`);
            }
          }
        }
      } catch (lookupErr) {
        logger.debug(`Creator profile view lookup note: ${lookupErr.message}`);
      }
    }

    // Multi-factor confidence scoring
    const confidenceResult = calculateConfidence({
      method: extractedData.method,
      views: extractedData.views,
      previousViews: options.previousViews ?? null,
      likes: extractedData.likes,
      comments: extractedData.comments,
      caption: extractedData.caption,
    }, options);

    const durationMs = Date.now() - startTime;

    const result = {
      shortcode,
      url: reelUrl,
      views: extractedData.views,
      caption: extractedData.caption,
      method: extractedData.method,
      tierAttempts: extractedData.tierAttempts,
      confidence: confidenceResult.confidence,
      flagged: confidenceResult.flagged,
      flagReason: confidenceResult.flagReason,
      scrapedAt,
      durationMs,
      success: extractedData.success && !confidenceResult.flagged,
    };

    // Telemetry log
    logger.logScrapeAttempt({
      username: options.username,
      reelId: shortcode,
      method: result.method,
      success: result.success,
      stats: result,
      error: result.flagReason,
    });

    // Record outcome into adaptive delay controller
    adaptiveDelay.recordOutcome(result.success, result.flagged);

    return result;
  } catch (err) {
    const durationMs = Date.now() - startTime;
    adaptiveDelay.recordOutcome(false, true);

    const errorResult = {
      shortcode,
      url: reelUrl,
      views: null,
      caption: null,
      method: 'failed',
      tierAttempts: [],
      confidence: 0.0,
      flagged: true,
      flagReason: err.message,
      scrapedAt,
      durationMs,
      success: false,
    };

    logger.logScrapeAttempt({
      username: options.username,
      reelId: shortcode,
      method: 'failed',
      success: false,
      error: err,
    });

    return errorResult;
  } finally {
    if (shouldCloseBrowser && browser) {
      await closeBrowser(browser);
    }
  }
}

/**
 * High-level workflow: Scrapes recent Reels and their stats for a given username.
 * 
 * @param {string} username - Instagram username
 * @param {Object} [options={}]
 * @param {number} [options.limit=6] - Number of recent reels to scrape
 * @param {Object} [options.historicalStats={}] - Map of { [shortcode]: previousViews } for sanity & confidence
 * @returns {Promise<{
 *   username: string,
 *   totalScraped: number,
 *   totalSuccess: number,
 *   totalFlagged: number,
 *   averageConfidence: number,
 *   circuitStatus: Object,
 *   timestamp: string,
 *   durationMs: number,
 *   reels: Array<Object>
 * }>}
 */
async function scrapeAccountReels(username, options = {}) {
  const startTime = Date.now();
  const cleanUsername = username.replace(/^@/, '').trim();
  const isAll = options.limit === 'all' || options.limit === 0 || options.limit === '0' || options.limit === Infinity;
  const limit = isAll ? Infinity : (parseInt(options.limit, 10) || 6);
  const cfg = getConfig(options);
  const timestamp = new Date().toISOString();

  let browser = null;
  const results = [];

  logger.info(`Starting batch scrape for account: @${cleanUsername} (limit: ${isAll ? 'ALL' : limit})`);

  try {
    browser = await initBrowser(cfg);
    const page = await createPage(browser, cfg);

    // 1. Direct Web Profile GraphQL/JSON retrieval
    const directReels = await fetchReelsFromWebProfileApi(page, cleanUsername, options);
    if (directReels && directReels.length > 0 && !isAll) {
      const selectedReels = directReels.slice(0, limit);

      for (const reel of selectedReels) {
        const previousViews = options.historicalStats?.[reel.shortcode] ?? null;
        const confidenceResult = calculateConfidence({
          method: 'json',
          views: reel.views,
          previousViews,
          likes: reel.likes,
          comments: reel.comments,
          caption: reel.caption,
        }, options);

        const reelResult = {
          ...reel,
          tierAttempts: [{ tier: 'json', status: 'success', latencyMs: 0 }],
          confidence: confidenceResult.confidence,
          flagged: confidenceResult.flagged,
          flagReason: confidenceResult.flagReason,
          durationMs: 0,
          success: reel.views !== null && !confidenceResult.flagged,
        };

        logger.logScrapeAttempt({
          username: cleanUsername,
          reelId: reel.shortcode,
          method: 'json',
          success: reelResult.success,
          stats: reelResult,
          error: reelResult.flagReason,
        });

        results.push(reelResult);
      }

      circuitBreaker.recordSuccess('json', 0);
      adaptiveDelay.recordOutcome(true, false);

      const totalSuccess = results.filter((r) => r.success).length;
      const totalFlagged = results.filter((r) => r.flagged).length;
      const avgConfidence = results.length > 0
        ? Number((results.reduce((acc, r) => acc + r.confidence, 0) / results.length).toFixed(2))
        : 0.0;
      const aggregates = calculateAccountAggregates(results);

      logger.info(`Completed scraping @${cleanUsername} via Profile JSON API: ${totalSuccess}/${results.length} successful (Total Views: ${aggregates.totalViews.toLocaleString()}, Avg Conf: ${avgConfidence}).`);

      return {
        username: cleanUsername,
        totalScraped: results.length,
        totalSuccess,
        totalFlagged,
        averageConfidence: avgConfidence,
        totalViews: aggregates.totalViews,
        totalLikes: aggregates.totalLikes,
        totalComments: aggregates.totalComments,
        averageViews: aggregates.averageViews,
        averageLikes: aggregates.averageLikes,
        averageComments: aggregates.averageComments,
        engagementRate: aggregates.engagementRate,
        circuitStatus: circuitBreaker.getStatus(),
        timestamp,
        durationMs: Date.now() - startTime,
        reels: results,
      };
    }

    // 2. Fallback to crawling profile HTML page & scraping individual reel pages
    const reelItems = await getReelsForUsername(cleanUsername, {
      ...options,
      limit: isAll ? 'all' : limit,
      browser,
      page,
    });

    if (reelItems.length === 0) {
      logger.warn(`No reels found for @${cleanUsername} or profile is private.`);
      return {
        username: cleanUsername,
        totalScraped: 0,
        totalSuccess: 0,
        totalFlagged: 0,
        averageConfidence: 0.0,
        totalViews: 0,
        totalLikes: 0,
        totalComments: 0,
        averageViews: 0,
        averageLikes: 0,
        averageComments: 0,
        engagementRate: 0.0,
        circuitStatus: circuitBreaker.getStatus(),
        timestamp,
        durationMs: Date.now() - startTime,
        reels: [],
      };
    }

    // Fetch captions for all reel items in the batch
    try {
      const shortcodes = reelItems.map((r) => r.shortcode);
      const captionsMap = await page.evaluate(async (codes) => {
        const out = {};
        const decode = (str) => {
          if (!str) return str;
          return str
            .replace(/&#x([0-9a-f]+);/gi, (_, hex) => {
              try { return String.fromCodePoint(parseInt(hex, 16)); } catch(e) { return _; }
            })
            .replace(/&#([0-9]+);/g, (_, dec) => {
              try { return String.fromCodePoint(parseInt(dec, 10)); } catch(e) { return _; }
            })
            .replace(/&quot;/g, '"')
            .replace(/&#039;/g, "'")
            .replace(/&apos;/g, "'")
            .replace(/&amp;/g, '&')
            .replace(/&lt;/g, '<')
            .replace(/&gt;/g, '>');
        };

        const chunkSize = 6;
        for (let i = 0; i < codes.length; i += chunkSize) {
          const chunk = codes.slice(i, i + chunkSize);
          await Promise.all(
            chunk.map(async (code) => {
              try {
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 3000);
                const res = await fetch(`https://www.instagram.com/reel/${code}/`, { signal: controller.signal });
                clearTimeout(timeoutId);
                const text = await res.text();
                const m = text.match(/content="([^"]*?(?:likes|comments)[^"]*?)"/i);
                if (m) {
                  const content = m[1];
                  const capMatch =
                    content.match(/:\s*(?:&quot;|["“])([\s\S]*?)(?:&quot;|["”])\s*\.?\s*$/) ||
                    content.match(/:\s*(?:&quot;|["“])([\s\S]*?)(?:&quot;|["”])/);
                  out[code] = capMatch ? decode(capMatch[1].trim()) : decode(content);
                }
              } catch (e) {
                out[code] = null;
              }
            })
          );
        }
        return out;
      }, shortcodes);

      for (const item of reelItems) {
        if (captionsMap && captionsMap[item.shortcode]) {
          item.caption = captionsMap[item.shortcode];
        }
      }
    } catch (e) {
      logger.debug(`Batch captions extraction note: ${e.message}`);
    }

    // Process each extracted reel
    for (let i = 0; i < reelItems.length; i++) {
      const item = reelItems[i];
      const previousViews = options.historicalStats?.[item.shortcode] ?? null;

      // 1. If grid extraction directly captured the view count from the reel card
      if (item.rawViews) {
        const gridViews = parseCount(item.rawViews);
        if (gridViews !== null && gridViews > 0) {
          let gridLikes = null;
          let gridComments = null;
          if (Array.isArray(item.spans)) {
            const uniqueSpans = Array.from(new Set(item.spans));
            if (uniqueSpans.length >= 1) gridLikes = parseCount(uniqueSpans[0]);
            if (uniqueSpans.length >= 2) gridComments = parseCount(uniqueSpans[1]);
          }

          const confidenceResult = calculateConfidence({
            method: 'dom',
            views: gridViews,
            likes: gridLikes,
            comments: gridComments,
            caption: item.caption || null,
            previousViews,
          }, options);

          const sanity = sanityCheckViews(gridViews, previousViews, options.sanityOptions);

          const reelData = {
            shortcode: item.shortcode,
            url: item.url,
            views: gridViews,
            likes: gridLikes,
            comments: gridComments,
            caption: item.caption || null,
            method: 'dom',
            tierAttempts: [{ tier: 'dom', status: 'success', latencyMs: 0 }],
            confidence: sanity.valid ? confidenceResult.confidence : Math.min(confidenceResult.confidence, 0.3),
            flagged: !sanity.valid || confidenceResult.flagged,
            flagReason: sanity.reason || confidenceResult.flagReason,
            scrapedAt: new Date().toISOString(),
            durationMs: 0,
            success: true,
          };

          circuitBreaker.recordSuccess('dom');
          results.push(reelData);
          continue;
        }
      }

      // 2. Fallback: Deep scrape individual reel page
      const reelStats = await scrapeReelStats(item.url, {
        ...options,
        username: cleanUsername,
        previousViews,
        browser,
        page,
      });

      results.push(reelStats);

      if (i < reelItems.length - 1) {
        const delayApplied = await adaptiveDelay.wait();
        logger.debug(`Applied adaptive rate-limiting jitter: ${delayApplied}ms`);
      }
    }

    const totalSuccess = results.filter((r) => r.success).length;
    const totalFlagged = results.filter((r) => r.flagged).length;
    const avgConfidence = results.length > 0
      ? Number((results.reduce((acc, r) => acc + r.confidence, 0) / results.length).toFixed(2))
      : 0.0;
    const aggregates = calculateAccountAggregates(results);

    logger.info(`Completed scraping @${cleanUsername}: ${totalSuccess}/${results.length} successful (Total Views: ${aggregates.totalViews.toLocaleString()}, Avg Conf: ${avgConfidence}).`);

    return {
      username: cleanUsername,
      totalScraped: results.length,
      totalSuccess,
      totalFlagged,
      averageConfidence: avgConfidence,
      totalViews: aggregates.totalViews,
      totalLikes: aggregates.totalLikes,
      totalComments: aggregates.totalComments,
      averageViews: aggregates.averageViews,
      averageLikes: aggregates.averageLikes,
      averageComments: aggregates.averageComments,
      engagementRate: aggregates.engagementRate,
      circuitStatus: circuitBreaker.getStatus(),
      timestamp,
      durationMs: Date.now() - startTime,
      reels: results,
    };
  } catch (err) {
    logger.error(`Account scrape failed for @${cleanUsername}: ${err.message}`);
    const aggregates = calculateAccountAggregates(results);
    return {
      username: cleanUsername,
      totalScraped: results.length,
      totalSuccess: results.filter((r) => r.success).length,
      totalFlagged: results.filter((r) => r.flagged).length,
      averageConfidence: 0.0,
      totalViews: aggregates.totalViews,
      totalLikes: aggregates.totalLikes,
      totalComments: aggregates.totalComments,
      averageViews: aggregates.averageViews,
      averageLikes: aggregates.averageLikes,
      averageComments: aggregates.averageComments,
      engagementRate: aggregates.engagementRate,
      circuitStatus: circuitBreaker.getStatus(),
      timestamp,
      durationMs: Date.now() - startTime,
      reels: results,
      error: err.message,
    };
  } finally {
    if (browser) {
      await closeBrowser(browser);
    }
  }
}

/**
 * Factory to create an isolated scraper instance with custom configuration.
 * @param {Object} customConfig
 */
function createScraper(customConfig = {}) {
  return {
    config: getConfig(customConfig),
    circuitBreaker,
    getReelsForUsername: (username, opts = {}) => getReelsForUsername(username, { ...customConfig, ...opts }),
    scrapeReelStats: (url, opts = {}) => scrapeReelStats(url, { ...customConfig, ...opts }),
    scrapeAccountReels: (username, opts = {}) => scrapeAccountReels(username, { ...customConfig, ...opts }),
    reloadRules: (customPath) => reloadRules(customPath),
  };
}

module.exports = {
  getReelsForUsername,
  scrapeReelStats,
  scrapeAccountReels,
  createScraper,
  circuitBreaker,
  calculateConfidence,
  sanityCheckViews,
  adaptiveDelay,
  loadExtractionRules,
  reloadRules,
  logger,
  Logger,
  getConfig,
};

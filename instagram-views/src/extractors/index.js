/**
 * 2-Tier Extractor Coordinator with Circuit Breaker Gates (100% Free)
 * 
 * Execution Flow:
 * Tier 1: Config-Driven JSON (GraphQL API, State Blobs, LD+JSON)
 *   └─> (if views missing or circuit OPEN) ─>
 * Tier 2: Config-Driven DOM & OpenGraph Heuristics
 */

const { extractFromJson } = require('./jsonExtractor');
const { extractFromDom } = require('./domExtractor');
const { circuitBreaker } = require('../circuit/circuitBreaker');
const { logger } = require('../logger');

/**
 * Execute 2-tier extraction with per-tier circuit breaker protection
 * 
 * @param {import('puppeteer').Page} page
 * @param {Object} [options={}]
 * @returns {Promise<{
 *   views: number|null,
 *   likes: number|null,
 *   comments: number|null,
 *   caption: string|null,
 *   method: 'json'|'dom'|'failed',
 *   tierAttempts: Array<{ tier: 'json'|'dom', status: 'success'|'failed'|'circuit_open', latencyMs: number, error?: string }>,
 *   success: boolean
 * }>}
 */
async function extractReelData(page, options = {}) {
  const tierAttempts = [];
  let jsonResult = { views: null, likes: null, comments: null, caption: null, success: false };

  // --- TIER 1: Config-Driven Embedded JSON ---
  const jsonGate = circuitBreaker.canExecute('json');
  if (jsonGate.allowed) {
    const t0 = Date.now();
    try {
      logger.debug('Attempting Tier 1: Embedded JSON extraction...');
      jsonResult = await extractFromJson(page, options);
      const latencyMs = Date.now() - t0;

      if (jsonResult.success && jsonResult.views !== null) {
        circuitBreaker.recordSuccess('json', latencyMs);
        tierAttempts.push({ tier: 'json', status: 'success', latencyMs });

        return {
          views: jsonResult.views,
          likes: jsonResult.likes,
          comments: jsonResult.comments,
          caption: jsonResult.caption,
          method: 'json',
          tierAttempts,
          success: true,
        };
      } else {
        circuitBreaker.recordFailure('json', 'Views count missing in JSON payloads', latencyMs);
        tierAttempts.push({ tier: 'json', status: 'failed', latencyMs, error: 'Views not found in JSON' });
      }
    } catch (err) {
      const latencyMs = Date.now() - t0;
      circuitBreaker.recordFailure('json', err, latencyMs);
      tierAttempts.push({ tier: 'json', status: 'failed', latencyMs, error: err.message });
    }
  } else {
    logger.warn(`Tier 1 (JSON) skipped: ${jsonGate.reason}`);
    tierAttempts.push({ tier: 'json', status: 'circuit_open', latencyMs: 0, error: jsonGate.reason });
  }

  // --- TIER 2: Config-Driven DOM & OpenGraph Fallback ---
  const domGate = circuitBreaker.canExecute('dom');
  let domResult = { views: null, likes: null, comments: null, caption: null, success: false };

  if (domGate.allowed) {
    const t0 = Date.now();
    try {
      logger.debug('Attempting Tier 2: DOM & OpenGraph extraction...');
      domResult = await extractFromDom(page, options);
      const latencyMs = Date.now() - t0;

      const combinedLikes = jsonResult.likes ?? domResult.likes;
      const combinedComments = jsonResult.comments ?? domResult.comments;
      const combinedCaption = jsonResult.caption ?? domResult.caption;

      if (domResult.success && domResult.views !== null) {
        circuitBreaker.recordSuccess('dom', latencyMs);
        tierAttempts.push({ tier: 'dom', status: 'success', latencyMs });

        return {
          views: domResult.views,
          likes: combinedLikes,
          comments: combinedComments,
          caption: combinedCaption,
          method: 'dom',
          tierAttempts,
          success: true,
        };
      } else {
        circuitBreaker.recordFailure('dom', 'Views count missing in DOM selectors', latencyMs);
        tierAttempts.push({ tier: 'dom', status: 'failed', latencyMs, error: 'Views not found in DOM' });
      }
    } catch (err) {
      const latencyMs = Date.now() - t0;
      circuitBreaker.recordFailure('dom', err, latencyMs);
      tierAttempts.push({ tier: 'dom', status: 'failed', latencyMs, error: err.message });
    }
  } else {
    logger.warn(`Tier 2 (DOM) skipped: ${domGate.reason}`);
    tierAttempts.push({ tier: 'dom', status: 'circuit_open', latencyMs: 0, error: domGate.reason });
  }

  // All tiers failed or circuits open
  const finalLikes = jsonResult.likes ?? domResult.likes;
  const finalComments = jsonResult.comments ?? domResult.comments;
  const finalCaption = jsonResult.caption ?? domResult.caption;

  logger.warn('All extraction tiers (JSON, DOM) failed or were skipped by circuit breaker.');
  return {
    views: null,
    likes: finalLikes,
    comments: finalComments,
    caption: finalCaption,
    method: 'failed',
    tierAttempts,
    success: false,
  };
}

module.exports = {
  extractReelData,
};

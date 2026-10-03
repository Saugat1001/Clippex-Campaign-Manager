/**
 * Config-Driven JSON & GraphQL Extractor for Instagram Reels (Tier 1)
 * 
 * Consumes paths, keys, and schemas from external extraction rules.
 */

const { parseCount } = require('../utils/normalizer');
const { getConfig } = require('../config');
const { logger } = require('../logger');

/**
 * Extract stats from embedded LD+JSON scripts using rule definitions
 * @param {Array<Object>} ldJsonList
 * @param {Object} rules
 * @returns {Object|null}
 */
function extractFromLdJson(ldJsonList, rules = {}) {
  if (!Array.isArray(ldJsonList)) return null;

  const supportedTypes = new Set(rules.supportedTypes || ['VideoObject', 'SocialMediaPosting', 'Clip']);
  const viewPattern = new RegExp(rules.interactionPatterns?.views || 'WatchAction|ViewAction|UserViews', 'i');
  const likePattern = new RegExp(rules.interactionPatterns?.likes || 'LikeAction|UserLikes', 'i');
  const commentPattern = new RegExp(rules.interactionPatterns?.comments || 'CommentAction|UserComments', 'i');

  for (const item of ldJsonList) {
    if (!item) continue;
    const candidates = item['@graph'] ? item['@graph'] : [item];

    for (const entry of candidates) {
      if (supportedTypes.has(entry['@type']) || entry.interactionStatistic) {
        let views = null;
        let likes = null;
        let comments = null;
        const caption = entry.description || entry.caption || entry.articleBody || entry.name || null;

        const interactions = Array.isArray(entry.interactionStatistic)
          ? entry.interactionStatistic
          : entry.interactionStatistic
          ? [entry.interactionStatistic]
          : [];

        for (const stat of interactions) {
          const type = stat.interactionType?.['@type'] || stat.interactionType || '';
          const count = stat.userInteractionCount;

          if (viewPattern.test(type)) {
            views = parseCount(count);
          } else if (likePattern.test(type)) {
            likes = parseCount(count);
          } else if (commentPattern.test(type)) {
            comments = parseCount(count);
          }
        }

        if (views === null && entry.interactionCount) {
          views = parseCount(entry.interactionCount);
        }

        if (views !== null || likes !== null || comments !== null) {
          return {
            views,
            likes,
            comments,
            caption: typeof caption === 'string' ? caption.trim() : null,
          };
        }
      }
    }
  }

  return null;
}

/**
 * Recursively search any JS Object using configured metric key rules
 * @param {any} obj
 * @param {Object} rules
 * @param {Object} acc
 * @param {number} depth
 * @returns {Object}
 */
function findMetricsInObject(
  obj,
  rules = {},
  acc = { views: null, likes: null, comments: null, caption: null },
  depth = 0
) {
  if (!obj || typeof obj !== 'object' || depth > 15) {
    return acc;
  }

  const viewKeys = rules.viewKeys || ['video_view_count', 'video_play_count', 'play_count', 'view_count'];

  // Views check
  if (acc.views === null) {
    for (const key of viewKeys) {
      if (obj[key] !== undefined && obj[key] !== null) {
        acc.views = parseCount(obj[key]);
        if (acc.views !== null) break;
      }
    }
  }

  // Likes check
  if (acc.likes === null) {
    const candidateLikes =
      obj.edge_media_preview_like?.count ??
      obj.edge_liked_by?.count ??
      obj.like_count ??
      obj.likeCount;
    if (candidateLikes !== undefined && candidateLikes !== null) {
      acc.likes = parseCount(candidateLikes);
    }
  }

  // Comments check
  if (acc.comments === null) {
    const candidateComments =
      obj.edge_media_to_comment?.count ??
      obj.edge_media_preview_comment?.count ??
      obj.comment_count ??
      obj.commentCount;
    if (candidateComments !== undefined && candidateComments !== null) {
      acc.comments = parseCount(candidateComments);
    }
  }

  // Caption check
  if (acc.caption === null) {
    const candidateCaption =
      obj.edge_media_to_caption?.edges?.[0]?.node?.text ??
      obj.caption?.text ??
      obj.caption;
    if (typeof candidateCaption === 'string' && candidateCaption.trim()) {
      acc.caption = candidateCaption.trim();
    }
  }

  // Recurse into children
  for (const key of Object.keys(obj)) {
    if (acc.views !== null && acc.likes !== null && acc.comments !== null && acc.caption !== null) {
      break;
    }
    const val = obj[key];
    if (val && typeof val === 'object') {
      findMetricsInObject(val, rules, acc, depth + 1);
    }
  }

  return acc;
}

/**
 * Extract Reel statistics from the page using embedded JSON scripts & external rules
 * 
 * @param {import('puppeteer').Page} page
 * @param {Object} [options={}]
 * @returns {Promise<{ views: number|null, likes: number|null, comments: number|null, caption: string|null, success: boolean }>}
 */
async function extractFromJson(page, options = {}) {
  const cfg = getConfig(options);
  const jsonRules = cfg.rules?.tier1_json || {};

  try {
    const scriptData = await page.evaluate((keywords) => {
      const ldJsons = [];
      const rawScripts = [];

      document.querySelectorAll('script[type="application/ld+json"]').forEach((el) => {
        try {
          const parsed = JSON.parse(el.textContent);
          ldJsons.push(parsed);
        } catch (e) {}
      });

      document.querySelectorAll('script:not([type="application/ld+json"])').forEach((el) => {
        const text = el.textContent || '';
        const hasKeyword = keywords.some((kw) => text.includes(kw));
        if (hasKeyword) {
          rawScripts.push(text);
        }
      });

      return { ldJsons, rawScripts };
    }, jsonRules.scriptKeywords || ['video_view_count', 'play_count', 'view_count']);

    // 1. LD+JSON extraction
    const ldResult = extractFromLdJson(scriptData.ldJsons, jsonRules.ldJson);
    if (ldResult && ldResult.views !== null) {
      logger.debug('Tier 1: Successfully extracted reel metrics via LD+JSON');
      return { ...ldResult, success: true };
    }

    // 2. Script state JSON scanner
    let stateResult = { views: null, likes: null, comments: null, caption: null };
    for (const scriptContent of scriptData.rawScripts) {
      const matches = scriptContent.match(/\{[\s\S]*?\}(?=\s*;|\s*$)/g) || [];

      for (const rawJson of matches) {
        if (!rawJson.includes('view') && !rawJson.includes('play') && !rawJson.includes('like')) {
          continue;
        }
        try {
          const parsed = JSON.parse(rawJson);
          stateResult = findMetricsInObject(parsed, jsonRules, stateResult);
          if (stateResult.views !== null) break;
        } catch (e) {}
      }

      if (stateResult.views !== null) break;
    }

    const finalViews = ldResult?.views ?? stateResult.views;
    const finalLikes = ldResult?.likes ?? stateResult.likes;
    const finalComments = ldResult?.comments ?? stateResult.comments;
    const finalCaption = ldResult?.caption ?? stateResult.caption;

    const success = finalViews !== null;
    return {
      views: finalViews,
      likes: finalLikes,
      comments: finalComments,
      caption: finalCaption,
      success,
    };
  } catch (err) {
    logger.debug(`JSON extractor encountered an error: ${err.message}`);
    return { views: null, likes: null, comments: null, caption: null, success: false };
  }
}

module.exports = {
  extractFromJson,
  extractFromLdJson,
  findMetricsInObject,
};

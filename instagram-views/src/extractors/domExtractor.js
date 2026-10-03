/**
 * Config-Driven DOM & OpenGraph Extractor for Instagram Reels (Tier 2)
 * 
 * Consumes selector lists and regex patterns from external extraction rules.
 */

const { parseCount } = require('../utils/normalizer');
const { getConfig } = require('../config');
const { logger } = require('../logger');

/**
 * Parse Interaction stats from OpenGraph meta tags
 * @param {string} metaContent
 * @returns {{ likes: number|null, comments: number|null, views: number|null }}
 */
function parseMetaDescription(metaContent) {
  if (!metaContent) return { likes: null, comments: null, views: null, caption: null };

  let likes = null;
  let comments = null;
  let views = null;
  let caption = null;

  const likesMatch = metaContent.match(/([\d.,]+[KMBkmb]?)\s+likes/i);
  if (likesMatch) likes = parseCount(likesMatch[1]);

  const commentsMatch = metaContent.match(/([\d.,]+[KMBkmb]?)\s+comments/i);
  if (commentsMatch) comments = parseCount(commentsMatch[1]);

  const viewsMatch = metaContent.match(/([\d.,]+[KMBkmb]?)\s+(?:views|plays)/i);
  if (viewsMatch) views = parseCount(viewsMatch[1]);

  const captionMatch = metaContent.match(/:\s*["“]([\s\S]*?)["”]\s*\.?\s*$/) || metaContent.match(/:\s*["“]([\s\S]*?)["”]/);
  if (captionMatch && captionMatch[1]?.trim()) {
    caption = captionMatch[1].trim();
  }

  return { likes, comments, views, caption };
}

/**
 * Extract stats from DOM elements, text content, and meta tags using configured rules
 * 
 * @param {import('puppeteer').Page} page
 * @param {Object} [options={}]
 * @returns {Promise<{ views: number|null, likes: number|null, comments: number|null, caption: string|null, success: boolean }>}
 */
async function extractFromDom(page, options = {}) {
  const cfg = getConfig(options);
  const domRules = cfg.rules?.tier2_dom || {
    metaSelectors: ['meta[property="og:description"]', 'meta[name="description"]'],
    selectors: { views: [], likes: [], comments: [], caption: [] },
    patterns: { views: [], likes: [], comments: [] },
  };

  try {
    const pageData = await page.evaluate((rules) => {
      // 1. Gather meta descriptions
      let metaDesc = '';
      for (const selector of rules.metaSelectors || []) {
        const el = document.querySelector(selector);
        if (el && el.getAttribute('content')) {
          metaDesc = el.getAttribute('content').trim();
          break;
        }
      }

      // 2. Gather visible aria labels
      const ariaLabels = [];
      document.querySelectorAll('[aria-label]').forEach((el) => {
        const label = el.getAttribute('aria-label');
        if (label) ariaLabels.push(label);
      });

      // 3. Gather candidate text elements
      const candidateTexts = [];
      const spans = document.querySelectorAll('span, a, button, section, h1');
      spans.forEach((el) => {
        const text = el.innerText?.trim();
        if (text && text.length < 150) {
          candidateTexts.push(text);
        }
      });

      // 4. Caption check
      let caption = null;
      for (const capSel of rules.selectors?.caption || ['h1']) {
        const capEl = document.querySelector(capSel);
        if (capEl && capEl.innerText?.trim()) {
          caption = capEl.innerText.trim();
          break;
        }
      }

      return {
        metaDesc,
        ariaLabels,
        candidateTexts,
        caption,
      };
    }, domRules);

    let views = null;
    let likes = null;
    let comments = null;
    let caption = pageData.caption;

    // Check meta description
    const metaStats = parseMetaDescription(pageData.metaDesc);
    likes = metaStats.likes;
    comments = metaStats.comments;
    if (metaStats.views !== null) views = metaStats.views;
    if (metaStats.caption && !caption) caption = metaStats.caption;

    // Scan text snippets with configured regex patterns
    const allSnippets = [...pageData.ariaLabels, ...pageData.candidateTexts];

    for (const text of allSnippets) {
      if (views === null && domRules.patterns?.views) {
        for (const patternStr of domRules.patterns.views) {
          const match = text.match(new RegExp(patternStr, 'i'));
          if (match) {
            views = parseCount(match[1]);
            break;
          }
        }
      }

      if (likes === null && domRules.patterns?.likes) {
        for (const patternStr of domRules.patterns.likes) {
          const match = text.match(new RegExp(patternStr, 'i'));
          if (match) {
            likes = parseCount(match[1]);
            break;
          }
        }
      }

      if (comments === null && domRules.patterns?.comments) {
        for (const patternStr of domRules.patterns.comments) {
          const match = text.match(new RegExp(patternStr, 'i'));
          if (match) {
            comments = parseCount(match[1]);
            break;
          }
        }
      }
    }

    const success = views !== null;
    if (success) {
      logger.debug('Tier 2: Successfully extracted reel metrics via DOM/selectors');
    }

    return {
      views,
      likes,
      comments,
      caption,
      success,
    };
  } catch (err) {
    logger.debug(`DOM extractor encountered an error: ${err.message}`);
    return { views: null, likes: null, comments: null, caption: null, success: false };
  }
}

module.exports = {
  extractFromDom,
  parseMetaDescription,
};

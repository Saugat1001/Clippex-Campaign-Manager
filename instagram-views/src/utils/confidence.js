/**
 * Confidence Scoring & Quality Assurance Engine
 * 
 * Computes a normalized confidence score (0.00 - 1.00) based on:
 * - Extraction tier source reliability
 * - Format validity and mathematical bounds
 * - Historical consistency & drop anomaly analysis
 * - Cross-field metadata coherence (likes, comments, caption)
 */

const { getConfig } = require('../config');

/**
 * Calculate multi-factor confidence score for a scraped Reel
 * 
 * @param {Object} params
 * @param {string} params.method - 'json' | 'dom' | 'failed'
 * @param {number|null} params.views - Newly extracted view count
 * @param {number|null} [params.previousViews=null] - Historical views for anomaly check
 * @param {number|null} [params.likes=null] - Extracted likes
 * @param {number|null} [params.comments=null] - Extracted comments
 * @param {string|null} [params.caption=null] - Extracted caption
 * @param {Object} [options={}] - Custom threshold overrides
 * @returns {{
 *   confidence: number,
 *   flagged: boolean,
 *   flagReason: string|null,
 *   factors: {
 *     baseScore: number,
 *     adjustments: Array<{ name: string, value: number, reason: string }>
 *   }
 * }}
 */
function calculateConfidence({
  method,
  views,
  previousViews = null,
  likes = null,
  comments = null,
  caption = null,
}, options = {}) {
  const cfg = getConfig(options);
  const rules = cfg.rules?.confidence || {
    baseScores: { json: 0.95, dom: 0.75, failed: 0.0 },
    bonuses: { hasLikesAndComments: 0.05, hasValidCaption: 0.05 },
    penalties: { suspiciousDrop: 0.50, unparseableViews: 1.0, nonNumeric: 1.0 },
    flaggedThreshold: 0.60,
  };

  const adjustments = [];
  let flagReasons = [];

  // 1. Determine Base Score by extraction Tier
  let baseScore = rules.baseScores[method] ?? 0.0;
  if (views === null || views === undefined || !Number.isFinite(views)) {
    return {
      confidence: 0.0,
      flagged: true,
      flagReason: 'Missing, null, or non-numeric view count.',
      factors: {
        baseScore: 0.0,
        adjustments: [{ name: 'unparseable_views', value: -1.0, reason: 'Views count is null or invalid' }],
      },
    };
  }

  let score = baseScore;

  // 2. Negative View Boundary Check
  if (views < 0) {
    score = 0.0;
    adjustments.push({ name: 'negative_views', value: -1.0, reason: `Negative view count (${views})` });
    flagReasons.push(`Negative view count (${views})`);
  }

  // 3. Historical Consistency & Anomaly Drop Check
  if (
    previousViews !== null &&
    previousViews !== undefined &&
    Number.isFinite(previousViews) &&
    previousViews >= 500
  ) {
    // If view count dropped by more than 80% from historical high
    if (views < previousViews * 0.20) {
      const penalty = rules.penalties.suspiciousDrop ?? 0.50;
      score -= penalty;
      const dropPct = Math.round(((previousViews - views) / previousViews) * 100);
      const reason = `Suspicious drop: View count decreased by ${dropPct}% (from ${previousViews.toLocaleString()} to ${views.toLocaleString()})`;
      adjustments.push({ name: 'suspicious_drop', value: -penalty, reason });
      flagReasons.push(reason);
    } else if (views >= previousViews) {
      // Small bonus for natural monotonic growth
      score += 0.02;
      adjustments.push({ name: 'monotonic_growth', value: 0.02, reason: 'View count increased naturally from history' });
    }
  }

  // 4. Cross-Field Metadata Coherence
  if (likes !== null && likes > 0 && comments !== null && comments >= 0) {
    const bonus = rules.bonuses.hasLikesAndComments ?? 0.05;
    score += bonus;
    adjustments.push({ name: 'cross_field_coherence', value: bonus, reason: 'Valid likes and comments co-present' });
  }

  // 5. Caption Coherence
  if (typeof caption === 'string' && caption.trim().length > 0) {
    const bonus = rules.bonuses.hasValidCaption ?? 0.05;
    score += bonus;
    adjustments.push({ name: 'caption_present', value: bonus, reason: 'Valid caption string verified' });
  }

  // Clamp confidence strictly between 0.00 and 1.00 (rounded to 2 decimals)
  const finalConfidence = Math.max(0.0, Math.min(1.0, Number(score.toFixed(2))));
  const flagged = finalConfidence < (rules.flaggedThreshold ?? 0.60) || flagReasons.length > 0;
  const flagReason = flagReasons.length > 0 ? flagReasons.join('; ') : (flagged ? `Confidence score (${finalConfidence}) is below threshold.` : null);

  return {
    confidence: finalConfidence,
    flagged,
    flagReason,
    factors: {
      baseScore,
      adjustments,
    },
  };
}

module.exports = {
  calculateConfidence,
};

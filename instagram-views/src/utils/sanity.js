/**
 * Sanity and Anomaly Checking for Scraped View Counts
 */

/**
 * Validate scraped view count and check against historical data if available.
 * 
 * @param {number|null} currentViews - Newly extracted view count
 * @param {number|null} [previousViews=null] - Historical view count from previous scrape (optional)
 * @param {Object} [options={}] - Custom thresholds
 * @returns {{ valid: boolean, flagged: boolean, reason: string|null, cleanViews: number|null }}
 */
function sanityCheckViews(currentViews, previousViews = null, options = {}) {
  const minValidViews = options.minValidViews ?? 0;
  // Maximum drop ratio allowed before flagging (e.g. dropping by more than 80% from history)
  const maxAllowedDropRatio = options.maxAllowedDropRatio ?? 0.8; 
  // Drop threshold: historical views above which drops are considered suspicious
  const dropCheckThreshold = options.dropCheckThreshold ?? 500;

  // 1. Check if view count is a valid finite integer
  if (currentViews === null || currentViews === undefined || isNaN(currentViews) || !Number.isFinite(currentViews)) {
    return {
      valid: false,
      flagged: true,
      reason: 'View count is null, undefined, or not a finite number.',
      cleanViews: null,
    };
  }

  const views = Math.floor(currentViews);

  // 2. Negative numbers check
  if (views < minValidViews) {
    return {
      valid: false,
      flagged: true,
      reason: `View count (${views}) is below minimum valid threshold (${minValidViews}).`,
      cleanViews: views,
    };
  }

  // 3. Historical consistency check (Reels views can only increase or stay roughly stable)
  if (
    previousViews !== null &&
    previousViews !== undefined &&
    Number.isFinite(previousViews) &&
    previousViews >= dropCheckThreshold
  ) {
    // If current views are significantly lower than previously recorded views
    if (views < previousViews * (1 - maxAllowedDropRatio)) {
      return {
        valid: true, // Still a number, but flagged
        flagged: true,
        reason: `Suspicious drop: View count dropped from historical ${previousViews} to ${views} (more than ${maxAllowedDropRatio * 100}% decrease).`,
        cleanViews: views,
      };
    }
  }

  return {
    valid: true,
    flagged: false,
    reason: null,
    cleanViews: views,
  };
}

module.exports = {
  sanityCheckViews,
};

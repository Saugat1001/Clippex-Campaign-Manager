/**
 * Adaptive Backoff & Dynamic Jitter Controller for Human-like Navigation & Rate Limiting
 */

/**
 * Returns a random integer between min and max (inclusive)
 * @param {number} min
 * @param {number} max
 * @returns {number}
 */
function getRandomInt(min, max) {
  const low = Math.ceil(min);
  const high = Math.floor(max);
  return Math.floor(Math.random() * (high - low + 1)) + low;
}

/**
 * Sleep for a specified number of milliseconds
 * @param {number} ms
 * @returns {Promise<void>}
 */
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

class AdaptiveDelayController {
  constructor(options = {}) {
    this.baseMinMs = options.baseMinMs || 2000;
    this.baseMaxMs = options.baseMaxMs || 4500;
    this.maxCapMs = options.maxCapMs || 25000;
    this.backoffMultiplier = options.backoffMultiplier || 1.5;
    
    // Internal streak tracking
    this.consecutiveFailures = 0;
    this.consecutiveSuccesses = 0;
  }

  /**
   * Record outcome of a scrape attempt to adapt future delays
   * @param {boolean} success
   * @param {boolean} [flagged=false]
   */
  recordOutcome(success, flagged = false) {
    if (success && !flagged) {
      this.consecutiveSuccesses++;
      this.consecutiveFailures = Math.max(0, this.consecutiveFailures - 1);
    } else {
      this.consecutiveFailures++;
      this.consecutiveSuccesses = 0;
    }
  }

  /**
   * Calculate current adaptive jitter range
   * @returns {{ minMs: number, maxMs: number, delayMs: number }}
   */
  getDelayParams() {
    const penaltyFactor = Math.pow(this.backoffMultiplier, Math.min(this.consecutiveFailures, 5));
    const minMs = Math.min(this.maxCapMs, Math.round(this.baseMinMs * penaltyFactor));
    const maxMs = Math.min(this.maxCapMs, Math.round(this.baseMaxMs * penaltyFactor));
    const delayMs = getRandomInt(minMs, maxMs);

    return { minMs, maxMs, delayMs };
  }

  /**
   * Sleep for an adaptively computed jitter duration
   * @returns {Promise<number>} Actual elapsed delay in ms
   */
  async wait() {
    const { delayMs } = this.getDelayParams();
    await sleep(delayMs);
    return delayMs;
  }

  /**
   * Reset backoff state to baseline
   */
  reset() {
    this.consecutiveFailures = 0;
    this.consecutiveSuccesses = 0;
  }
}

const defaultController = new AdaptiveDelayController();

/**
 * Standard randomized delay
 * @param {number} minMs
 * @param {number} maxMs
 * @returns {Promise<number>}
 */
async function randomDelay(minMs = 2000, maxMs = 5000) {
  const ms = getRandomInt(minMs, maxMs);
  await sleep(ms);
  return ms;
}

module.exports = {
  getRandomInt,
  sleep,
  randomDelay,
  AdaptiveDelayController,
  adaptiveDelay: defaultController,
};

/**
 * Pure In-Memory Rolling-Window Circuit Breaker for Extraction Tiers
 * 
 * States:
 * - CLOSED: Normal operation, all requests pass through.
 * - OPEN: Failure threshold exceeded, requests are rejected/skipped immediately.
 * - HALF_OPEN: Cooldown expired, allows limited probe requests to verify recovery.
 */

const { logger } = require('../logger');

const CIRCUIT_STATES = {
  CLOSED: 'CLOSED',
  OPEN: 'OPEN',
  HALF_OPEN: 'HALF_OPEN',
};

class TierCircuitBreaker {
  /**
   * @param {Object} [options={}]
   * @param {number} [options.windowSize=50] - Number of recent samples in rolling window
   * @param {number} [options.failureThresholdRatio=0.55] - Ratio above which circuit trips OPEN
   * @param {number} [options.minRequests=8] - Minimum sample count before circuit can trip
   * @param {number} [options.cooldownPeriodMs=180000] - Duration in ms to stay OPEN before HALF_OPEN
   * @param {number} [options.halfOpenProbes=3] - Successful probes needed in HALF_OPEN to reset to CLOSED
   */
  constructor(options = {}) {
    this.windowSize = options.windowSize || 50;
    this.failureThresholdRatio = options.failureThresholdRatio || 0.55;
    this.minRequests = options.minRequests || 8;
    this.cooldownPeriodMs = options.cooldownPeriodMs || 180000;
    this.halfOpenProbes = options.halfOpenProbes || 3;

    // In-memory state tracking per tier (e.g. 'json', 'dom')
    this.tiers = new Map();
  }

  /**
   * Retrieve or initialize tier breaker state
   * @param {string} tier
   * @private
   */
  _getTierState(tier) {
    if (!this.tiers.has(tier)) {
      this.tiers.set(tier, {
        state: CIRCUIT_STATES.CLOSED,
        samples: [], // Array of { success: boolean, timestamp: number, latencyMs: number }
        openedAt: null,
        halfOpenSuccessCount: 0,
        totalExecutions: 0,
        totalSuccesses: 0,
        totalFailures: 0,
      });
    }
    return this.tiers.get(tier);
  }

  /**
   * Check if execution for a tier is currently permitted
   * @param {string} tier
   * @returns {{ allowed: boolean, state: string, reason?: string }}
   */
  canExecute(tier) {
    const tierData = this._getTierState(tier);
    const now = Date.now();

    if (tierData.state === CIRCUIT_STATES.CLOSED) {
      return { allowed: true, state: CIRCUIT_STATES.CLOSED };
    }

    if (tierData.state === CIRCUIT_STATES.OPEN) {
      // Check if cooldown has elapsed to transition to HALF_OPEN
      if (now - tierData.openedAt >= this.cooldownPeriodMs) {
        this._transition(tier, CIRCUIT_STATES.HALF_OPEN, 'Cooldown period elapsed. Probing for recovery.');
        return { allowed: true, state: CIRCUIT_STATES.HALF_OPEN };
      }

      const remainingCooldownSec = Math.ceil((this.cooldownPeriodMs - (now - tierData.openedAt)) / 1000);
      return {
        allowed: false,
        state: CIRCUIT_STATES.OPEN,
        reason: `Circuit for tier '${tier}' is OPEN. Retry in ${remainingCooldownSec}s.`,
      };
    }

    if (tierData.state === CIRCUIT_STATES.HALF_OPEN) {
      return { allowed: true, state: CIRCUIT_STATES.HALF_OPEN };
    }

    return { allowed: true, state: CIRCUIT_STATES.CLOSED };
  }

  /**
   * Record a successful tier execution
   * @param {string} tier
   * @param {number} [latencyMs=0]
   */
  recordSuccess(tier, latencyMs = 0) {
    const tierData = this._getTierState(tier);
    tierData.totalExecutions++;
    tierData.totalSuccesses++;

    this._addSample(tierData, true, latencyMs);

    if (tierData.state === CIRCUIT_STATES.HALF_OPEN) {
      tierData.halfOpenSuccessCount++;
      logger.debug(`Tier '${tier}' probe success (${tierData.halfOpenSuccessCount}/${this.halfOpenProbes})`);

      if (tierData.halfOpenSuccessCount >= this.halfOpenProbes) {
        this._transition(tier, CIRCUIT_STATES.CLOSED, 'Probing successful. Restoring normal traffic.');
        tierData.samples = []; // Reset window after recovery
        tierData.halfOpenSuccessCount = 0;
      }
    }
  }

  /**
   * Record a failed tier execution
   * @param {string} tier
   * @param {Error|string} [error]
   * @param {number} [latencyMs=0]
   */
  recordFailure(tier, error = null, latencyMs = 0) {
    const tierData = this._getTierState(tier);
    tierData.totalExecutions++;
    tierData.totalFailures++;

    this._addSample(tierData, false, latencyMs);

    if (tierData.state === CIRCUIT_STATES.HALF_OPEN) {
      // If a failure occurs while probing in HALF_OPEN, immediately reopen
      this._transition(tier, CIRCUIT_STATES.OPEN, `Probe failed during HALF_OPEN state: ${error?.message || error || 'Unknown error'}`);
      return;
    }

    if (tierData.state === CIRCUIT_STATES.CLOSED) {
      // Evaluate rolling window failure rate
      if (tierData.samples.length >= this.minRequests) {
        const failureCount = tierData.samples.filter((s) => !s.success).length;
        const failureRate = failureCount / tierData.samples.length;

        if (failureRate >= this.failureThresholdRatio) {
          const successRate = ((1 - failureRate) * 100).toFixed(1);
          this._transition(
            tier,
            CIRCUIT_STATES.OPEN,
            `Success rate dropped to ${successRate}% (failure threshold: ${this.failureThresholdRatio * 100}%). Tripping circuit.`
          );
        }
      }
    }
  }

  /**
   * Internal transition helper
   * @private
   */
  _transition(tier, newState, reason) {
    const tierData = this._getTierState(tier);
    const oldState = tierData.state;
    tierData.state = newState;

    if (newState === CIRCUIT_STATES.OPEN) {
      tierData.openedAt = Date.now();
      tierData.halfOpenSuccessCount = 0;
    } else if (newState === CIRCUIT_STATES.CLOSED) {
      tierData.openedAt = null;
      tierData.halfOpenSuccessCount = 0;
    }

    logger.warn(`Circuit Breaker [${tier.toUpperCase()}]: ${oldState} -> ${newState} (${reason})`);
  }

  /**
   * Add sample to rolling window
   * @private
   */
  _addSample(tierData, success, latencyMs) {
    tierData.samples.push({
      success,
      timestamp: Date.now(),
      latencyMs,
    });

    if (tierData.samples.length > this.windowSize) {
      tierData.samples.shift();
    }
  }

  /**
   * Get diagnostic snapshot for all tiers
   * @returns {Object}
   */
  getStatus() {
    const status = {};
    for (const [tier, data] of this.tiers.entries()) {
      const recentTotal = data.samples.length;
      const recentFailures = data.samples.filter((s) => !s.success).length;
      const failureRate = recentTotal > 0 ? Number((recentFailures / recentTotal).toFixed(2)) : 0;
      const successRate = Number((1 - failureRate).toFixed(2));

      status[tier] = {
        state: data.state,
        failureRate,
        successRate,
        recentSamples: recentTotal,
        totalExecutions: data.totalExecutions,
        totalSuccesses: data.totalSuccesses,
        totalFailures: data.totalFailures,
      };
    }
    return status;
  }

  /**
   * Reset breaker state for testing or manual recovery
   * @param {string} [tier]
   */
  reset(tier = null) {
    if (tier && this.tiers.has(tier)) {
      this.tiers.delete(tier);
    } else {
      this.tiers.clear();
    }
  }
}

// Global default singleton breaker
const defaultCircuitBreaker = new TierCircuitBreaker();

module.exports = {
  TierCircuitBreaker,
  circuitBreaker: defaultCircuitBreaker,
  CIRCUIT_STATES,
};

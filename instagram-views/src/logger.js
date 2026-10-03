/**
 * Structured Logger for reel-scraper
 */

const LEVELS = {
  debug: 0,
  info: 1,
  warn: 2,
  error: 3,
};

class Logger {
  constructor(options = {}) {
    this.level = options.logLevel || process.env.LOG_LEVEL || 'info';
    this.customHandler = options.onLog || null;
  }

  shouldLog(level) {
    return (LEVELS[level] ?? 1) >= (LEVELS[this.level] ?? 1);
  }

  formatTimestamp() {
    return new Date().toISOString();
  }

  log(level, message, meta = {}) {
    if (!this.shouldLog(level)) return;

    const entry = {
      timestamp: this.formatTimestamp(),
      level: level.toUpperCase(),
      message,
      ...meta,
    };

    if (this.customHandler) {
      this.customHandler(entry);
    }

    const metaStr = Object.keys(meta).length > 0 ? ` ${JSON.stringify(meta)}` : '';
    const prefix = `[${entry.timestamp}] [${entry.level}]`;

    switch (level) {
      case 'error':
        console.error(`${prefix} ${message}${metaStr}`);
        break;
      case 'warn':
        console.warn(`${prefix} ${message}${metaStr}`);
        break;
      case 'debug':
        console.debug(`${prefix} ${message}${metaStr}`);
        break;
      default:
        console.log(`${prefix} ${message}${metaStr}`);
        break;
    }
  }

  debug(msg, meta) { this.log('debug', msg, meta); }
  info(msg, meta) { this.log('info', msg, meta); }
  warn(msg, meta) { this.log('warn', msg, meta); }
  error(msg, meta) { this.log('error', msg, meta); }

  /**
   * Special helper to record scrape attempt telemetry
   * Required format: username, reel ID, method used, success/failure, timestamp, error message if any
   */
  logScrapeAttempt({ username, reelId, method, success, stats = null, error = null }) {
    this.info(`Scrape attempt for reel ${reelId || 'unknown'} (@${username || 'unknown'})`, {
      telemetry: {
        username: username || null,
        reelId: reelId || null,
        method: method || 'unknown',
        success: Boolean(success),
        timestamp: this.formatTimestamp(),
        views: stats?.views ?? null,
        likes: stats?.likes ?? null,
        comments: stats?.comments ?? null,
        errorMessage: error ? (error.message || String(error)) : null,
      },
    });
  }
}

const defaultLogger = new Logger();

module.exports = {
  Logger,
  logger: defaultLogger,
};

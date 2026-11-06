/**
 * Puppeteer + Stealth Browser and Session Management
 */

const fs = require('fs');
const puppeteer = require('puppeteer-extra');
const StealthPlugin = require('puppeteer-extra-plugin-stealth');
const { getConfig } = require('./config');
const { logger } = require('./logger');

// Register stealth plugin
puppeteer.use(StealthPlugin());

/**
 * Launch a stealth Puppeteer browser instance
 * @param {Object} [options={}]
 * @returns {Promise<import('puppeteer').Browser>}
 */
async function initBrowser(options = {}) {
  const cfg = getConfig(options);

  const args = [
    '--no-sandbox',
    '--disable-setuid-sandbox',
    '--disable-dev-shm-usage',
    '--disable-gpu',
    '--disable-infobars',
    '--window-position=0,0',
    '--ignore-certificate-errors',
    '--ignore-certificate-errors-spki-list',
    '--disable-accelerated-2d-canvas',
    '--no-first-run',
    `--window-size=${cfg.defaultViewport.width},${cfg.defaultViewport.height}`,
  ];

  // Plug-in proxy rotation/server if specified
  if (cfg.proxy) {
    args.push(`--proxy-server=${cfg.proxy}`);
    logger.debug(`Configured browser proxy: ${cfg.proxy}`);
  }

  logger.debug(`Launching browser (headless: ${cfg.headless})...`);

  const executablePath = process.env.PUPPETEER_EXECUTABLE_PATH || (process.platform === 'linux' ? '/usr/bin/chromium' : undefined);

  const browser = await puppeteer.launch({
    headless: cfg.headless ? 'new' : false,
    executablePath,
    args,
    defaultViewport: cfg.defaultViewport,
  });

  return browser;
}

/**
 * Load Instagram session cookies from a JSON file into the page/browser context.
 * Supports standard cookie array format from extensions (EditThisCookie, Cookie-Editor).
 * 
 * @param {import('puppeteer').Page} page
 * @param {string} [customCookiesPath]
 * @returns {Promise<boolean>} Whether cookies were loaded successfully
 */
async function loadCookies(page, customCookiesPath = null) {
  const cfg = getConfig({ cookiesPath: customCookiesPath });
  const cookiesPath = cfg.cookiesPath;

  if (!cookiesPath || !fs.existsSync(cookiesPath)) {
    logger.debug(`No cookies file found at: ${cookiesPath}. Proceeding as unauthenticated.`);
    return false;
  }

  try {
    const rawData = fs.readFileSync(cookiesPath, 'utf-8');
    const cookies = JSON.parse(rawData);

    if (!Array.isArray(cookies) || cookies.length === 0) {
      logger.warn(`Cookies file at ${cookiesPath} is empty or not an array.`);
      return false;
    }

    // Format and sanitize cookies for Puppeteer
    const formattedCookies = cookies.map((cookie) => {
      const sanitized = {
        name: cookie.name,
        value: cookie.value,
        domain: cookie.domain || '.instagram.com',
        path: cookie.path || '/',
        httpOnly: Boolean(cookie.httpOnly),
        secure: Boolean(cookie.secure),
      };

      if (cookie.expirationDate || cookie.expires) {
        sanitized.expires = Math.floor(cookie.expirationDate || cookie.expires);
      }

      if (cookie.sameSite && ['Strict', 'Lax', 'None'].includes(cookie.sameSite)) {
        sanitized.sameSite = cookie.sameSite;
      }

      return sanitized;
    });

    await page.setCookie(...formattedCookies);
    logger.info(`Loaded ${formattedCookies.length} session cookies from ${cookiesPath}`);
    return true;
  } catch (err) {
    logger.warn(`Failed to parse or apply cookies from ${cookiesPath}: ${err.message}`);
    return false;
  }
}

/**
 * Create and configure a new stealth page
 * @param {import('puppeteer').Browser} browser
 * @param {Object} [options={}]
 * @returns {Promise<import('puppeteer').Page>}
 */
async function createPage(browser, options = {}) {
  const cfg = getConfig(options);
  const page = await browser.newPage();

  await page.setUserAgent(cfg.userAgent);
  await page.setViewport(cfg.defaultViewport);
  page.setDefaultNavigationTimeout(cfg.navigationTimeoutMs);

  // Set default extra headers to resemble real browser
  await page.setExtraHTTPHeaders({
    'Accept-Language': 'en-US,en;q=0.9',
  });

  // Load cookies if available
  await loadCookies(page, cfg.cookiesPath);

  return page;
}

/**
 * Safe browser shutdown
 * @param {import('puppeteer').Browser} browser
 */
async function closeBrowser(browser) {
  if (browser) {
    try {
      await Promise.race([
        browser.close(),
        new Promise((_, reject) => setTimeout(() => reject(new Error('Browser close timeout')), 4000))
      ]);
    } catch (err) {
      try {
        if (browser.process() && !browser.process().killed) {
          browser.process().kill('SIGKILL');
        }
      } catch (_) {}
    }
  }
}

module.exports = {
  initBrowser,
  loadCookies,
  createPage,
  closeBrowser,
};

const puppeteer = require('puppeteer-extra');
const StealthPlugin = require('puppeteer-extra-plugin-stealth');

puppeteer.use(StealthPlugin());

/**
 * Extracts playCount, diggCount (likes), commentCount, and shareCount from TikTok video URL
 * @param {string} videoUrl 
 */
async function scrapeTiktokVideoStats(videoUrl) {
  let browser = null;
  try {
    browser = await puppeteer.launch({
      headless: 'new', // new headless mode
      args: [
        '--no-sandbox',
        '--disable-setuid-sandbox',
        '--disable-dev-shm-usage',
        '--disable-gpu',
        '--no-zygote',
        '--single-process',
        '--disable-extensions',
        '--disable-background-networking',
        '--disable-default-apps',
        '--disable-sync',
        '--mute-audio',
        '--no-first-run',
        '--disable-accelerated-2d-canvas',
        '--disable-infobars',
        '--window-position=0,0',
        '--ignore-certificate-errors',
        '--ignore-certificate-errors-spki-list',
        '--js-flags=--max-old-space-size=128'
      ]
    });

    const page = await browser.newPage();
    
    // Abort media, images, stylesheets, and fonts to save memory (<50MB RAM) and speed up execution
    await page.setRequestInterception(true);
    page.on('request', (req) => {
      const type = req.resourceType();
      if (['image', 'media', 'font', 'stylesheet'].includes(type)) {
        req.abort();
      } else {
        req.continue();
      }
    });
    
    // Set common headers to mimic a real user
    await page.setExtraHTTPHeaders({
      'Accept-Language': 'en-US,en;q=0.9',
    });
    
    // Add some fake cookies to bypass initial checks if needed
    await page.setCookie({
      name: 'tt_webid_v2',
      value: '69' + Math.floor(Math.random() * 1000000000000000),
      domain: '.tiktok.com',
      path: '/',
    });

    await page.goto(videoUrl, { waitUntil: 'domcontentloaded', timeout: 30000 });
    
    // Wait for the rehydration data to appear (vital for vt.tiktok.com redirects)
    try {
      await page.waitForSelector('#__UNIVERSAL_DATA_FOR_REHYDRATION__', { timeout: 30000 });
      // Give it a brief moment to parse the JSON internally
      await new Promise(r => setTimeout(r, 1000));
    } catch (e) {
      // ignore timeout, we will just fallback
    }
    
    // TikTok embeds page state in a script tag id="__UNIVERSAL_DATA_FOR_REHYDRATION__"
    const stats = await page.evaluate(() => {
      try {
        const scriptTag = document.getElementById('__UNIVERSAL_DATA_FOR_REHYDRATION__');
        if (scriptTag) {
          const data = JSON.parse(scriptTag.textContent);
          
          // Try to locate the ItemModule which contains video stats
          const itemModule = data?.__DEFAULT_SCOPE__?.['webapp.video-detail']?.itemInfo?.itemStruct || 
                             data?.__DEFAULT_SCOPE__?.['webapp.user-detail']?.userInfo?.user;
                             
          if (itemModule && itemModule.stats) {
            return {
              views: itemModule.stats.playCount,
              likes: itemModule.stats.diggCount,
              comments: itemModule.stats.commentCount,
              shares: itemModule.stats.shareCount,
              caption: itemModule.desc || null,
              method: 'json',
              success: true
            };
          }
          
          // Alternative fallback for different state structures
          // Search recursively for playCount
          let foundStats = null;
          const searchObj = (obj) => {
            if (foundStats || !obj || typeof obj !== 'object') return;
            if (obj.playCount !== undefined && obj.diggCount !== undefined) {
              foundStats = {
                views: obj.playCount,
                likes: obj.diggCount,
                comments: obj.commentCount,
                shares: obj.shareCount,
                caption: null,
                method: 'json-fallback',
                success: true
              };
              return;
            }
            Object.values(obj).forEach(searchObj);
          };
          searchObj(data);
          
          if (foundStats) return foundStats;
        }

        // DOM Fallback (if json fails)
        // Note: TikTok DOM classes change frequently, this is a basic heuristic
        const viewEl = document.querySelector('[data-e2e="video-views"]');
        if (viewEl) {
          return {
            views: viewEl.textContent.trim(),
            method: 'dom',
            success: true
          };
        }
        
      } catch (err) {
        return { success: false, error: err.message };
      }
      
      return { success: false, error: 'Could not find stats in JSON or DOM' };
    });

    // --- NEW FALLBACK: CREATOR PROFILE GRID ---
    // If we failed to get views, try going to the creator's profile
    if (!stats.success && page.url().includes('@')) {
      const match = page.url().match(/@([a-zA-Z0-9_.-]+)\/video\/(\d+)/);
      if (match) {
        const username = match[1];
        const videoId = match[2];
        await page.goto(`https://www.tiktok.com/@${username}`, { waitUntil: 'domcontentloaded', timeout: 30000 });
        await new Promise(r => setTimeout(r, 2000));
        
        const gridStats = await page.evaluate((vid) => {
          // Find the link wrapping the video
          const link = document.querySelector(`a[href*="${vid}"]`);
          if (link) {
            const container = link.closest('div');
            // Look for strong tag or div that usually holds the views (e.g. 1.2M, 500K)
            const viewTag = container.querySelector('strong') || container.querySelector('[data-e2e="video-views"]');
            if (viewTag) {
              return {
                views: viewTag.textContent.trim(),
                method: 'creator_grid',
                success: true
              };
            }
          }
          return null;
        }, videoId);

        if (gridStats) {
          return gridStats;
        }
      }
    }

    return stats;
  } catch (err) {
    return { success: false, error: err.message };
  } finally {
    if (browser) {
      try {
        await browser.close();
      } catch (e) {
        // ignore errors on close
      }
    }
  }
}

module.exports = {
  scrapeTiktokVideoStats
};

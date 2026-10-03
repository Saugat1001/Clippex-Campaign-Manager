/**
 * Live test script for reel-scraper v2.0 (100% Free)
 * 
 * Usage:
 *   node test.js [username|reelUrl] [limit]
 * 
 * Examples:
 *   node test.js saketgokhale 3
 *   node test.js https://www.instagram.com/reel/DFxyz890/
 */

require('dotenv').config();
const { scrapeAccountReels, scrapeReelStats, circuitBreaker } = require('./src');

async function runTest() {
  const target = process.argv[2] || 'saketgokhale';
  const limit = parseInt(process.argv[3], 10) || 3;
  const isDirectReel = target.includes('instagram.com/reel/') || target.includes('instagram.com/reels/') || target.includes('instagram.com/p/') || target.startsWith('reel/');

  console.log('====================================================');
  console.log('         REEL-SCRAPER v2.0 TEST RUNNER (100% FREE)  ');
  console.log('====================================================');
  console.log(`Target          : ${target}`);
  console.log(`Mode            : ${isDirectReel ? 'Single Reel Scrape' : `Account Batch Scrape (limit: ${limit})`}`);
  console.log(`Headless Mode   : ${process.env.SCRAPER_HEADLESS !== 'false'}`);
  console.log(`Cookies Path    : ${process.env.IG_COOKIES_PATH || './cookies.json'}`);
  console.log(`Architecture    : 2-Tier Config-Driven (JSON -> DOM) with Circuit Breakers`);
  console.log('----------------------------------------------------\n');

  try {
    if (isDirectReel) {
      console.log(`[1/1] Scraping single reel: ${target}...`);
      const reel = await scrapeReelStats(target);

      console.log('\n====================================================');
      console.log('                 SCRAPE RESULTS                     ');
      console.log('====================================================');
      console.log(`Shortcode     : ${reel.shortcode}`);
      console.log(`URL           : ${reel.url}`);
      console.log(`Views         : ${reel.views !== null ? reel.views.toLocaleString() : 'N/A'}`);
      console.log(`Method        : ${reel.method.toUpperCase()}`);
      console.log(`Confidence    : ${(reel.confidence * 100).toFixed(0)}%`);
      console.log(`Success       : ${reel.success}`);
      console.log(`Flagged       : ${reel.flagged ? `YES (${reel.flagReason})` : 'NO'}`);
      console.log(`Caption       : ${reel.caption ? reel.caption.substring(0, 100) + '...' : 'None'}`);
      console.log(`Tier Attempts : ${JSON.stringify(reel.tierAttempts)}`);
      console.log(`Latency       : ${reel.durationMs}ms`);
      console.log('====================================================');
      return;
    }

    console.log(`[1/2] Scraping recent reels for @${target}...`);
    const result = await scrapeAccountReels(target, {
      limit,
      historicalStats: {},
    });

    console.log('\n====================================================');
    console.log('                 SCRAPE RESULTS                     ');
    console.log('====================================================');
    console.log(`Account         : @${result.username}`);
    console.log(`Total Found     : ${result.totalScraped}`);
    console.log(`Successful      : ${result.totalSuccess}`);
    console.log(`Avg Confidence  : ${(result.averageConfidence * 100).toFixed(0)}%`);
    console.log(`Flagged         : ${result.totalFlagged}`);
    console.log(`Duration        : ${result.durationMs}ms`);
    console.log(`Circuit Status  : ${JSON.stringify(result.circuitStatus)}`);
    console.log('----------------------------------------------------');

    if (result.reels.length === 0) {
      console.log('No reels retrieved. Tips:');
      console.log('1. Supply valid cookies in cookies.json if Instagram blocks anonymous browsing.');
      console.log('2. Or test a specific reel directly: node test.js https://www.instagram.com/reel/SHORTCODE/');
    } else {
      result.reels.forEach((reel, index) => {
        console.log(`\nReel #${index + 1}: [${reel.shortcode}]`);
        console.log(`  URL        : ${reel.url}`);
        console.log(`  Views      : ${reel.views !== null ? reel.views.toLocaleString() : 'N/A'}`);
        console.log(`  Method     : ${reel.method.toUpperCase()}`);
        console.log(`  Confidence : ${(reel.confidence * 100).toFixed(0)}%`);
        console.log(`  Flagged    : ${reel.flagged ? `YES (${reel.flagReason})` : 'NO'}`);
        console.log(`  Caption    : ${reel.caption ? reel.caption.substring(0, 80) + '...' : 'None'}`);
      });
    }

    console.log('\n====================================================');
    console.log('Test completed successfully.');
  } catch (err) {
    console.error('\nTest run encountered an error:', err);
    process.exit(1);
  }
}

runTest();

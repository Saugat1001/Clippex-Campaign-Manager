const { scrapeTiktokVideoStats } = require('./index');

async function runTest() {
  const url = process.argv[2] || 'https://www.tiktok.com/@tiktok/video/7106594312292453675';
  
  console.log('====================================================');
  console.log('         TIKTOK SCRAPER TEST RUNNER                 ');
  console.log('====================================================');
  console.log(`Target: ${url}\n`);
  
  console.log('Scraping...');
  const t0 = Date.now();
  const result = await scrapeTiktokVideoStats(url);
  const latency = Date.now() - t0;
  
  console.log('\n====================================================');
  console.log('                 SCRAPE RESULTS                     ');
  console.log('====================================================');
  if (result.success) {
    console.log(`Views         : ${result.views ? result.views.toLocaleString() : 'N/A'}`);
    console.log(`Likes         : ${result.likes ? result.likes.toLocaleString() : 'N/A'}`);
    console.log(`Comments      : ${result.comments ? result.comments.toLocaleString() : 'N/A'}`);
    console.log(`Shares        : ${result.shares ? result.shares.toLocaleString() : 'N/A'}`);
    console.log(`Method        : ${result.method.toUpperCase()}`);
    console.log(`Caption       : ${result.caption ? result.caption.substring(0, 50) + '...' : 'None'}`);
  } else {
    console.log(`STATUS        : FAILED`);
    console.log(`ERROR         : ${result.error}`);
  }
  console.log(`Latency       : ${latency}ms`);
  console.log('====================================================');
}

runTest();

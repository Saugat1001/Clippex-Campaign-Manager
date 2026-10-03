const puppeteer = require('puppeteer-extra');
const StealthPlugin = require('puppeteer-extra-plugin-stealth');
const fs = require('fs');

puppeteer.use(StealthPlugin());

async function run() {
  const browser = await puppeteer.launch({
    headless: 'new',
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });
  const page = await browser.newPage();
  await page.setExtraHTTPHeaders({ 'Accept-Language': 'en-US,en;q=0.9' });
  
  console.log("Navigating to TikTok...");
  await page.goto('https://vt.tiktok.com/ZSbmnddfp/', { waitUntil: 'networkidle2', timeout: 30000 });
  console.log("Current URL:", page.url());
  
  await new Promise(r => setTimeout(r, 5000));
  
  console.log("Taking screenshot...");
  await page.screenshot({ path: 'debug.png', fullPage: true });
  const html = await page.content();
  fs.writeFileSync('debug.html', html);
  
  await browser.close();
  console.log("Done");
}

run().catch(console.error);

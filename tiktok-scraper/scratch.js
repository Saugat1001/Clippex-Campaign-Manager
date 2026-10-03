const puppeteer = require('puppeteer-extra');
const StealthPlugin = require('puppeteer-extra-plugin-stealth');
const fs = require('fs');

puppeteer.use(StealthPlugin());

(async () => {
  const browser = await puppeteer.launch({ headless: 'new', args: ['--no-sandbox'] });
  const page = await browser.newPage();
  
  await page.goto('https://vt.tiktok.com/ZSbyCX7fU/', { waitUntil: 'networkidle2' });
  await new Promise(r => setTimeout(r, 3000));
  
  const html = await page.content();
  fs.writeFileSync('tiktok_debug.html', html);
  await page.screenshot({ path: 'tiktok_screenshot.png' });
  
  console.log("Redirected URL:", page.url());
  
  await browser.close();
})();

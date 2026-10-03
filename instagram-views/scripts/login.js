/**
 * Interactive Instagram Login Helper
 * 
 * Launches a visible browser window. You log into Instagram once.
 * It automatically exports and saves your cookies to cookies.json!
 */

const readline = require('readline');
const fs = require('fs');
const path = require('path');
const puppeteer = require('puppeteer-extra');
const StealthPlugin = require('puppeteer-extra-plugin-stealth');

puppeteer.use(StealthPlugin());

const COOKIES_PATH = path.resolve(__dirname, '..', 'cookies.json');

async function interactiveLogin() {
  console.log('\n====================================================');
  console.log('       INSTAGRAM ONE-TIME SESSION LOGIN HELPER      ');
  console.log('====================================================');
  console.log('1. A visible Chrome browser window will open.');
  console.log('2. Log into your Instagram account normally.');
  console.log('3. Return here and press ENTER when you are logged in.');
  console.log('====================================================\n');

  const browser = await puppeteer.launch({
    headless: false, // Visible window
    defaultViewport: null,
    args: ['--start-maximized', '--no-sandbox'],
  });

  const page = await browser.newPage();
  await page.goto('https://www.instagram.com/accounts/login/', {
    waitUntil: 'domcontentloaded',
  });

  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
  });

  await new Promise((resolve) => {
    rl.question('\n👉 Press ENTER here after you have logged in on Instagram... ', () => {
      rl.close();
      resolve();
    });
  });

  console.log('\nExtracting session cookies...');
  const cookies = await page.cookies();

  fs.writeFileSync(COOKIES_PATH, JSON.stringify(cookies, null, 2), 'utf8');

  console.log(`\n✓ Successfully saved ${cookies.length} session cookies to:`);
  console.log(`  ${COOKIES_PATH}`);
  console.log('\nYou can now scrape all accounts (including @indiasgotlatent) with 100% access!\n');

  await browser.close();
}

interactiveLogin().catch((err) => {
  console.error('Login error:', err);
  process.exit(1);
});

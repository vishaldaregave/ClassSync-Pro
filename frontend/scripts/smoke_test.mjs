import puppeteer from 'puppeteer-core';
import fs from 'fs';
import path from 'path';

const EDGE_PATH = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const SCREENSHOT_DIR = path.resolve('../docs/screenshots/en');

if (!fs.existsSync(SCREENSHOT_DIR)) {
  fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
}

const routes = [
  { name: 'landing', path: '/' },
  { name: 'dashboard', path: '/course' },
  { name: 'help', path: '/help' },
  { name: 'settings', path: '/settings' },
  { name: 'meeting', path: '/meeting' },
  { name: 'tags', path: '/tags' },
  { name: 'reference', path: '/reference' },
  { name: 'login', path: '/login' },
  { name: 'register', path: '/register' },
];

async function run() {
  console.log('Launching headless browser smoke test with Edge...');
  const browser = await puppeteer.launch({
    executablePath: EDGE_PATH,
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-gpu']
  });

  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 800 });

  // Ensure English locale is set in localStorage before any script runs
  await page.evaluateOnNewDocument(() => {
    localStorage.setItem('eeclass_locale', 'en');
    localStorage.setItem('i18nextLng', 'en');
  });

  const results = [];

  for (const r of routes) {
    const url = `http://localhost:3000${r.path}`;
    console.log(`Navigating to ${r.name} (${url})...`);
    try {
      await page.goto(url, { waitUntil: 'networkidle0', timeout: 15000 });
      // Small pause to allow React transitions/animations to settle
      await new Promise(res => setTimeout(res, 1000));

      const screenshotFile = path.join(SCREENSHOT_DIR, `${r.name}.png`);
      await page.screenshot({ path: screenshotFile, fullPage: false });

      // Check for missing key placeholders
      const pageText = await page.evaluate(() => document.body.innerText || '');
      const missingKeys = pageText.match(/missingKey:[^\s]+/g) || [];

      // Check if CJK appears unexpectedly
      const cjkMatches = pageText.match(/[\u4e00-\u9fff]/g) || [];

      results.push({
        name: r.name,
        path: r.path,
        status: 'OK',
        screenshot: screenshotFile,
        missingKeysCount: missingKeys.length,
        cjkCount: cjkMatches.length,
      });

      console.log(`  -> Saved screenshot: docs/screenshots/en/${r.name}.png (Missing keys: ${missingKeys.length}, CJK in DOM: ${cjkMatches.length})`);
    } catch (e) {
      console.error(`  -> Failed on ${r.name}: ${e.message}`);
      results.push({
        name: r.name,
        path: r.path,
        status: 'ERROR',
        error: e.message
      });
    }
  }

  await browser.close();

  console.log('\nSmoke Test Summary:');
  console.table(results);

  const failures = results.filter(r => r.status === 'ERROR' || r.missingKeysCount > 0);
  if (failures.length > 0) {
    console.error('Smoke test failed on some routes!');
    process.exit(1);
  } else {
    console.log('All routes loaded and rendered in English successfully!');
    process.exit(0);
  }
}

run().catch(err => {
  console.error('Fatal smoke test error:', err);
  process.exit(1);
});

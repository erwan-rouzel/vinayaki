// Runs in the container of agent/pictures.py: a browser opens pages of a built site (/site) and takes pictures of them.
// There is no network there: every address of the site is answered from its files, any other one is refused and named.
// Argument: {origin, pages, beside: {address: folder}}. Prints {pictures: [{name, page, data}], missing, outside, failed}.
const fs = require('fs');
const path = require('path');
const mcp = '/usr/local/lib/node_modules/@playwright/mcp';               // the browser tool of the image brings it
const { chromium } = require(require.resolve('playwright-core', { paths: [mcp] }));

const DEVICES = {
  desktop: { viewport: { width: 1280, height: 800 }, slice: 1560 },
  phone: { viewport: { width: 390, height: 844 }, deviceScaleFactor: 1.5, isMobile: true, hasTouch: true, slice: 1040 },
};
const SLICES = 4;                    // pictures of a page, from its top, or from the place named after #, downwards
const { origin, pages, beside } = JSON.parse(process.argv[2]);
const missing = new Set(), outside = new Set(), failed = new Set(), pictures = [];

function fileOf(pathname) {
  let asked;
  try { asked = path.normalize(decodeURIComponent(pathname)); } catch { return null; }
  const under = Object.keys(beside).find((a) => `${asked}/`.startsWith(`${a}/`));
  const name = under ? path.join(beside[under], asked.slice(under.length)) : path.join('/site', asked);
  return [name, path.join(name, 'index.html')].find((f) => fs.existsSync(f) && fs.statSync(f).isFile());
}

async function answer(route) {
  const url = new URL(route.request().url());
  if (url.origin !== origin) {
    outside.add(url.host);
    return route.abort();
  }
  const file = fileOf(url.pathname);
  if (!file) {
    missing.add(url.pathname);
    return route.fulfill({ status: 404, contentType: 'text/html; charset=utf-8', body: '404' });
  }
  return route.fulfill({ path: file, ...(file.endsWith('.html') ? { contentType: 'text/html; charset=utf-8' } : {}) });
}

async function shoot(context, slice, name, address) {
  const page = await context.newPage();
  try {
    const url = new URL(address, origin);
    // As a web server does: a folder is opened with its final /, or the relative links of its page lead elsewhere.
    if (!/\/(index\.html)?$/.test(url.pathname) && (fileOf(url.pathname) || '').endsWith('/index.html')) url.pathname += '/';
    await page.goto(url.href, { waitUntil: 'load', timeout: 20000 });
    // Down to the bottom and back: what loads or appears only once it is reached is there.
    await page.evaluate(async () => {
      for (let y = 0; y < Math.min(document.documentElement.scrollHeight, 30000); y += 600) {
        window.scrollTo(0, y);
        await new Promise((r) => setTimeout(r, 40));
      }
      window.scrollTo(0, 0);
      await document.fonts.ready;
    });
    await page.waitForLoadState('networkidle', { timeout: 3000 }).catch(() => {});
    const [height, top] = await page.evaluate(() => {                    // once nothing moves any more
      const place = document.getElementById(decodeURIComponent(location.hash.slice(1)));
      return [document.documentElement.scrollHeight,
        place ? Math.max(0, Math.round(place.getBoundingClientRect().top + window.scrollY) - 80) : 0];
    });
    const width = page.viewportSize().width;
    for (let i = 0; i < SLICES && (i === 0 || top + i * slice < height); i++) {
      const y = top + i * slice;
      const data = await page.screenshot({
        type: 'jpeg', quality: 80, fullPage: true, animations: 'disabled',
        clip: { x: 0, y, width, height: Math.max(1, Math.min(slice, height - y)) },
      });
      pictures.push({ name: `${name}-${i + 1}.jpg`, page: address, data: data.toString('base64') });
    }
  } catch (e) {
    failed.add(`${address}: ${e.message.split('\n')[0]}`);
  } finally {
    await page.close();
  }
}

async function main() {
  // Chromium keeps its own sandbox: this does not run as root.
  const browser = await chromium.launch({ executablePath: '/usr/bin/chromium', chromiumSandbox: true });
  await Promise.all(Object.entries(DEVICES).map(async ([device, { slice, ...options }]) => {
    const context = await browser.newContext({ ...options, reducedMotion: 'reduce', serviceWorkers: 'block' });
    await context.route('**/*', answer);
    for (const [n, address] of pages.entries()) await shoot(context, slice, `${n + 1}-${device}`, address);
  }));
}

const end = () => {
  const few = (set) => [...set].slice(0, 20).map((x) => x.slice(0, 200));
  const text = JSON.stringify({ pictures, missing: few(missing), outside: few(outside), failed: few(failed) });
  process.stdout.write(text, () => process.exit(0));
};
setTimeout(() => { failed.add('not all the pictures were taken in time'); end(); }, 90000);
main().catch((e) => failed.add(e.message.split('\n')[0])).then(end);

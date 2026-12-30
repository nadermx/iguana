// The merch store: layout at 320, 390 and 1280 in both languages, prices, cart. Buys nothing.
//   node tests/store-e2e.mjs [--base https://store.iguanacomedy.com] [--shots <folder>]
import { chromium } from "playwright";

const arg = (name, fallback) => (process.argv.includes(name) ? process.argv[process.argv.indexOf(name) + 1] : fallback);
const base = arg("--base", "https://store.iguanacomedy.com").replace(/\/$/, "");
const shots = arg("--shots");
let failed = 0;
const check = (ok, what) => { if (!ok) failed += 1; console.log(ok ? "ok  " : "FAIL", what); };

const browser = await chromium.launch();
for (const [lang, width] of [["en", 320], ["es", 390], ["en", 1280], ["es", 1280]]) {
  const context = await browser.newContext({ viewport: { width, height: 900 } });
  const page = await context.newPage();
  page.on("pageerror", (error) => check(false, `script error: ${error.message}`));
  const look = async (name) => {
    const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    const broken = await page.evaluate(async () => {
      const pictures = [...document.images];
      pictures.forEach((i) => { i.loading = "eager"; });
      await Promise.all(pictures.map((i) => i.decode().catch(() => {})));
      return pictures.filter((i) => !i.naturalWidth).length;
    });
    check(over <= 0 && broken === 0, `${lang} ${width} ${name}: overflow ${over}, broken pictures ${broken}`);
    if (shots) await page.screenshot({ path: `${shots}/store-${lang}-${width}-${name}.png`, fullPage: true });
  };
  await page.goto(`${base}/?lang=${lang}`);
  check((await page.locator(".card").count()) >= 12, `${lang} ${width} shows the whole range`);
  await look("home");
  await page.goto(`${base}/p/tee-laugh-yellow/?lang=${lang}`);
  await page.selectOption("select[name=country]", "MX");
  await page.selectOption("select[name=size]", "2XL");
  await page.waitForFunction(() => document.getElementById("qPrice").textContent === "620 MXN", null, { timeout: 15000 })
    .then(() => check(true, `${lang} ${width} 2XL to Mexico is 620 MXN`), () => check(false, `${lang} ${width} price did not update`));
  await look("product");
  await page.click("button.second");
  await page.waitForURL(/\/cart\//);
  check((await page.locator(".line").count()) === 1, `${lang} ${width} cart holds it`);
  await look("cart");
  await page.goto(`${base}/help/?lang=${lang}`);
  await look("help");
  await context.close();
}
await browser.close();
process.exit(failed ? 1 : 0);

const { chromium } = require("playwright");
const { readFile, open } = require("node:fs/promises");
const { join, dirname } = require("node:path");

async function render(planPath) {
  const plan = JSON.parse(await readFile(planPath, "utf8"));
  const browser = await chromium.launch({
    channel: process.env.SHOT_PREVIS_CHROME_CHANNEL || "chrome",
    args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
  });
  try {
    const page = await browser.newPage({ viewport: { width: 640, height: 360 } });
    const origin = "http://shot-previs.invalid";
    const files = {
      "/": [join(__dirname, "preview.html"), "text/html"],
      "/three.module.js": [require.resolve("three").replace("three.cjs", "three.module.js"), "application/javascript"],
      "/three.core.js": [require.resolve("three").replace("three.cjs", "three.core.js"), "application/javascript"],
    };
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      const file = files[url.pathname];
      if (url.origin !== origin || !file) return route.abort();
      return route.fulfill({ path: file[0], contentType: file[1] });
    });
    await page.goto(origin);
    await page.evaluate(plan => window.initPrevis(plan), plan);
    const target = await open(join(dirname(planPath), "frames.rgb"), "w");
    try {
      for (let frame = 0; frame < plan.count; frame++) {
        const encoded = await page.evaluate(t => window.frameAt(t), frame / 24);
        await target.writeFile(Buffer.from(encoded, "base64"));
      }
    } finally {
      await target.close();
    }
  } finally {
    await browser.close();
  }
}

render(process.argv[2]).catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});

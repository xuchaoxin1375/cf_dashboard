import { readFileSync, statSync } from "node:fs";
import { gzipSync } from "node:zlib";

const ENTRY_MAX_KB = 450;
const ENTRY_GZIP_MAX_KB = 140;

const indexFile = new URL("../dist/index.html", import.meta.url);
let html;
try {
  html = readFileSync(indexFile, "utf8");
} catch {
  console.error("缺少 dist/index.html：先运行 npm run build");
  process.exit(1);
}

const match = html.match(/<script[^>]+src="([^"]+\.js)"/);
if (!match) {
  console.error("在 dist/index.html 中找不到入口 JS");
  process.exit(1);
}

const entryPath = match[1].replace(/^\//, "");
const entryFile = new URL(`../dist/${entryPath}`, import.meta.url);
const entry = statSync(entryFile);
const minifiedKb = entry.size / 1000;
const gzipKb = gzipSync(readFileSync(entryFile)).length / 1000;

console.log(
  `入口 JS：${minifiedKb.toFixed(2)} kB（gzip ${gzipKb.toFixed(2)} kB）` +
    ` 预算 ${ENTRY_MAX_KB} kB / gzip ${ENTRY_GZIP_MAX_KB} kB`,
);

if (minifiedKb > ENTRY_MAX_KB || gzipKb > ENTRY_GZIP_MAX_KB) {
  console.error(
    "入口体积超预算：优先拆分首屏不需要的路由/面板或移除重依赖，" +
      "不要用 chunkSizeWarningLimit 静音。",
  );
  process.exit(1);
}

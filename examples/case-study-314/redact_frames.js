// Publish-safe variant of a generated explorer HTML: keep every episode's
// numeric + semantic analysis, but embed raw frame sheets only for the uids
// given on the command line. The episode modal hides its sheet block when no
// frames are published for that episode.
// usage: node redact_frames.js <in.html> <out.html> <uid> [uid...]
const fs = require('fs');
const [inp, outp, ...keep] = process.argv.slice(2);
if (!inp || !outp || keep.length === 0) { console.error('usage: node redact_frames.js <in.html> <out.html> <uid> [uid...]'); process.exit(2); }
let html = fs.readFileSync(inp, 'utf8');
const m = html.match(/<script id="imgs" type="application\/json">([\s\S]*?)<\/script>/);
if (!m) { console.error('no imgs payload'); process.exit(1); }
const imgs = JSON.parse(m[1]);
const kept = {}; for (const u of keep) if (imgs[u]) kept[u] = imgs[u];
html = html.replace(m[0], '<script id="imgs" type="application/json">' + JSON.stringify(kept) + '</script>');
const oldImg = '    <img src="data:image/webp;base64,${IMGS[u]||\'\'}" alt="抽帧总览图">\r\n    <div class="mnote">抽帧总览图：顶部视角 + 腕部视角双行 · 12 帧 · 时间戳为原始视频时刻（与数值段可能不同，见画面/动作时长比）</div>';
const newImg = '    ${IMGS[u]?`<img src="data:image/webp;base64,${IMGS[u]}" alt="抽帧总览图"><div class="mnote">抽帧总览图：顶部视角 + 腕部视角双行 · 12 帧 · 时间戳为原始视频时刻（与数值段可能不同，见画面/动作时长比）</div>`:\'\'}';
if (!html.includes(oldImg)) { console.error('modal img block not found (template changed?)'); process.exit(1); }
html = html.replace(oldImg, newImg);
fs.writeFileSync(outp, html);
console.log('wrote', outp, (html.length / 1048576).toFixed(2), 'MB; frames kept:', Object.keys(kept).length);

'use strict';

// Run after `npm run build`. This test reads the generated site, never the network.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { load } = require('cheerio');
const { cleanArticle, publicUrl } = require('../lib/article-links.cjs');

for (const url of ['https://km.woa.com/articles/show/7', 'https://doc.venus.wsd.com/a',
  'http://10.0.0.1/', 'https://localhost:7000', 'http://broken..com', 'http://broker.id',
  'javascript:void(0)', 'file:///private/file', 'https://public.org/?to=https%3A%2F%2Fkm.oa.com']) {
  assert.equal(publicUrl(url), '');
}
assert.equal(publicUrl('https://arxiv.org/pdf/1905.06874.pdf%EF%BC%89'), 'https://arxiv.org/pdf/1905.06874');
assert.equal(publicUrl('https://en.wikipedia.org/wiki/Graph_(mathematics)'), 'https://en.wikipedia.org/wiki/Graph_(mathematics)');
assert.equal(publicUrl('https://github.com/Tencent/plato'), 'https://github.com/Tencent/plato');
const fixture = `<h2 id="%E7%9B%AE">目录</h2><a href="https://km.woa.com/articles/show/5#%E7%9B%AE">目录</a>
  <a href="#missing"><b>保留文字</b></a><a href="javascript:void(0)"><img src="/logbook/img.png"></a>
  <p>论文https://arxiv.org/abs/1234.56789。<a href="">说明</a>参考笔记：[内部或本地链接已移除]</p>
  <p>地址：km.oa.com/a。还有后文</p><pre>&lt;script&gt; https://github.com/topic</pre>`;
const options = {
  root: '/logbook/', posts: new Map([['other', { path: '/logbook/A&B/', title: 'A & B' }]]),
  refs: { labels: { 参考笔记: 'other' }, slots: { 0: 'other' }, count: 1 }
};
const sample = load(cleanArticle(fixture, options).content);
assert.equal(sample('a').length, 4);
assert.equal(sample('a').first().attr('href'), '#%25E7%259B%25AE');
assert.equal(sample('a[href="/logbook/A&B/"]').length, 2);
assert.equal(sample('b').text(), '保留文字');
assert.equal(sample('img').attr('src'), '/logbook/img.png');
assert.equal(sample('pre').text(), '<script> https://github.com/topic');
assert.equal(sample('pre a,script').length, 0);
assert.match(sample('body').text(), /还有后文/);
assert.doesNotMatch(sample.html(), /\.oa\.com|内部或本地/);
assert.doesNotMatch(cleanArticle('[内部或本地链接已移除]'.repeat(2), options).content, /href=/);
const intact = load(cleanArticle('<p>原理</p><blockquote>使用 https://km.oa.com/x（Go 版本）</blockquote>' +
  '<p>地址 https://km.woa.com/x后续说明</p><p>示例 https://10.1.2.3/docs。下一步</p>').content);
assert.match(intact('body').text(), /原理使用 （Go 版本）地址 后续说明示例 。下一步/);
const adjacent = cleanArticle('<p>取出队首，依次检查 //192.168.0.1，https://10.1.2.3再执行 fetch()。' +
  '<a href="https://example.org/docs">https://example.org/docs（公开版）</a>余下元素继续入队。</p>');
assert.match(adjacent.content, /href="https:\/\/example.org\/docs"/);
assert.doesNotMatch(adjacent.content, /192\.168|10\.1\.2/);
assert.match(adjacent.summary, /取出队首.*再执行 fetch\(\)。\（公开版\）余下元素继续入队。/);

const dir = path.resolve(__dirname, '../public');
const read = file => fs.readFileSync(path.join(dir, file), 'utf8');
const files = new Set(fs.readdirSync(dir, { recursive: true, withFileTypes: true })
  .filter(f => f.isFile()).map(f => path.relative(dir, path.join(f.parentPath || f.path, f.name)).split(path.sep).join('/')));
const home = load(read('index.html'));
const site = new URL('.', home('meta[property="og:url"]').attr('content'));
const pages = [...files].filter(file => file.endsWith('.html'));
const targets = new Map();
const articles = new Map();
const fragments = [];
const external = new Set();
const errors = [];
let images = 0, citations = 0;
function check(raw, file) {
  if (!raw?.trim() || raw === '#') {
    errors.push(`${file}: empty URL`);
    return;
  }
  const url = new URL(raw, new URL(file, site));
  if (url.origin !== site.origin) {
    if (!publicUrl(url.href)) errors.push(`${file}: invalid external URL (${url.hostname})`);
    external.add(url.href);
    return;
  }
  if (!url.pathname.startsWith(site.pathname)) {
    errors.push(`${file}: outside project root`);
    return;
  }
  let dest = decodeURIComponent(url.pathname.slice(site.pathname.length));
  if (!files.has(dest)) dest = dest.replace(/\/?$/, '/') + 'index.html';
  dest = dest.replace(/^\//, '');
  if (!files.has(dest)) errors.push(`${file}: missing ${dest}`);
  if (url.hash) fragments.push([dest, decodeURIComponent(url.hash.slice(1))]);
  return dest;
}

for (const file of pages) {
  const html = read(file);
  if (/\b(?:woa|oa|wsd|isd|pcg|webdev|tencent|tencentyun|sogou-inc)\.com\b|\[内部(?:或本地)?链接已移除\]|https?:\/\/[\w-]+\.\.com/i.test(html)) {
    errors.push(`${file}: internal or malformed address`);
  }
  const $ = load(html);
  targets.set(file, new Set($('[id]').map((_, el) => el.attribs.id).get()));
  if ($('.article-detail').length) {
    articles.set(file, $('.article-header .article-title').text().trim());
    images += $('.article-entry img').length;
    citations += $('.article-entry a[href^="/"]').length;
  }
  $('a,link[href],img,script[src],source[src],video[src],iframe[src]').each((_, el) => {
    const tag = $(el);
    if (el.name === 'a' && !tag.text().trim() && !tag.attr('aria-label') && !tag.find('img,svg').length) {
      errors.push(`${file}: link without a label`);
    }
    check(tag.attr('href') ?? tag.attr('src'), file);
  });
}
for (const [file, id] of fragments) {
  if (!targets.get(file)?.has(id)) errors.push(`${file}: missing #${id}`);
}
const entries = JSON.parse(read('search.json'));
const indexed = new Set();
for (const entry of entries) {
  const file = check(entry.path, 'search.json');
  if (articles.get(file) !== entry.title.trim()) errors.push(`Search title mismatch: ${file}`);
  indexed.add(file);
}
const feed = load(read('atom.xml'), { xml: true });
feed('link[href]').each((_, el) => check(el.attribs.href, 'atom.xml'));
assert.ok(feed('entry').length && articles.size && images && citations, 'No articles, feed or local references');
assert.equal(indexed.size, articles.size, 'Incomplete search index');
assert.equal(errors.length, 0, errors.slice(0, 12).join('\n'));
console.log(`PASS: ${pages.length} pages; ${articles.size} articles; ${images} images; ${citations} cross-links; ${fragments.length} fragments; ${external.size} external URLs (syntax only)`);


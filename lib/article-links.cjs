'use strict';

const { load } = require('cheerio');
const { LinkifyIt } = require('linkify-it');
const { isIP } = require('node:net');
const { createHash } = require('node:crypto');

const linkify = new LinkifyIt({ fuzzyLink: false, fuzzyEmail: false });
const marker = '[内部或本地链接已移除]';
const company = String.raw`(?:[a-z0-9-]+\.)*(?:(?:w?oa|tencent|sogou-inc|tencentyun|wsd|isd|pcg|webdev)\.com|algo\.(?:browser\.)?qq\.com|[a-z0-9-]+\.\.com)`;
const privateDomain = new RegExp(`(?:^|[^a-z0-9.-])${company}(?![a-z0-9-])`, 'i');
const urlTail = String.raw`[^\s<>"'()\u3000-\u303f\u3400-\u9fff\uff01-\uff65]`;
const pathPart = String.raw`(?::\d+)?(?:[/?#]${urlTail}*)?`;
const privateText = new RegExp(String.raw`(?<![a-z0-9.-])(?:https?://|//|(?:mailto:)?[\w.+-]+@)?${company}(?![a-z0-9]|[.-][a-z0-9])${pathPart}`, 'gi');
const privateAddress = new RegExp(String.raw`(?:https?:)?//(?:localhost|(?:(?:10|127)\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01])|100\.(?:6[4-9]|[78]\d|9\d|1[01]\d|12[0-7])|9\.21)(?:\.\d{1,3}){2})(?![a-z0-9.-])${pathPart}`, 'gi');
const summaryUrl = new RegExp(String.raw`https?://${urlTail}+`, 'gi');
const urlOnly = new RegExp(String.raw`^https?://${urlTail}+$`, 'i');
// Auto-links from word processors: configuration keys, not public websites.
const pseudoHost = /^(?:(?:broker|group|transactional)\.id|(?:connection\.max\.idles?|heartbeat\.interval|linger|max\.poll\.interval|replica\.lag\.time\.max|session\.timeout)\.ms|num\.io|node\.kubernetes\.io|www\.abc\.com|[\w-]+\.xxx\.redis\.com)$/i;
const clickhouse = new Map([
  ['/benchmark/dbms', 'https://benchmark.clickhouse.com/'],
  ['/docs/en', 'https://clickhouse.com/docs'],
  ['/docs/en/introduction/history', 'https://clickhouse.com/company/our-story'],
  ['/docs/zh/sql-reference/statements/create', 'https://clickhouse.com/docs/reference/statements/create/table'],
  ['/docs/en/sql-reference/statements/create/view', 'https://clickhouse.com/docs/reference/statements/create/view'],
  ['/docs/en/engines/table-engines', 'https://clickhouse.com/docs/reference/engines/table-engines'],
  ['/docs/en/engines/table-engines/mergetree-family/mergetree', 'https://clickhouse.com/docs/reference/engines/table-engines/mergetree-family/mergetree']
]);

function decode(value) {
  try { return decodeURIComponent(value); } catch { return value; }
}

function publicUrl(raw) {
  let value = raw.trim().replace(/^(?=\/\/)/, 'https:');
  if (!/^https?:\/\//i.test(value) || privateDomain.test(decode(value))) return '';
  // Saved rich text sometimes includes the closing bracket or the next citation.
  value = value.replace(/(?:%20|%EF%BC%89|%E3%80%82|%E3%80%91|[。，；）】])+$/ig, '');
  let url;
  try { url = new URL(value); } catch { return ''; }
  const host = url.hostname;
  if (url.username || url.password || isIP(host) || privateDomain.test(host) || pseudoHost.test(host) ||
      !/^(?:[a-z\d-]+\.)+[a-z]{2,}$/i.test(host) || /\.(?:invalid|test|example|local|localhost|corp|internal)$/.test(host)) return '';
  if (host === 'arxiv.org') {
    const paper = url.pathname.match(/^\/(abs|pdf)\/(\d{4}\.\d{4,5}(?:v\d+)?)(?:\.pdf)?(?=$|%|https?:|\[)/i);
    if (paper) return `https://arxiv.org/${paper[1]}/${paper[2]}${url.hash}`;
  }
  if (host === 'ci.apache.org' && url.pathname.startsWith('/projects/flink/flink-docs-master/docs/')) {
    return 'https://nightlies.apache.org/flink/flink-docs-stable/' + url.pathname.split('flink-docs-master/')[1] + url.hash;
  }
  if (host === 'clickhouse.tech') return clickhouse.get(url.pathname.replace(/\/$/, '')) || '';
  if (host === 'github.com' && url.pathname === '/microsoft/%20Meta-Learners,%20EconML') return 'https://github.com/py-why/EconML';
  if (host === 'git.kernel.dk' && url.pathname === '/cgit/liburing/tree/src/setup.c') return 'https://github.com/axboe/liburing/blob/master/src/setup.c';
  if (/https?:\/\//i.test(url.pathname) || /%(?![a-f\d]{2})/i.test(value)) return '';
  return url.href;
}

const normalized = text => decode(text).replace(/[\s.、:：_-]/g, '').toLowerCase();

function headings($) {
  const ids = new Set($('[id]').map((_, node) => node.attribs.id).get());
  const byTitle = new Map();
  let next = 0;
  $('h1,h2,h3,h4,h5,h6').each((_, node) => {
    const h = $(node);
    if (!h.attr('id')) {
      while (ids.has('section-' + ++next)) { /* reserve a unique id */ }
      h.attr('id', 'section-' + next);
      ids.add(h.attr('id'));
    }
    const key = normalized(h.text());
    if (key) byTitle.set(key, byTitle.has(key) ? null : h.attr('id'));
  });
  return (fragment, label) => {
    const id = [decode(fragment), fragment].find(id => id && ids.has(id)) || byTitle.get(normalized(label));
    return id ? '#' + encodeURIComponent(id) : '';
  };
}

function fixAnchors($, root, target) {
  $('a').each((_, node) => {
    const a = $(node);
    if (a.closest('svg,math').length) return;
    const href = (a.attr('href') || '').trim();
    const label = a.text().trim();
    const media = a.find('img,picture,video').length;
    const fragment = href.includes('#') ? href.slice(href.indexOf('#') + 1) : '';
    let to = '';
    if (a.parents('pre,code,kbd,samp').length) {
      a.replaceWith(a.contents());
      return;
    }
    if (href.startsWith('#') || (fragment && privateDomain.test(href) && /articles\/show\//.test(href))) {
      to = target(fragment, label);
    } else if (/^\/(?![\\/])/.test(href) && !privateDomain.test(decode(href))) {
      const local = new URL(href, 'https://site.invalid').pathname;
      to = local.startsWith(root) ? href : root + href.slice(1);
    } else {
      to = publicUrl(href);
      if (!to && !href) to = publicUrl(label);
    }
    if (!to || (!label && !media)) {
      // Preserve named destinations and inline formatting, not empty <a> elements.
      const id = a.attr('id') || a.attr('name');
      if (id && !privateDomain.test(id)) a.before($('<span>').attr('id', id));
      a.replaceWith(a.contents());
      return;
    }
    a.attr('href', to).removeAttr('target rel onclick style');
    if (to.startsWith('https:') || to.startsWith('http:')) {
      a.attr({ target: '_blank', rel: 'noopener noreferrer' });
      if (urlOnly.test(label) && !media && (label !== href || to !== href)) {
        const url = new URL(to);
        const repo = url.hostname === 'github.com' && url.pathname.split('/')[2];
        a.text(repo ? `GitHub: ${repo}` : to);
      }
    }
  });
  // Some importers kept the directory labels but stripped their anchors.
  $('dir li, .toc li').each((_, node) => {
    const li = $(node);
    if (li.find('a,li,img').length) return;
    const to = target('', li.text());
    if (to) li.wrapInner($('<a>').attr('href', to));
  });
}

function fixText($, refs, posts) {
  const slots = $.root().text().split(marker).length - 1 === refs.count ? refs.slots : null;
  const labels = Object.entries(refs.labels || {});
  let index = 0;
  let missing = 0;
  function visit(node) {
    if (node.type !== 'text') {
      if (node.children) [...node.children].forEach(visit);
      return;
    }
    const el = $(node);
    const value = node.data;
    if (!/https?:|\/\/|\.com|\[内部|\[组织邮箱|\[图片未保存/i.test(value) && !labels.some(([label]) => value.includes(label))) return;
    const parts = value.split(marker);
    const offset = index;
    index += parts.length - 1;
    const literal = el.parents('code,pre,kbd,samp,script,style,svg,math,textarea').length;
    const inert = literal || el.parents('a').length;
    const text = value.replace(privateText, literal ? 'example.invalid' : '')
      .replace(privateAddress, url => literal && /\/\/(localhost|127\.)/.test(url) ? url : literal ? 'example.invalid' : '')
      .replace(/\[图片未保存到本地\]/g, match => {
        if (literal) return match;
        missing++;
        return '';
      })
      .replace(/\[(?:内部链接|组织邮箱)已移除\]/g, literal ? '…' : '');
    if (inert) {
      node.data = text.replaceAll(marker, literal ? '…' : '');
      return;
    }
    // Build text nodes, never interpret untrusted article text as HTML.
    const result = $('<span>');
    const append = str => { if (str) result.append($('<span>').text(str).contents()); };
    const link = (path, title) => {
      const a = $('<a>').attr('href', path).text(title);
      if (path.startsWith('http')) a.attr({ target: '_blank', rel: 'noopener noreferrer' });
      result.append(a);
    };
    text.split(marker).forEach((part, i) => {
      const post = i && slots && posts.get(slots[offset + i - 1]);
      if (post) link(post.path, post.title);
      const matches = [];
      for (const [label, source] of labels) {
        const start = part.indexOf(label);
        if (start >= 0 && posts.has(source)) matches.push({ start, label, to: posts.get(source).path });
      }
      // Mask CJK delimiters for linkify-it without shifting UTF-16 offsets.
      if (/https?:\/\//i.test(part)) {
        const masked = part.replace(/[\u3000-\u9fff，：（）；！？【】]/g, ' ');
        for (const hit of linkify.match(masked) || []) {
          const to = publicUrl(hit.url);
          if (to && /^https?:/i.test(hit.schema)) matches.push({ start: hit.index, label: hit.raw, to });
        }
      }
      let from = 0;
      for (const { start, label, to } of matches.sort((a, b) => a.start - b.start)) {
        if (start < from) continue;
        append(part.slice(from, start));
        link(to, label);
        from = start + label.length;
      }
      append(part.slice(from));
    });
    el.replaceWith(result.contents());
  }
  visit($.root()[0]);
  return missing;
}

function restoreImages($, root, images = {}) {
  const seen = new Set();
  let missing = 0;
  $('img').each((_, node) => {
    const img = $(node);
    const src = img.attr('src')?.trim();
    const id = img.attr('data-attr-org-src-id');
    img.removeAttr('data-attr-org-src-id');
    if (src && !privateDomain.test(decode(src))) return;
    const path = id && images[createHash('sha256').update(id).digest('hex').slice(0, 16)];
    if (!path || seen.has(id)) {
      if (!path) missing++;
      img.remove();
      return;
    }
    seen.add(id);
    img.attr({ src: root + path, alt: '图示', loading: 'lazy' });
  });
  return missing;
}

function normalizeCode($) {
  // SyntaxHighlighter exports a table with one div per line and a separate
  // gutter. Keep spaces between tokens, but never copy the gutter or its CSS.
  $('.syntaxhighlighter > table').each((_, table) => {
    const lines = $(table).find('td.code .line');
    if (!lines.length) return;
    const text = lines.map((_, line) => $(line).text().replace(/\u00a0/g, ' ').trimEnd()).get().join('\n');
    $(table).parent().removeClass('syntaxhighlighter').removeAttr('style');
    $(table).replaceWith($('<pre>').append($('<code>').text(text)));
  });

  $('pre').each((_, node) => {
    const pre = $(node);
    if (pre.closest('figure.highlight').length || pre.find(':not(code)').length) return;
    const text = pre.text();
    if (!pre.attr('id') && /^[\s\u200b]*$/.test(text)) {
      pre.remove();
      return;
    }
    // Some pasted examples indent with non-breaking spaces. Leave string
    // literals alone and replace only the indentation, one space for one.
    if (text.includes('\u00a0')) {
      const code = pre.children('code');
      if (!pre.children().length || (code.length === 1 && pre.contents().length === 1)) {
        (code.length ? code : pre).text(text.replace(/^[ \t\u00a0]+/gm, s => s.replaceAll('\u00a0', ' ')));
      }
    }
  });
}

function cleanArticle(html, { root = '/', refs = {}, posts = new Map() } = {}) {
  const $ = load(html, null, false);
  normalizeCode($);
  const missingImages = restoreImages($, root, refs.images);
  const target = headings($);
  fixAnchors($, root, target);
  const missing = missingImages + fixText($, refs, posts);
  $('*').each((_, node) => {
    for (const [name, value] of Object.entries(node.attribs)) {
      if (/^on/i.test(name) || privateDomain.test(decode(value)) ||
          (name === 'style' && /url\s*\(/i.test(value))) $(node).removeAttr(name);
    }
  });
  $('a').each((_, node) => {
    const a = $(node);
    if (!a.attr('href') || (!a.text().trim() && !a.find('img,svg,video,picture').length)) a.replaceWith(a.contents());
  });
  $('p,li').filter((_, el) => !$(el).children().length && /^[\s，。；：、（）\[\]]*$/.test($(el).text())).remove();
  if (missing) $.root().append($('<aside class="source-note">').text(`原始文档中有 ${missing} 处配图未保存，本文仅展示可用的图文。`));
  const content = $.html();
  $('table,pre,code,dir,script,style,svg,math,.toc,.source-note').remove();
  const paragraphs = $('p').map((_, p) => $(p).text().trim()).get().filter(s => s.length >= 24 && !/^https?:|^作者[:：]/.test(s));
  const text = (paragraphs.join(' ') || $.root().text()).replace(/\s+/g, ' ').replaceAll('[图片未保存到本地]', '').replace(summaryUrl, '').trim();
  const chars = Array.from(text);
  return { content, summary: chars.slice(0, 135).join('') + (chars.length > 135 ? '…' : '') };
}

module.exports = { cleanArticle, publicUrl };

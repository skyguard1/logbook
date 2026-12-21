'use strict';

const { parseFragment, serialize } = require('parse5');

// Only old HTML imports use the broken wrapper extraction. New DOM importers,
// Markdown posts, home cards and the global theme layout need no changes.
const LEGACY_SOURCE = /^_posts\/(?:es|linux|kubernetes)\//;

function isLegacy(data) {
  return LEGACY_SOURCE.test(String(data.source || '').replace(/\\/g, '/'));
}

// Old exports are whole HTML documents stored in .md files. A blank line in
// <pre> ends a Markdown HTML block, so the next indented line gets escaped again.
hexo.extend.filter.register('before_post_render', function preserveImportedCode(data) {
  if (!isLegacy(data) || !/^\s*</.test(data.content) || data.content.includes('{%') ||
      !/<pre><code>|class="syntaxhighlighter\b/.test(data.content)) return data;

  // An export may wrap an entire fenced example in <pre><code>. Remove only
  // matching outer fences, before Hexo pairs them across separate examples.
  const html = data.content.replace(/<pre><code>([\s\S]*?)<\/code><\/pre>/g, (_, text) => {
    const code = text.replace(/^```[ \t]*\r?\n([\s\S]*?)\r?\n```[ \t]*(?:\r?\n)?$/, '$1');
    return `<pre><code>${code}</code></pre>`;
  });
  if (/^[ \t]*(?:```|~~~)/m.test(html)) return data; // Mixed Markdown post.
  data.engine = 'html';
  data.content = html.replace(/\{(?=[{#])/g, '&#123;'); // Literal template examples.
  return data;
}, 5);

hexo.extend.filter.register('after_post_render', function normalizeLegacyArticle(data) {
  if (!isLegacy(data)) return data;

  // Parse the rendered HTML in isolation, including posts without code.
  // HTML5 tree construction discards stray closing tags and closes open formatting
  // elements before serialization, keeping them inside the article boundary.
  for (const field of ['content', 'excerpt', 'more']) {
    if (typeof data[field] === 'string' && data[field]) {
      data[field] = serialize(parseFragment(data[field]));
    }
  }
  return data;
}, 100);


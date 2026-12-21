'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const { JSDOM } = require('jsdom');
const { cleanArticle } = require('../lib/article-links.cjs');
const filters = {};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../scripts/legacy-article-layout.js'), 'utf8'), {
  require,
  hexo: { extend: { filter: { register(name, fn, priority) {
    if (name === 'before_post_render') assert.ok(priority < 10, 'run before Hexo fence highlighting');
    filters[name] = fn;
  } } } }
});
const { before_post_render: before, after_post_render: filter } = filters;

const source = '_posts/es/example.md';
const json = '<pre><code>```\n{ "key": "{{value}}" }\n```\n</code></pre>';
const java = '<pre><code>void start() {\n\n    Map&lt;K, V&gt; items;\n\tread(&amp;items);\n}</code></pre>';
const post = before({ source, content: json + '<p>说明</p>' + json + java });
assert.equal(post.engine, 'html');
assert.doesNotMatch(post.content, /```|\{\{/);
const doc = new JSDOM(filter(post).content).window.document;
assert.deepEqual([...doc.querySelectorAll('pre > code')].map(el => el.textContent), [
  '{ "key": "{{value}}" }', '{ "key": "{{value}}" }', 'void start() {\n\n    Map<K, V> items;\n\tread(&items);\n}'
]);
assert.equal(doc.querySelector('p').textContent, '说明');
for (const data of [
  { source, content: '# Markdown\n\n' + java },
  { source, content: java + '\n```python\nprint(42)\n```' },
  { source, content: '{% raw %}' + java + '{% endraw %}' },
  { source: '_posts/other.md', content: java }
]) assert.deepEqual(before({ ...data }), data);

const legacy = `<div class="syntaxhighlighter cpp"><table><tr><td class="gutter">123</td>
  <td class="code"><div class="line"><code>if</code> <code>(a &lt; b)</code></div>
  <div class="line">&nbsp;</div><div class="line">&nbsp;&nbsp;return &amp;x;</div></td></tr></table></div>
  <pre></pre><pre>\u200b</pre><pre>&nbsp;print('a&nbsp;b')</pre><p><code>inline</code></p>
  <figure class="highlight"><pre><span class="line">x</span><br></pre></figure>`;
const cleaned = cleanArticle(legacy).content;
const body = new JSDOM(cleaned).window.document;
assert.deepEqual([...body.querySelectorAll('pre')].map(el => el.textContent), [
  'if (a < b)\n\n  return &x;', " print('a\u00a0b')", 'x'
]);
assert.equal(body.querySelector('p code').textContent, 'inline');
assert.ok(body.querySelector('figure.highlight pre .line + br'));
assert.equal(cleanArticle(cleaned).content, cleaned);

for (const content of [
  '<p>text<img src="/logbook/images/a.png" alt="Test diagram"></p></div>',
  '<div><p>open wrapper</p>',
  '<pre>&lt;div&gt;sample&lt;/div&gt;</pre></div></div>',
  '<div><code>unclosed code</div>',
  '<table><div>foster-parented text</div><tr><td>cell</td></tr></table></footer>',
]) {
  const post = filter({source: '_posts/linux/example.md', content, excerpt:content, more:content});
  for (const field of ['content','excerpt','more']) {
    const dom = new JSDOM(`<div class="main-outer"><section id="main"><article><div class="entry">${post[field]}</div></article></section><aside id="sidebar">sidebar</aside></div>`);
    const doc = dom.window.document;
    assert.equal(doc.querySelector('#sidebar').parentElement, doc.querySelector('.main-outer'));
    assert.equal(doc.querySelector('#main').parentElement, doc.querySelector('.main-outer'));
    assert.equal(doc.querySelector('.entry').textContent, new JSDOM(content).window.document.body.textContent);
    assert.deepEqual([...doc.querySelectorAll('.entry img')].map(img => img.getAttribute('src')),
      [...new JSDOM(content).window.document.querySelectorAll('img')].map(img => img.getAttribute('src')));
  }
  assert.equal(filter({...post}).content, post.content, 'normalization must be idempotent');
}
for (const source of ['_posts/algorithm/a.md', '_posts/deep-learning/a.md', '_posts/hello.md', 'index.md']) {
  const post = {source,content:'<p>unchanged</p></div>'};
  assert.equal(filter({...post}).content,post.content);
}
console.log('PASS: rendered HTML remains inside article; code/text/images preserved; unrelated sources unchanged');


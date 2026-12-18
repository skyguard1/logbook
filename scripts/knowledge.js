'use strict';

const { cleanArticle } = require('../lib/article-links.cjs');
const references = require('../tools/article-references.json');
const urlFor = hexo.extend.helper.get('url_for').bind(hexo);
const posts = new Map();

// Build the lookup before Hexo renders any article. Unpublished destinations
// never become links, and dates / permalink changes follow the actual routes.
hexo.extend.filter.register('before_generate', function indexPosts() {
  posts.clear();
  hexo.locals.get('posts').each(post => {
    posts.set(post.source, { title: post.title, path: urlFor(post.path) });
  });
}, 1);

hexo.extend.filter.register('after_post_render', function repairReferences(data) {
  if (!data.source?.startsWith('_posts/') || !data.content) return data;
  const options = { root: hexo.config.root, posts, refs: references[data.source] };
  const { content, summary } = cleanArticle(data.content, options);
  const original = data.content;
  data.content = content;
  for (const field of ['excerpt', 'more']) {
    if (data[field]) {
      data[field] = data[field] === original ? content : cleanArticle(data[field], options).content;
    }
  }
  data.description = data.description ? cleanArticle(data.description).summary : summary;
  return data;
}, 110);

hexo.extend.generator.register('local-search', function searchIndex(locals) {
  const entries = locals.posts.sort('date', -1).map(post => ({
    title: post.title,
    path: urlFor(post.path),
    category: post.categories.map(category => category.name).join(' / ')
  }));
  return { path: 'search.json', data: JSON.stringify(entries) };
});

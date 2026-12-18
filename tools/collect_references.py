#!/usr/bin/env python3
"""Match references in offline exports to existing posts. Never copy source URLs."""
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
from import_algorithm_html import (DROP, REPO, Scrubber, clean_image_bytes, digest, extract,
                                   image_extension, local_file, safe_url, source_files)
from import_km_html import clean_title, safe_filename

GROUPS = {'algorithm': '算法', 'algorithm-platform': '算法平台', 'deep-learning': '深度学习',
          'recommendation': '推荐算法', 'recommender-system': '推荐系统', 'flink': 'flink',
          'kubernetes': 'kubernetes', 'es': 'es', 'linux': 'linux'}
MARKER = '[内部或本地链接已移除]'


def article_id(url):
    parts = urlsplit(url)
    if parts.hostname not in {'km.woa.com', 'km.oa.com', 'km.tencent.com'} or parts.fragment:
        return None
    match = re.fullmatch(r'/(?:group/[^/]+/)?articles/show/(\d+)/?', parts.path)
    return match[1] if match else None


def sources(documents):
    for category, folder in GROUPS.items():
        root = documents / folder
        manifest = REPO / 'tools' / f'{category}-import-manifest.json'
        by_id = {}
        if manifest.exists():
            by_id = {a['id']: a['path'] for a in json.loads(manifest.read_text())['articles'] if 'id' in a}
        seen = set()
        for path in source_files(root):
            if by_id:
                key = digest(path.relative_to(root).as_posix().encode())[:10]
                if key not in by_id:
                    continue
                post = REPO / by_id[key]
            else:
                slug = safe_filename(clean_title(path.name))
                if slug in seen:
                    slug += ' (' + hashlib.sha1(path.name.encode()).hexdigest()[:8] + ')'
                seen.add(slug)
                post = REPO / 'source/_posts' / category / (slug + '.md')
            if post.is_file() and post.resolve().is_relative_to(REPO / 'source/_posts'):
                yield post.relative_to(REPO / 'source').as_posix(), path, root


def paired_images(body, path, root, markdown):
    """The old exporter put a no-src placeholder beside its full-size PNG."""
    images = {}
    for tag in body.select('img[data-attr-org-src-id]:not([src])'):
        identity = tag['data-attr-org-src-id']
        full = tag.find_next_sibling()
        if not identity or identity not in markdown or not full or full.name != 'img' or not full.get('src'):
            continue
        # Plain exports omit the viewer class. Only trust an unambiguous
        # sibling pair in that case, never match files by list position.
        if 'amplify' not in full.get('class', []) and (
                len(tag.parent.find_all('img', recursive=False)) != 2 or full.get('class')):
            continue
        resource = local_file(full['src'], path, root)
        if not resource:
            continue
        data = resource.read_bytes()
        if image_extension(data) != 'png':
            continue
        data = clean_image_bytes(data, 'png', Scrubber([]))
        rel = 'images/restored/' + digest(data)[:20] + '.png'
        key = digest(identity.encode())[:16]
        if key in images and images[key] != rel:
            raise ValueError('Ambiguous image placeholder')
        target = REPO / 'source' / rel
        if not target.resolve().is_relative_to(REPO / 'source/images') or target.is_symlink():
            raise ValueError('Unexpected image destination')
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(data)
        elif target.read_bytes() != data:
            raise ValueError('Modified image already exists')
        images[key] = rel
    return images


def references(body, post, targets, markdown):
    # The importer's URL-only placeholders have no label. Use their order only
    # when every placeholder can be accounted for in the same source document.
    for tag in body.select(DROP):
        tag.decompose()
    labels = defaultdict(set)
    slots = []
    for anchor in body.find_all('a'):
        href = str(anchor.get('href', '')).strip()
        label = anchor.get_text(strip=True)
        dest = targets.get(article_id(href))
        if dest == post:
            dest = None
        if label.startswith(('http:', 'https:')) and not safe_url(href):
            slots.append(dest)
        elif dest and len(label) >= 3 and not re.search(r'[@/]|https?:|\.com', label, re.I):
            if markdown.count(label) == 1:
                labels[label].add(dest)
    result = {}
    unique = {key: next(iter(values)) for key, values in labels.items() if len(values) == 1}
    if unique:
        result['labels'] = unique
    if any(slots) and markdown.count(MARKER) == len(slots):
        result['count'] = len(slots)
        result['slots'] = {i: dest for i, dest in enumerate(slots) if dest}
    return result


def main():
    files = list(sources(Path.home() / 'Documents'))
    ids = defaultdict(set)
    for post, path, _ in files:
        with path.open('rb') as stream:
            origin = re.search(rb'saved from url=\(\d+\)(https?://[^\s]+)', stream.read(1024))
        if origin and (key := article_id(origin[1].decode(errors='ignore'))):
            ids[key].add(post)
    targets = {key: next(iter(posts)) for key, posts in ids.items() if len(posts) == 1}
    index = {}
    for post, path, root in files:
        content = extract(path, root)
        if content:
            markdown = (REPO / 'source' / post).read_text()
            record = references(content[0], post, targets, markdown)
            if 'data-attr-org-src-id' in markdown:
                images = paired_images(*content, root, markdown)
                if images:
                    record['images'] = images
            if record:
                index[post] = record
    if not index:
        raise ValueError('No source matches; existing references left unchanged')
    output = REPO / 'tools/article-references.json'
    output.write_text(json.dumps(index, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(len(index), 'articles;', sum(len(x.get('labels', {})) + len(x.get('slots', {}))
                                      for x in index.values()), 'local references')


if __name__ == '__main__':
    main()

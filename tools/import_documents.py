#!/usr/bin/env python3
"""Import local PDFs and Office files into a private, reviewable Hexo staging area."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from html import escape
from pathlib import Path

from collect_references import GROUPS
from import_algorithm_html import ATTRIBUTION, INTERNAL, INTERNAL_URL, PRIVATE_HOST, REPO, classify, site_root
from import_algorithm_platform_html import AlgorithmPlatformScrubber, TOPIC_GROUPS, classify as platform_topic
from import_flink_html import classify as flink_topic
from import_recommendation_html import classify as recommendation_topic
from import_recommender_system_html import classify as system_topic

FORMATS = {'.pdf', '.doc', '.docx', '.ppt', '.pptx'}
TOPICS = {'algorithm': classify, 'algorithm-platform': lambda s: TOPIC_GROUPS[platform_topic(s)],
          'recommendation': recommendation_topic, 'recommender-system': system_topic, 'flink': flink_topic}
SCRUB = AlgorithmPlatformScrubber([])
RESTRICTED = re.compile(r'内部资料|未经许可|禁止外传|请勿外传|仅供内部|内部使用|机密|confidential', re.I)
EMAIL = re.compile(r'[a-z0-9_.+-]+@[a-z0-9.-]+\.[a-z]{2,}', re.I)
PRIVATE_IP = re.compile(rf'(?<![\d.])(?:{PRIVATE_HOST}|127(?:\.\d{{1,3}}){{3}}(?![\d.]))')
PAGE = '<p><img loading="lazy" src="pages/{:04}.jpg" alt="第 {} 页原图"></p>'


def documents(root):
    for path in sorted(root.rglob('*')):
        parts = path.relative_to(root).parts
        if (path.suffix.lower() not in FORMATS or not path.is_file() or path.name.startswith('~$')
                or any(p.startswith('.') or p.lower().endswith('_files') for p in parts)
                or not path.resolve().is_relative_to(root.resolve())):
            continue
        yield path


def office_pdf(path, work, soffice):
    exe = soffice or os.environ.get('SOFFICE') or shutil.which('soffice') or shutil.which('libreoffice')
    if not exe:
        exe = '/Applications/LibreOffice.app/Contents/MacOS/soffice'
    if not Path(exe).is_file():
        raise ValueError('LibreOffice not found; set SOFFICE or supply --soffice')
    # A fresh profile avoids locks, shared settings and named recent files. Run
    # on a private copy, not the original directory with its sibling attachments.
    local = work / ('input' + path.suffix.lower())
    shutil.copyfile(path, local)
    profile = work / 'profile'
    (profile / 'user').mkdir(parents=True)
    (profile / 'user/registrymodifications.xcu').write_text(
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
        '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
        '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item></oor:items>',
        encoding='utf-8')
    subprocess.run([str(exe), '-env:UserInstallation=' + profile.as_uri(), '--headless',
                    '--norestore', '--convert-to', 'pdf', '--outdir', str(work), str(local)],
                   check=True, timeout=240, capture_output=True)
    pdf = work / 'input.pdf'
    if not pdf.is_file():
        raise ValueError('Office conversion failed')
    return pdf


def redact(text):
    text = SCRUB(ATTRIBUTION.sub('', text))
    text = PRIVATE_IP.sub('[地址已移除]', EMAIL.sub('[组织邮箱已移除]', text))
    # Only remove parentheses around a redacted reference, never calls like f().
    text = re.sub(r'[（(][ \t]*\[(?:内部链接|组织邮箱)已移除\][ \t]*[）)]', '', text)
    return text.replace('[内部链接已移除]', '').replace('[组织邮箱已移除]', '').strip()


def categories(category, title):
    label = 'deep-learning' if category == 'deep-learning' else GROUPS[category]
    return [label, TOPICS[category](title)] if category in TOPICS else [label]


def document_title(path):
    title = re.sub(r'^[a-f0-9]{24,}_', '', path.stem, flags=re.I)
    title = re.sub(r'^DTCC-[^-]+-', 'DTCC-', title)
    title = re.sub(r'_[^_]*\d{6}$', '', title) if title.startswith('DTCC-') else title
    title = title.replace('明略-', '').replace('腾讯云原生', '云原生')
    return redact(title.split(' - KM平台')[0]).strip(' -_') or '技术资料'


def page_html(title, body):
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\' file:; style-src \'unsafe-inline\'">'
            f'<title>{escape(title)}</title><style>body{{max-width:980px;margin:2em auto;padding:0 1em;'
            'font:17px/1.75 system-ui;color:#18324d;overflow-wrap:anywhere}img{width:100%;height:auto}'
            'a{color:#1761a1} h2{border-top:1px solid #cedae5;padding-top:1em}pre{white-space:pre-wrap}</style>'
            f'<main><small>仅供本地审核 · 原图可能含署名、水印及内部信息</small><h1>{escape(title)}</h1>{body}</main></html>')


def convert(path, category, out, soffice=None):
    import pymupdf  # HTML-only imports and --dry-run need no conversion dependencies.

    title = document_title(path)
    labels = categories(category, title)
    content, sparse = [], []
    chars = 0
    restricted = False
    (out / 'pages').mkdir(parents=True)
    with tempfile.TemporaryDirectory() as work:
        pdf = path if path.suffix.lower() == '.pdf' else office_pdf(path, Path(work).resolve(), soffice)
        with pymupdf.open(pdf) as document:
            if document.needs_pass or not document.page_count:
                raise ValueError('Document is locked or empty')
            for number, page in enumerate(document, 1):
                raw = page.get_text('text', sort=True)
                restricted |= bool(RESTRICTED.search(re.sub(r'\s+', '', raw)))
                text = redact(raw)
                chars += len(text)
                if len(re.findall(r'\w', text)) < 12 or '\ufffd' in text:
                    sparse.append(number)
                zoom = min(2, 1800 / max(page.rect.width, page.rect.height))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False, annots=False)
                pix.save(str(out / 'pages' / f'{number:04}.jpg'), jpg_quality=87)
                content.append(f'<h2>第 {number} 页</h2>')
                if text:
                    # Never treat text from a document as HTML or a Hexo directive.
                    content.append('<p>' + escape(text).replace('{', '&#123;').replace('\n', '<br>\n') + '</p>')
                content.append(PAGE.format(number, number))
    date = datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d %H:%M:%S')
    front = f'---\ntitle: {json.dumps(title, ensure_ascii=False)}\ndate: {date}\ncategories:\n'
    front += ''.join('  - ' + s + '\n' for s in labels) + '---\n\n'
    body = '\n'.join(content)
    (out / 'post.md').write_text(front + '{% raw %}\n' + body + '\n{% endraw %}\n', encoding='utf-8')
    (out / 'index.html').write_text(page_html(title, '<a href="../../index.html">返回目录</a>' + body), encoding='utf-8')
    return dict(title=title, categories=labels, pages=number, chars=chars, sparse=sparse, restricted=restricted)


def stage(path, category, review, soffice=None):
    # The same file copied twice under the same topic has only one review copy.
    digest = hashlib.sha256(category.encode())
    with path.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    key = digest.hexdigest()[:16]
    dest = review / category / key
    if category not in GROUPS or review.is_symlink() or dest.parent.is_symlink() or dest.is_symlink():
        raise ValueError('Invalid review location')
    if dest.exists():
        record = json.loads((dest / 'record.json').read_text(encoding='utf-8'))
        if not (dest / 'post.md').is_file() or not (dest / 'index.html').is_file() or any(
                not (dest / 'pages' / f'{i:04}.jpg').is_file() for i in range(1, record['pages'] + 1)):
            raise ValueError('Incomplete review directory; move it aside before retrying')
        return record
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=review) as temp:
        staged = Path(temp) / 'article'
        record = convert(path, category, staged, soffice)
        record.update(id=key, category=category, format=path.suffix.lower()[1:])
        (staged / 'record.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
        staged.rename(dest)
    return record


def write_index(review, records):
    sections = []
    for category, folder in GROUPS.items():
        entries = [r for r in records if r['category'] == category]
        if not entries:
            continue
        sections.append(f'<h2>{folder}</h2><ul>')
        for row in entries:
            note = ' · 有使用限制提示' if row['restricted'] else ''
            if row['sparse']:
                note += ' · 请核对文字较少或编码异常的页码：' + '、'.join(map(str, row['sparse']))
            base = f'{category}/{row["id"]}'
            sections.append(f'<li><a href="{base}/index.html">{escape(row["title"])}</a>'
                            f' · {row["format"]} · {row["pages"]} 页 · <a href="{base}/post.md">草稿</a>'
                            f' · <code>{row["id"]}</code>{note}</li>')
        sections.append('</ul>')
    (review / 'index.html').write_text(page_html('文档审核', '\n'.join(sections)), encoding='utf-8')
    (review / 'manifest.json').write_text(json.dumps(records, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def import_reviewed(repo, key, with_images=False):
    """Only copy an explicitly selected, reviewed text. Page images require a second opt-in."""
    if not re.fullmatch('[a-f0-9]{16}', key):
        raise ValueError('Expected a review ID')
    review = repo / '.document-review'
    matches = [review / c / key for c in GROUPS if (review / c / key / 'post.md').is_file()]
    if len(matches) != 1:
        raise ValueError('Unknown or ambiguous review ID')
    source = matches[0]
    if any(p.is_symlink() for p in (review, source.parent, source, source / 'post.md', source / 'pages')):
        raise ValueError('Invalid review location')
    text = (source / 'post.md').read_text(encoding='utf-8')
    if INTERNAL.search(text) or INTERNAL_URL.search(text) or EMAIL.search(text) or PRIVATE_IP.search(text):
        raise ValueError('Review internal addresses before import')
    target = repo / 'source/_posts/documents' / source.parent.name / (key + '.md')
    assets = repo / 'source/images/documents' / key
    if target.exists() or assets.exists() or not target.resolve().is_relative_to(repo.resolve()) or not assets.resolve().is_relative_to(repo.resolve()):
        raise ValueError('Refusing to overwrite an article or its images')
    pages = re.findall(r'src="pages/(\d+\.jpg)"', text)
    if with_images:
        for name in pages:
            image = source / 'pages' / name
            if not image.is_file() or image.is_symlink():
                raise ValueError('Missing or invalid reviewed page')
        text = text.replace('src="pages/', 'src="' + site_root(repo) + f'images/documents/{key}/')
    else:
        text = re.sub(r'^<p><img loading="lazy" src="pages/\d+\.jpg"[^>]*></p>\n?', '', text, flags=re.M)
        if not re.search(r'<p>[^<]*\w', text):
            raise ValueError('No readable text; review the page images first')
    if 'src="pages/' in text:
        raise ValueError('Unresolved page references')
    target.parent.mkdir(parents=True, exist_ok=True)
    if with_images and pages:
        assets.mkdir(parents=True)
        for name in pages:
            shutil.copyfile(source / 'pages' / name, assets / name)
    with target.open('x', encoding='utf-8') as stream:
        stream.write(text)
    return target


def stage_sources(sources, repo, *, dry_run=False, soffice=None):
    """Stage only standalone documents. Never put unreviewed metadata in a public manifest."""
    inputs = [(category, p) for category, root in sources.items() for p in documents(root)]
    if not inputs:
        return 0
    if dry_run:
        for category, path in inputs:
            print(category, path.suffix.lower(), document_title(path))
        return len(inputs)
    review = repo / '.document-review'
    if not (repo / '_config.yml').is_file() or review.is_symlink():
        raise ValueError('Expected a Hexo repository and a local review directory')
    review.mkdir(mode=0o700, exist_ok=True)
    failures = 0
    for category, path in inputs:
        try:
            record = stage(path, category, review, soffice)
            print(category, record['format'], record['id'], record['pages'], 'pages', flush=True)
        except ImportError as exc:
            raise ValueError('Install tools/requirements-import.txt to convert documents') from exc
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            failures += 1
            print('FAILED', category, document_title(path), type(error).__name__, str(error) if isinstance(error, ValueError) else '')
    # Keep previously reviewed documents visible on partial runs.
    records = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(review.glob('*/*/record.json'))]
    write_index(review, records)
    print(len(records), 'documents;', sum(r['pages'] for r in records), 'pages;', failures, 'failures;', review / 'index.html')
    if failures:
        raise ValueError(f'{failures} document(s) failed; existing posts unchanged')
    return len(inputs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--documents', type=Path, default=Path.home() / 'Documents')
    parser.add_argument('--repo', type=Path, default=REPO)
    parser.add_argument('--soffice', type=Path)
    parser.add_argument('--only', action='append', choices=GROUPS)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--approve', metavar='REVIEW_ID')
    parser.add_argument('--include-pages', action='store_true')
    args = parser.parse_args()
    repo = args.repo.expanduser().resolve()
    try:
        if args.approve:
            if args.dry_run or args.only:
                parser.error('Review one article separately from conversion')
            print(import_reviewed(repo, args.approve, args.include_pages))
            return
        if args.include_pages:
            parser.error('--include-pages requires --approve')
        sources = {c: args.documents.expanduser() / GROUPS[c] for c in args.only or GROUPS}
        if not stage_sources(sources, repo, dry_run=args.dry_run, soffice=args.soffice):
            parser.error('No standalone PDF or Office documents found; existing files unchanged')
    except (OSError, ValueError) as exc:
        parser.exit(1, f'Document import failed: {exc}\n')


if __name__ == '__main__':
    main()

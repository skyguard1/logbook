import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import pymupdf
from bs4 import BeautifulSoup

import import_documents as docs
import import_km_html as km
from import_algorithm_html import MANIFEST, Scrubber, clean_dom, run
from import_km_html import extract_article_html
from repair_deep_learning_images import run as repair_deep_learning


class ReferenceTests(unittest.TestCase):
    def test_preserve_content_on_both_sides_of_links(self):
        body = ('<p>先计算向量</p><blockquote><p>部门：数据平台部</p><p>技术分享：保留模型</p>'
                '<a href="https://km.oa.com/x"><b>方法</b><img src="/logbook/t.png"></a></blockquote>'
                '<p>说明（https://km.woa.com/foo）支持五个组件。</p>'
                '<p>参数：https://km.oa.com/v1，保留结论。<a href="https://km.oa.com/a">'
                'https://km.oa.com/a (go版本)</a></p><p>更多 https://km.oa.com/x后文</p>'
                '<pre>print(123)</pre><p>腾讯云提供推理服务</p>')
        soup = BeautifulSoup('<div>' + body + '</div>', 'html.parser')
        clean_dom(soup.div, Scrubber([]))
        legacy = extract_article_html('<div id="mce_view_content">' + body + '</div>')
        for result in (soup, BeautifulSoup(legacy, 'html.parser')):
            self.assertNotRegex(str(result), r'\.w?oa\.com|数据平台部|腾讯')
            self.assertEqual(result.img['src'], '/logbook/t.png')
            self.assertEqual(result.pre.get_text(), 'print(123)')
            for word in ('先计算向量', '技术分享：保留模型', '方法', '支持五个组件', '保留结论',
                         'go版本', '后文', '提供推理服务'):
                self.assertIn(word, result.get_text())

    def test_do_not_delete_text_following_an_organisation(self):
        article = extract_article_html('<div id="article_content">腾讯云示例<p>第二段</p>'
                                       '<p><a href="https://example.org/path">公开文档</a></p></div>')
        self.assertIn('示例', article)
        self.assertIn('第二段', article)
        self.assertIn('https://example.org/path', article)

    def test_unwrapping_does_not_turn_prose_into_a_byline(self):
        body = ('<p>来源：读缓存<a href="https://km.oa.com/x">https://km.oa.com/x</a>再查表</p>'
                '<p>部门：先取向量<a href="https://km.oa.com/y">参照图一</a>再排序</p>'
                '<p>左边<a href="https://km.oa.com/a"><b>https://km.</b>oa.com/a（示例）</a>右边</p>'
                '<p>参考user@km.oa.com，地址https://10.1.2.3/path。下一步</p>'
                '<pre><code>From: table\nfetch()</code></pre>')
        soup = BeautifulSoup('<div>' + body + '</div>', 'html.parser')
        clean_dom(soup.div, Scrubber([]))
        for article in (soup, BeautifulSoup(km.cleanup_article_html(body), 'html.parser')):
            self.assertNotRegex(str(article), r'https?://|oa\.com|user@|10\.1\.2\.3')
            for part in ('读缓存', '再查表', '先取向量', '参照图一', '再排序', '左边', '（示例）右边', '下一步'):
                self.assertIn(part, article.get_text())
            self.assertEqual(article.pre.get_text(), 'From: table\nfetch()')

    def test_office_text_keeps_code_and_adjacent_chinese(self):
        text = docs.redact('部门：数据平台部\n来源：先执行 fetch()（https://km.oa.com/ref）再处理。\n'
                           '前文https://192.168.0.5:8080/api后文；附录（第二版）')
        self.assertEqual(text, '来源：先执行 fetch()再处理。\n前文后文；附录（第二版）')


class ImportDocumentsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        (self.repo / '_config.yml').write_text('url: https://example.org/logbook\n')
        self.review = self.repo / '.document-review'
        self.root = self.repo / 'docs'
        self.root.mkdir()
        self.pdf = self.root / 'GNN.PDF'
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((30, 60), 'before https://km.oa.com/link after <script> {% endraw %}')
            document.new_page().draw_rect((24, 32, 82, 90))
            document.save(self.pdf)

    def test_private_conversion_then_explicit_import(self):
        before = self.pdf.read_bytes()
        record = docs.stage(self.pdf, 'algorithm', self.review)
        self.assertEqual(record['pages'], 2)
        self.assertEqual(record['sparse'], [2])
        self.assertEqual(record['categories'], ['算法', '图学习与知识图谱'])
        self.assertEqual(self.pdf.read_bytes(), before)
        self.assertFalse((self.repo / 'source').exists())
        draft = self.review / 'algorithm' / record['id'] / 'post.md'
        text = draft.read_text()
        self.assertNotIn('km.oa.com', text)
        self.assertNotIn('<script>', text)
        self.assertEqual(text.count('{% endraw %}'), 1)
        self.assertIn('before', text)
        self.assertIn('after', text)
        self.assertEqual(len(list((draft.parent / 'pages').glob('*.jpg'))), 2)
        draft.write_text(text.replace('before', 'reviewed'))
        self.assertEqual(docs.stage(self.pdf, 'algorithm', self.review), record)
        docs.write_index(self.review, [record])
        self.assertEqual(json.loads((self.review / 'manifest.json').read_text()), [record])
        post = docs.import_reviewed(self.repo, record['id'])
        self.assertIn('reviewed', post.read_text())
        self.assertNotIn('<img', post.read_text())
        self.assertFalse((self.repo / 'source/images').exists())
        with self.assertRaises(ValueError):
            docs.import_reviewed(self.repo, record['id'], True)

    def test_reviewed_images_have_site_root(self):
        row = docs.stage(self.pdf, 'deep-learning', self.review)
        post = docs.import_reviewed(self.repo, row['id'], True)
        src = BeautifulSoup(post.read_text(), 'html.parser').select('img')
        self.assertEqual(len(src), 2)
        for image in src:
            self.assertTrue(image['src'].startswith('/logbook/images/documents/'))
            self.assertTrue((self.repo / 'source' / image['src'].removeprefix('/logbook/')).is_file())

    def test_only_standalone_documents_and_local_files(self):
        for name in ['note.doc', 'data.DOCX', 'demo.ppt', 'slides.PPTX', '~$draft.docx',
                     'ignore.txt', '.tmp/hidden.pdf', 'page_files/image.pdf']:
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
        (self.root / 'escape.pdf').symlink_to(self.repo / '_config.yml')
        self.assertEqual({p.name for p in docs.documents(self.root)},
                         {'note.doc', 'data.DOCX', 'demo.ppt', 'slides.PPTX', 'GNN.PDF'})

    def test_word_and_slides_use_a_temporary_profile(self):
        def convert(args, **kwargs):
            self.assertTrue(kwargs['check'])
            self.assertTrue(any(arg.startswith('-env:UserInstallation=file:') for arg in args))
            self.assertIn('--headless', args)
            self.assertNotEqual(Path(args[-1]).parent, self.root)
            Path(args[-1]).with_suffix('.pdf').write_bytes(self.pdf.read_bytes())

        for ext in ('doc', 'docx', 'ppt', 'pptx'):
            file = self.root / ('slides.' + ext)
            file.write_bytes(ext.encode())
            with patch('import_documents.subprocess.run', side_effect=convert):
                record = docs.stage(file, 'algorithm-platform', self.review, self.pdf)
            self.assertEqual(record['format'], ext)
            self.assertEqual(record['pages'], 2)
            self.assertEqual(record['categories'], ['算法平台', '平台工程与评估'])

    def test_broken_document_is_not_a_post(self):
        self.pdf.write_bytes(b'not a PDF')
        with self.assertRaises(pymupdf.FileDataError):
            docs.stage(self.pdf, 'linux', self.review)
        self.assertFalse(list(self.review.rglob('post.md')))

    def test_mixed_folder_dry_run_and_document_only_rerun(self):
        page = self.root / 'example.html'
        page.write_text('<div id="article_content"><p>HTML 正文</p></div>')
        (self.root / 'duplicate.pdf').write_bytes(self.pdf.read_bytes())
        preview = run(self.root, self.repo, dry_run=True)
        self.assertEqual(preview['review_documents'], 2)
        self.assertFalse(self.review.exists())
        self.assertFalse((self.repo / 'source').exists())
        result = run(self.root, self.repo)
        self.assertEqual(len(result['articles']), 1)
        self.assertEqual(len(list(self.review.rglob('post.md'))), 1)
        post = self.repo / result['articles'][0]['path']
        self.assertIn('HTML 正文', post.read_text())
        before = (self.repo / MANIFEST).read_bytes()
        page.unlink()
        self.assertEqual(run(self.root, self.repo)['articles'], [])
        self.assertEqual((self.repo / MANIFEST).read_bytes(), before)
        self.assertTrue(post.exists())
        self.assertEqual(repair_deep_learning(self.root, self.repo)['review_documents'], 2)
        records = json.loads((self.review / 'manifest.json').read_text())
        self.assertEqual({r['category'] for r in records}, {'algorithm', 'deep-learning'})
        self.assertEqual(list((self.repo / 'source/_posts').rglob('*.md')), [post])

    def test_document_only_legacy_category_keeps_posts_and_readme(self):
        posts = self.repo / 'source/_posts'
        (posts / 'es').mkdir(parents=True)
        current = posts / 'es/original.md'
        current.write_text('已有文章')
        readme = self.repo / 'README.md'
        readme.write_text('手写说明\n' + km.README_SENTINEL)
        args = Namespace(deep_learning_dir='', kubernetes_dir='', linux_dir='', es_dir=str(self.root),
                         only=['es'], replace_category=True)
        with patch.multiple(km, REPO_ROOT=self.repo, POSTS_ROOT=posts, ASSETS_ROOT=self.repo / 'source/images'), \
                patch.object(km, 'parse_args', return_value=args):
            km.main()
            self.assertEqual(current.read_text(), '已有文章')
            self.assertEqual(len(list((self.review / 'es').rglob('post.md'))), 1)
            args.replace_category = False
            (self.root / 'new.html').write_text('<div id="article_content"><p>后续文章</p></div>')
            km.main()
        self.assertTrue(readme.read_text().startswith('手写说明'))
        self.assertIn('后续文章', (posts / 'es/new.md').read_text())

    def test_partial_failure_preserves_successful_drafts_but_does_not_publish(self):
        (self.root / 'broken.pdf').write_bytes(b'not a PDF')
        (self.root / 'new.html').write_text('<div id="article_content">内容</div>')
        with self.assertRaisesRegex(ValueError, '1 document'):
            run(self.root, self.repo)
        self.assertEqual(len(json.loads((self.review / 'manifest.json').read_text())), 1)
        self.assertFalse((self.repo / 'source').exists())

    def test_missing_review_page_never_leaves_an_incomplete_import(self):
        row = docs.stage(self.pdf, 'algorithm', self.review)
        (self.review / 'algorithm' / row['id'] / 'pages/0002.jpg').unlink()
        with self.assertRaisesRegex(ValueError, 'invalid reviewed page'):
            docs.import_reviewed(self.repo, row['id'], True)
        self.assertFalse((self.repo / 'source').exists())

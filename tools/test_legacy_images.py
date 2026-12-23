import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bs4 import BeautifulSoup

import import_km_html as km
from test_import_algorithm_html import tiny_png


class LegacyImagesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / 'docs' / '腾讯示例 - 基础架构部 - KM平台.html'
        self.assets = self.source.with_name(self.source.stem + '_files')
        self.assets.mkdir(parents=True)
        self.images = root / 'source/images'
        config = patch.multiple(km, POSTS_ROOT=root / 'source/_posts',
                                ASSETS_ROOT=self.images, SITE_ROOT='/logbook/')
        config.start()
        self.addCleanup(config.stop)

    def write(self, html, overwrite=True):
        self.source.write_text(f'<div id="mce_view_content">{html}</div>', encoding='utf-8')
        result = km.write_article('es', self.source, set(), overwrite=overwrite)
        return result.output_path.read_text(encoding='utf-8')

    def test_resolve_before_scrubbing_and_keep_figures_across_links(self):
        (self.assets / 'cos-file-url(1)').write_bytes(tiny_png())
        (self.assets / '原 图.png').write_bytes(tiny_png())
        html = self.write(
            f'<p>开头</p><p><img src="./{self.assets.name}/cos-file-url(1)"></p>'
            '<p>中间</p><p><a href="https://km.oa.com/article">说明</a></p>'
            '<a href="https://km.woa.com/gallery">'
            f"<img data-src='unused' src='./{self.assets.name}/原%20图.png?v=1'></a>"
            '<p>结尾</p>')
        self.assertNotRegex(html, r'腾讯|基础架构部|KM平台|_files|\.w?oa\.com')
        soup = BeautifulSoup(html, 'html.parser')
        self.assertIn('开头中间说明结尾', soup.get_text(strip=True))
        self.assertEqual(len(soup.select('img')), 2)
        self.assertEqual(soup.img['src'], soup.select('img')[1]['src'])
        self.assertTrue(soup.img['src'].startswith('/logbook/images/es/'))
        resource = self.images / soup.img['src'].removeprefix('/logbook/images/')
        self.assertEqual(resource.read_bytes(), tiny_png())
        (self.assets / 'cos-file-url(1)').unlink()
        self.assertEqual(self.write('<p>部分导出</p>', overwrite=False), html)
        self.assertTrue(resource.is_file())

    def test_drop_only_placeholders_with_a_restored_full_image(self):
        (self.assets / 'photo').write_bytes(tiny_png())
        placeholder = '<img data-attr-org-src-id="paired">'
        html = self.write(
            f'<p>{placeholder} <img src="./{self.assets.name}/photo"></p>'
            f'<p>{placeholder}</p><p><img data-attr-org-src-id="unmatched"></p>')
        soup = BeautifulSoup(html, 'html.parser')
        self.assertEqual(len(soup.select('img[src]')), 1)
        self.assertEqual([img['data-attr-org-src-id'] for img in soup.select('img:not([src])')],
                         ['unmatched'])

    def test_do_not_copy_broken_or_escaped_resources(self):
        (self.assets / 'broken.png').write_text('<html>error</html>')
        outside = self.source.parent.parent / 'outside.png'
        outside.write_bytes(tiny_png())
        (self.assets / 'link.png').symlink_to(outside)
        html = self.write(''.join(f'<img src="./{self.assets.name}/{name}">'
                                  for name in ['broken.png', 'link.png', 'missing.png']))
        self.assertNotIn('<img', html)
        self.assertFalse(list(self.images.rglob('*.png')))

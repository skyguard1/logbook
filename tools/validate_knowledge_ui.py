#!/usr/bin/env python3
"""Exercise the local site after a clean build. Requires Playwright and Chrome."""
import argparse
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import expect, sync_playwright

from import_algorithm_html import REPO, site_root


def validate(origin):
    if urlsplit(origin).hostname not in {'localhost', '127.0.0.1', '::1'}:
        raise ValueError('Use a local preview server')
    home = origin + site_root(REPO)
    chrome = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(**({'executable_path': str(chrome)} if chrome.exists() else {}))
        page = browser.new_page(has_touch=True)
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.on('response', lambda response: errors.append(response.status) if response.status >= 400 else None)
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(home) else route.abort())
        for width in (320, 800, 1440):
            page.set_viewport_size({'width': width, 'height': 900})
            page.goto(home)
            expect(page.locator('.article-title-link').first).to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
            assert page.evaluate('''async () => {
                const img = new Image();
                img.src = getComputedStyle(document.querySelector('#banner')).backgroundImage.slice(5, -2);
                await img.decode();
                return img.naturalWidth > 0;
            }''')
            toggle = page.locator('.category-toggle').first
            children = page.locator('#' + toggle.get_attribute('aria-controls'))
            expect(children).to_be_hidden()
            toggle.click()
            expect(children.locator('a').first).to_be_visible()
            toggle.click()
            expect(children).to_be_hidden()
            page.keyboard.press('/')
            field = page.locator('.search-form-input')
            expect(field).to_be_focused()
            field.fill('zz-no-such-post-999')
            expect(page.locator('#search-status')).to_contain_text('没有找到')
            page.keyboard.press('Escape')
            expect(field).to_be_hidden()
            page.locator('.nav-search-btn').click()
            field.fill('translog')
            result = page.locator('#search-results a').first
            expect(result).to_contain_text('translog')
            target = urljoin(home, result.get_attribute('href'))
            field.press('Enter')
            page.wait_for_url(target)
            expect(page.locator('.article-title')).to_contain_text('translog')
            images = page.locator('.article-entry img')
            expect(images).to_have_count(21)
            assert images.evaluate_all('''async imgs => {
                await Promise.all(imgs.map(img => { img.loading = 'eager'; return img.decode(); }));
                return imgs.every(img => img.naturalWidth && img.clientWidth && img.clientWidth <= innerWidth);
            }''')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
            page.goto(home)
            page.locator('.article-title-link').first.click()
            link = page.locator('.article-entry a[href^="/"]').first
            dest = urljoin(home, link.get_attribute('href'))
            link.click()
            page.wait_for_url(dest)
            expect(page.locator('.article-entry img').first).to_be_visible()
            print(f'PASS: {width}px navigation, search, image decoding and article links', flush=True)
        browser.close()
    assert not errors, errors


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', default='http://127.0.0.1:4000')
    validate(parser.parse_args().origin.rstrip('/'))

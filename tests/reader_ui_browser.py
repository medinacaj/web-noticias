"""Checks against the real generated document and Chromium; run explicitly."""
import asyncio
import json
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from threading import Thread
from pathlib import Path
import unittest
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = Path('/tmp/web-noticias-ux-captures')


class ReaderBrowserTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(ROOT / "public")))
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    async def asyncSetUp(self):
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
        self.context = await self.browser.new_context(viewport={"width": 1440, "height": 1000}, color_scheme='light', reduced_motion='reduce')
        # Third-party image/font availability is not a prerequisite for interaction tests.
        await self.context.route('https://**/*', lambda route: route.abort())
        self.page = await self.context.new_page()
        self.page.set_default_timeout(8000)
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        await self.page.goto(self.url)

    async def asyncTearDown(self):
        await self.context.close()
        await self.browser.close()
        await self.pw.stop()
        self.assertEqual(self.errors, [])

    async def toggle_view_options(self):
        mobile = await self.page.evaluate("!matchMedia('(min-width: 1024px)').matches")
        container = '#nav-tools' if mobile else '#header-actions'
        # Resize may be reflected in CSS before the media-change handler moves the controls.
        button = self.page.locator(container + ' #view-options-toggle')
        await button.wait_for(state='attached')
        if mobile and not await button.is_visible():
            await self.page.locator('#menu-toggle').click()
        await button.click()

    async def toggle_library(self):
        button = self.page.locator('#library-toggle')
        if not await button.is_visible():
            await self.page.locator('#menu-toggle').click()
        await button.click()

    async def dense_reading_fixture(self, with_images=False, count=40, radar=False, with_excerpts=False):
        import tempfile
        from datetime import datetime, timedelta, timezone
        import fetch_noticias as news
        now = datetime(2026, 11, 1, 16, tzinfo=timezone.utc)
        stories = [{'category': 'nacional', 'title': f'Información nacional de prueba {i}',
                    'sources': ['QA Par' if i % 2 == 0 else 'QA Impar'],
                    'source_url': 'https://qa.example', 'link': f'https://qa.example/nota/{i}',
                    'published': (now - timedelta(minutes=i)).isoformat(),
                    'image': f'https://qa.example/images/{i}.png' if with_images else '', 'summary': ''}
                   for i in range(count)]
        if radar:
            for story in stories:story['sources'] += ['QA Dos','QA Tres','QA Cuatro']
        if with_excerpts:
            for story in stories:
                story['summary'] = 'La organización detalló los plazos y el alcance de la medida durante la mañana.'
        if with_images:
            import base64
            pixel = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
            await self.page.route('https://qa.example/images/**', lambda route: route.fulfill(content_type='image/png', body=pixel))
        with tempfile.TemporaryDirectory() as folder:
            news.build_site(stories, now, folder)
            body = Path(folder, 'index.html').read_text()
        await self.page.route('**/?dense-reading=1', lambda route: route.fulfill(content_type='text/html', body=body))
        await self.page.goto(self.url + '?dense-reading=1')

    async def test_shared_reading_preferences_follow_changes_in_a_second_tab(self):
        today = await self.context.new_page()
        await today.route('**/reading-pages.js', lambda route: route.fulfill(path=ROOT / 'static' / 'reading-pages.js'))
        try:
            await today.goto(self.url + 'hoy.html')
            from playwright.async_api import expect
            await today.locator('#reading-size').select_option('large')
            await expect(self.page.locator('#contenido')).to_have_attribute('data-text-size', 'large')
            await today.locator('#reading-theme, #theme-toggle').first.click()
            await expect(self.page.locator('html')).to_have_attribute('data-theme', 'dark')
            await self.toggle_view_options()
            await self.page.locator('#text-size').select_option('small')
            await expect(today.locator('#reading-size')).to_have_value('small')
            await self.page.locator('#theme-select').select_option('system')
            await expect(today.locator('html')).to_have_attribute('data-theme', 'light')
            await self.page.evaluate('localStorage.clear()')
            await expect(today.locator('#reading-size')).to_have_value('normal')
        finally:
            await today.close()

    async def test_reading_controls_preserve_unrelated_preferences_from_other_tabs(self):
        from playwright.async_api import expect

        await self.toggle_view_options()
        second = await self.context.new_page()
        try:
            await second.goto(self.url)
            toggle = second.locator("#view-options-toggle")
            if not await toggle.is_visible():
                await second.locator("#menu-toggle").click()
            await toggle.click()

            # A column change in a stale tab must not erase the other tab's limit.
            await self.page.locator("#cards-per-section").select_option("24")
            await second.locator("#column-count").select_option("3")
            await expect(second.locator("#column-count")).to_have_value("3")
            self.assertEqual(await second.evaluate(
                "() => localStorage.getItem('noticias:section-limit:v1')"), "24")

            # Symmetric case: editing the limit cannot silently reset columns.
            await self.page.locator("#cards-per-section").select_option("12")
            await second.reload()
            await expect(second.locator("#column-count")).to_have_value("3")
            await expect(second.locator("#cards-per-section")).to_have_value("12")
        finally:
            await second.close()

    async def test_mobile_view_settings_open_inside_the_visible_drawer(self):
        for width in (320, 390, 768):
            await self.page.set_viewport_size({'width': width, 'height': 844})
            await self.page.reload()
            await self.toggle_view_options()
            await self.page.wait_for_timeout(80)
            rect = await self.page.locator('#view-options-panel').evaluate('''el => {
              const r=el.getBoundingClientRect();return {top:r.top,bottom:r.bottom,h:innerHeight};
            }''')
            self.assertGreaterEqual(rect['top'], 0, (width, rect))
            self.assertLessEqual(rect['bottom'], rect['h'] + 1, (width, rect))
            self.assertTrue(await self.page.locator('#theme-select').is_visible())
            await self.page.keyboard.press('Escape')
            self.assertEqual(await self.page.evaluate('document.activeElement.id'), 'menu-toggle')

    async def grouped_reading_fixture(self):
        import tempfile
        from datetime import datetime, timedelta, timezone
        import fetch_noticias as news
        now = datetime(2026,11,2,12,tzinfo=timezone.utc)
        items=[]
        for key, count in (('politica',16),('regiones',4),('nacional',4),('salud-ciencia',3),('medioambiente',3),('tecnologia',3)):
            for i in range(count):
                items.append({'category':key,'title':f'Información de {key} número {i}',
                    'sources':['QA Par' if i%2==0 else 'QA Impar'],'source_url':'https://qa.example',
                    'link':f'https://qa.example/{key}/{i}','published':(now-timedelta(minutes=i+1)).isoformat(),'image':'','summary':''})
        with tempfile.TemporaryDirectory() as folder:
            news.build_site(items,now,folder)
            body=Path(folder,'index.html').read_text()
        await self.page.route('**/?grouped-reading=1',lambda r:r.fulfill(content_type='text/html',body=body))
        await self.page.goto(self.url+'?grouped-reading=1')
        return body

    async def test_grouped_section_filters_combine_with_source_and_reading_limit(self):
        await self.grouped_reading_fixture()
        self.assertEqual(await self.page.locator('#titulo-nacional').inner_text(),'Chile')
        self.assertEqual(await self.page.locator('#site-nav a[href="#cat-politica"]').count(),0)
        await self.toggle_view_options()
        await self.page.locator('#cards-per-section').select_option('12')
        await self.page.keyboard.press('Escape')
        await self.page.locator('#cat-nacional [data-topic-filter="politica"]').click()
        grid=self.page.locator('#noticias-nacional')
        visible=grid.locator('.feature:visible,.compact-list>li:visible')
        self.assertGreater(await visible.count(),0)
        self.assertLessEqual(await visible.count(),12)
        self.assertEqual(set(await visible.locator('h3 a[data-key]').evaluate_all('es=>es.map(e=>e.dataset.key)')),{'politica'})
        await self.toggle_view_options()
        await self.page.locator('#source-preference').select_option('QA Impar')
        await self.page.keyboard.press('Escape')
        self.assertGreater(await visible.count(),0)
        for source in await visible.locator('.source-name').all_inner_texts():self.assertEqual(source,'QA Impar')
        await self.page.locator('#cat-nacional [data-topic-filter=""]').click()
        self.assertGreater(len(set(await visible.locator('h3 a').evaluate_all('es=>es.map(e=>e.dataset.key)'))),1)

    async def test_subtopic_filter_is_restored_when_returning_without_bfcache(self):
        body=await self.grouped_reading_fixture()
        browser=await self.pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-features=BackForwardCache'])
        context=await browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce')
        try:
            await context.route('https://**/*',lambda r:r.abort())
            page=await context.new_page()
            await page.route('**/?grouped-reading=1',lambda r:r.fulfill(content_type='text/html',body=body))
            await page.route('https://qa.example/**',lambda r:r.fulfill(content_type='text/html',body='<p>Medio original</p>'))
            await page.goto(self.url+'?grouped-reading=1')
            button=page.locator('#cat-nacional [data-topic-filter="regiones"]')
            await button.click()
            link=page.locator('#noticias-nacional h3 a:visible').first
            await link.click()
            await page.go_back(wait_until='domcontentloaded')
            await page.wait_for_timeout(120)
            self.assertEqual(await button.get_attribute('aria-pressed'),'true')
            self.assertEqual(set(await page.locator('#noticias-nacional h3 a:visible').evaluate_all('es=>es.map(e=>e.dataset.key)')),{'regiones'})
        finally:
            await context.close();await browser.close()

    async def reading_pages_fixture(self):
        from datetime import datetime, timedelta, timezone
        from unittest.mock import patch
        from urllib.parse import urlsplit
        import mimetypes,tempfile
        import fetch_noticias as news
        now=datetime(2026,11,2,12,tzinfo=timezone.utc)
        stories=[{'title':f'Subsidio y empleo: nuevas convocatorias de vivienda {i}',
                  'category':category,'sources':[f'Editor {i}','Dos','Tres','Cuatro'],
                  'link':f'https://qa.example/n/{i}','source_url':'https://qa.example',
                  'published':(now-timedelta(minutes=i+1)).isoformat(),'summary':'','image':''}
                 for i,category in enumerate(('nacional','economia','tecnologia','cultura','internacional','latinoamerica'))]
        with tempfile.TemporaryDirectory() as folder,patch.object(news,'SITE_URL',self.url.rstrip('/')):
            news.build_site(stories,now,folder)
            files={str(p.relative_to(folder)):p.read_bytes() for p in Path(folder).rglob('*') if p.is_file()}
        async def response(route):
            path=urlsplit(route.request.url).path.lstrip('/') or 'index.html'
            if path in files:await route.fulfill(body=files[path],content_type=mimetypes.guess_type(path)[0] or 'text/plain')
            else:await route.continue_()
        await self.page.route(self.url+'**',response)
        return files

    async def test_daily_reading_pages_share_preferences_and_work_in_mobile(self):
        files=await self.reading_pages_fixture()
        await self.page.goto(self.url+'hoy.html')
        self.assertEqual(await self.page.locator('h1').inner_text(),'Tu día, en perspectiva')
        self.assertEqual(await self.page.locator('#resumen .reading-card').count(),5)
        await self.page.locator('#reading-size').select_option('small')
        await self.page.locator('#reading-theme').click()
        await self.page.reload()
        self.assertEqual(await self.page.locator('#reading-size').input_value(),'small')
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'),'dark')
        await self.page.locator('#seguimiento h3 a').first.click()
        self.assertTrue(await self.page.locator('#publicaciones').is_visible())
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'),'dark')
        for width in (320,390,768,1440,2560):
            await self.page.set_viewport_size({'width':width,'height':900})
            await self.page.wait_for_timeout(70)
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'),width)
            self.assertGreaterEqual((await self.page.locator('#reading-theme').bounding_box())['height'],44)
        await self.page.locator('.reading-brand').click()
        self.assertEqual(await self.page.locator('#text-size').input_value(),'small')
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'),'dark')

    async def test_reading_preferences_apply_before_delayed_page_script(self):
        files=await self.reading_pages_fixture()
        await self.page.evaluate("localStorage.setItem('noticias:theme:v1','dark');localStorage.setItem('noticias:text-size:v1','large')")
        ready=asyncio.Event()
        async def delayed(route):
            await ready.wait()
            await route.fulfill(content_type='text/javascript',body=files['reading-pages.js'])
        await self.page.route(self.url+'reading-pages.js',delayed)
        topic=next(name for name in files if name.startswith('temas/') and name.endswith('.html'))
        for path in ('hoy.html',topic):
            ready.clear()
            try:
                await self.page.goto(self.url+path,wait_until='commit')
                await self.page.locator('h1').wait_for(state='visible')
                self.assertEqual(await self.page.locator('html').get_attribute('data-theme'),'dark')
                self.assertEqual(await self.page.locator('body').evaluate('e=>getComputedStyle(e).fontSize'),'18px')
            finally:
                ready.set()
                await self.page.wait_for_load_state('domcontentloaded')

    async def test_public_pages_share_editorial_theme_and_text_scale(self):
        files = await self.reading_pages_fixture()
        topic = next(name for name in files if name.startswith('temas/') and name.endswith('.html'))
        routes = ('hoy.html', topic, 'archivo/index.html', 'sobre-el-portal.html',
                  'boletin-diario.html', '404.html')
        await self.page.set_viewport_size({'width': 320, 'height': 840})
        for theme, size, color, font_size in (
            ('light', 'small', 'rgb(233, 232, 226)', '14px'),
            ('dark', 'large', 'rgb(17, 19, 21)', '18px'),
        ):
            await self.page.evaluate('''([theme, size]) => {
                localStorage.setItem('noticias:theme:v1', theme);
                localStorage.setItem('noticias:text-size:v1', size);
            }''', [theme, size])
            for route in routes:
                await self.page.goto(self.url + route)
                self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), theme, route)
                body = self.page.locator('body')
                self.assertEqual(await body.evaluate('el => getComputedStyle(el).backgroundColor'), color, route)
                self.assertEqual(await body.evaluate('el => getComputedStyle(el).fontSize'), font_size, route)
                button = self.page.get_by_role('button', name='Cambiar al modo ' + ('claro' if theme == 'dark' else 'oscuro'))
                self.assertGreaterEqual((await button.bounding_box())['height'], 44, route)
                self.assertFalse(await body.evaluate('el => el.scrollWidth > innerWidth + 1'), route)
        await self.page.get_by_role('button', name='Cambiar al modo claro').click()
        await self.page.goto(self.url)
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')

    async def test_missing_page_uses_local_branding_with_unavailable_canonical_origin(self):
        from scripts.editorial_pages import render_not_found

        missing = self.url + 'web-noticias/archivo/entrada-inexistente'
        body = render_not_found('https://portal.example/web-noticias')
        await self.page.route(missing, lambda route: route.fulfill(status=404, content_type='text/html', body=body))
        await self.page.evaluate("localStorage.setItem('noticias:theme:v1','dark')")
        response = await self.page.goto(missing)
        self.assertEqual(response.status, 404)
        self.assertEqual(await self.page.locator('body').evaluate('el => getComputedStyle(el).backgroundColor'),
                         'rgb(17, 19, 21)')
        self.assertTrue(await self.page.locator('.reading-brand img').evaluate('el => el.complete && el.naturalWidth > 0'))
        await self.page.get_by_role('button', name='Cambiar al modo claro').click()
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')

    async def test_reading_preferences_include_small_text_columns_and_section_limit(self):
        await self.dense_reading_fixture()
        await self.toggle_view_options()
        self.assertIn('small', await self.page.locator('#text-size option').evaluate_all('es=>es.map(e=>e.value)'))
        await self.page.locator('#text-size').select_option('small')
        await self.page.locator('#column-count').select_option('3')
        await self.page.locator('#cards-per-section').select_option('12')
        grid = self.page.locator('#noticias-nacional')
        self.assertEqual(await grid.locator('.feature:visible,.compact-list>li:visible').count(), 12)
        await self.page.reload()
        self.assertEqual(await self.page.locator('#text-size').input_value(), 'small')
        self.assertEqual(await self.page.locator('#column-count').input_value(), '3')
        self.assertEqual(await self.page.locator('#cards-per-section').input_value(), '12')
        self.assertEqual(await self.page.locator('#contenido').get_attribute('data-columns'), '3')
        self.assertEqual(await grid.locator('.feature:visible,.compact-list>li:visible').count(), 12)

    async def test_show_more_keyboard_focuses_first_revealed_headline(self):
        for width in (390, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 844})
            await self.page.goto(self.url)
            await self.dense_reading_fixture(count=17)
            grid = self.page.locator('#noticias-nacional')
            more = self.page.locator('[data-show-more][aria-controls="noticias-nacional"]')
            for key in ('Enter', 'Space'):
                headline = grid.locator('[data-extra] h3 a, [data-extra] > a').first
                href = await headline.get_attribute('href')
                await more.focus()
                await self.page.keyboard.press(key)
                self.assertEqual(await self.page.evaluate('document.activeElement.getAttribute("href")'), href, (width, key))
            self.assertFalse(await more.is_visible())
            await self.page.unroute('**/?dense-reading=1')

    async def test_filters_and_show_more_use_the_selected_section_limit(self):
        await self.dense_reading_fixture()
        await self.toggle_view_options()
        await self.page.locator('#cards-per-section').select_option('12')
        await self.page.locator('#source-preference').select_option('QA Par')
        await self.page.locator('#source-sort').select_option('relevance')
        grid = self.page.locator('#noticias-nacional')
        self.assertEqual(await grid.locator('.feature:visible,.compact-list>li:visible').count(), 12)
        await self.page.keyboard.press('Escape')
        await self.page.locator('[data-show-more][aria-controls="noticias-nacional"]').click()
        available = await grid.locator('.feature:not([data-source-hidden]),.compact-list>li:not([data-source-hidden])').count()
        self.assertEqual(await grid.locator('.feature:visible,.compact-list>li:visible').count(), min(24, available))
        await self.toggle_view_options()
        await self.page.locator('#source-preference').select_option('')
        await self.page.locator('#cards-per-section').select_option('all')
        total = await grid.locator('.feature,.compact-list>li').count()
        self.assertEqual(await grid.locator('.feature:visible,.compact-list>li:visible').count(), total)
        self.assertFalse(await self.page.locator('[data-show-more][aria-controls="noticias-nacional"]').is_visible())

    async def test_reading_reset_and_invalid_stored_preferences_are_safe(self):
        await self.dense_reading_fixture()
        await self.toggle_view_options()
        await self.page.locator('#text-size').select_option('large')
        await self.page.locator('#column-count').select_option('4')
        await self.page.locator('#cards-per-section').select_option('24')
        await self.page.locator('#view-reset').click()
        self.assertEqual(await self.page.locator('#text-size').input_value(), 'normal')
        self.assertEqual(await self.page.locator('#density-switch').input_value(), 'compact')
        self.assertEqual(await self.page.locator('#column-count').input_value(), 'auto')
        self.assertEqual(await self.page.locator('#cards-per-section').input_value(), '6')
        await self.page.evaluate('''() => {
          localStorage.setItem('noticias:columns:v1','999');
          localStorage.setItem('noticias:section-limit:v1','NaN');
          localStorage.setItem('noticias:text-size:v1','broken');
        }''')
        await self.page.reload()
        self.assertEqual(await self.page.locator('#column-count').input_value(), 'auto')
        self.assertEqual(await self.page.locator('#cards-per-section').input_value(), '6')
        self.assertEqual(await self.page.locator('#text-size').input_value(), 'normal')

    async def test_saving_a_card_keeps_keyboard_focus_on_its_button(self):
        button = self.page.locator('#contenido .section-grid .save-story').first
        await button.focus()
        await self.page.keyboard.press('Enter')
        self.assertTrue(await button.evaluate('el=>el===document.activeElement'))
        self.assertEqual(await button.get_attribute('aria-pressed'), 'true')

    async def test_compact_front_page_is_short_and_keeps_real_thumbnails(self):
        await self.dense_reading_fixture(with_images=True)
        self.assertEqual(await self.page.locator('#density-switch').input_value(), 'compact')
        self.assertLessEqual((await self.page.locator('.section').first.bounding_box())['y'], 820)
        self.assertTrue(await self.page.locator('.section-grid .media:not(.media--source)').first.is_visible())
        self.assertLessEqual((await self.page.locator('.lead > .media').bounding_box())['height'], 350)
        for size in ('small','normal','large'):
            await self.toggle_view_options()
            await self.page.locator('#text-size').select_option(size)
            await self.page.keyboard.press('Escape')
            font = await self.page.locator('.section-grid .meta').first.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)')
            self.assertGreaterEqual(font, 12 if size=='small' else 13)

    async def test_compact_and_editorial_use_distinct_photo_layouts(self):
        await self.dense_reading_fixture(with_images=True, with_excerpts=True)
        grid = self.page.locator('#noticias-nacional')
        cards = (
            (grid.locator('.feature').first, '.news-body'),
            (grid.locator('.compact').first, '.news-body'),
        )

        async def choose(mode):
            await self.toggle_view_options()
            await self.page.locator('#density-switch').select_option(mode)
            await self.page.keyboard.press('Escape')

        for width in (320, 390, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 900})
            await choose('compact')
            for card, content in cards:
                media = await card.locator('.media').bounding_box()
                title = await card.locator(content).bounding_box()
                self.assertLessEqual(media['x'] + media['width'], title['x'], width)
            await choose('editorial')
            for card, content in cards:
                media = await card.locator('.media').bounding_box()
                title = await card.locator(content).bounding_box()
                self.assertLessEqual(media['y'] + media['height'], title['y'], width)
                self.assertAlmostEqual(media['width'], title['width'], delta=1, msg=width)
                self.assertTrue(await card.locator('.card-footer .save-story').is_visible())
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 1'))
        await self.page.reload()
        self.assertEqual(await self.page.locator('#density-switch').input_value(), 'editorial')
        feature = grid.locator('.feature').first
        await feature.locator('.media img').dispatch_event('error')
        fallback = await feature.locator('.media--source').bounding_box()
        card = await feature.bounding_box()
        self.assertLess(fallback['width'], card['width'] / 2)
        await choose('headlines')
        self.assertFalse(await grid.locator('.feature .media').first.is_visible())

    async def test_editorial_shows_source_excerpts_with_normal_text(self):
        await self.dense_reading_fixture(with_excerpts=True)
        descriptions = [
            self.page.locator(selector) for selector in (
                '.lead .dek', '.rail-item .dek', '.section-grid .feature .dek',
                '.section-grid .compact .dek',
            )
        ]
        for width in (320, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 900})
            for mode in ('editorial', 'compact', 'headlines'):
                await self.toggle_view_options()
                await self.page.locator('#density-switch').select_option(mode)
                self.assertEqual(await self.page.locator('#text-size').input_value(), 'normal')
                await self.page.keyboard.press('Escape')
                for description in descriptions:
                    self.assertGreater(await description.count(), 0)
                    self.assertEqual(await description.first.is_visible(), mode == 'editorial', (width, mode))
                    self.assertIn('los plazos y el alcance', await description.first.inner_text())
                self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 1'))

    async def test_columns_adapt_to_width_and_last_row_uses_the_space(self):
        await self.dense_reading_fixture()
        for width,columns in ((2560,4),(1920,3),(1440,2),(390,1)):
            await self.page.set_viewport_size({'width':width,'height':1000})
            await self.toggle_view_options()
            await self.page.locator('#column-count').select_option(str(columns) if columns>1 else '4')
            await self.page.keyboard.press('Escape')
            await self.page.wait_for_timeout(80)
            rows=await self.page.locator('#noticias-nacional').evaluate('''grid=>{
              const cards=[...grid.querySelectorAll('.feature,.compact-list>li')].filter(e=>e.getClientRects().length);
              return cards.map(e=>{const r=e.getBoundingClientRect();return {top:r.top,left:r.left,right:r.right}});
            }''')
            first=[r for r in rows if abs(r['top']-rows[0]['top'])<2]
            self.assertEqual(len(first), columns, (width,rows))
            last=[r for r in rows if abs(r['top']-rows[-1]['top'])<2]
            grid=await self.page.locator('#noticias-nacional').bounding_box()
            self.assertAlmostEqual(last[0]['left'],grid['x'],delta=2)
            self.assertAlmostEqual(last[-1]['right'],grid['x']+grid['width'],delta=2)
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))

    async def test_text_only_rows_fill_the_card_without_hiding_the_headline(self):
        await self.dense_reading_fixture()
        for width in (320,390,1440):
            await self.page.set_viewport_size({'width':width,'height':900})
            card=self.page.locator('#noticias-nacional .compact-list>li:visible').first
            inner=await card.locator('.compact').bounding_box()
            heading=await card.locator('h3').bounding_box()
            outer=await card.bounding_box()
            self.assertIsNotNone(heading,(width,inner,outer))
            self.assertGreater(heading['width'],100,(width,heading,outer))
            self.assertLessEqual(inner['x']+inner['width'],outer['x']+outer['width'],width)
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth>innerWidth+1'))

    async def test_coverage_radar_is_compact_until_the_reader_opens_it(self):
        await self.dense_reading_fixture(radar=True)
        radar=self.page.locator('details.coverage-radar:not(.signal-timeline)')
        self.assertEqual(await radar.count(),1)
        self.assertFalse(await radar.evaluate('e=>e.open'))
        self.assertLessEqual((await self.page.locator('.section').first.bounding_box())['y'],800)
        await radar.locator('summary').focus()
        await self.page.keyboard.press('Enter')
        self.assertTrue(await radar.evaluate('e=>e.open'))
        self.assertTrue(await radar.locator('li').first.is_visible())

    async def test_back_restores_open_guides_and_radar_without_bfcache(self):
        from datetime import datetime, timezone
        import tempfile
        import fetch_noticias as news
        now=datetime(2026,10,31,12,tzinfo=timezone.utc)
        articles=[{'title':f'Noticia nacional {i}','category':'nacional','sources':['QA A','QA B','QA C','QA D'],
                   'source_url':'https://qa.example','link':f'https://qa.example/n/{i}',
                   'published':now.isoformat(),'image':'','summary':''} for i in range(10)]
        cinema=[{'title':"'Horizonte': la nueva serie de Netflix ya tiene fecha de estreno",
                 'source':'Espinof','source_url':'https://www.espinof.com',
                 'link':'https://www.espinof.com/qa/horizonte','published':'2026-10-30T10:00:00Z'}]
        guides=[{'title':'Estrenos Netflix del 26 al 30 de octubre de 2026','source':'Cine PREMIERE',
                 'source_url':'https://cinepremiere.com.mx','link':'https://cinepremiere.com.mx/qa/back-guide',
                 'published':'2026-10-30T11:00:00Z'}]
        with tempfile.TemporaryDirectory() as folder:
            news.build_site(articles,now,folder,premiere_news=cinema,release_guides=guides)
            body=Path(folder,'index.html').read_text()
        browser=await self.pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-features=BackForwardCache'])
        context=await browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce')
        try:
            await context.route('https://**/*',lambda r:r.abort())
            await context.add_init_script('window.qaDocumentId=Math.random()')
            page=await context.new_page()
            await page.route('**/?back-disclosures=1',lambda r:r.fulfill(content_type='text/html',body=body))
            await page.goto(self.url+'?back-disclosures=1')
            before=await page.evaluate('window.qaDocumentId')
            radar=page.locator('.coverage-radar:not(.signal-timeline)')
            guides_box=page.locator('.cinema-guides')
            await radar.locator('summary').click()
            await guides_box.locator('summary').click()
            link=guides_box.locator('h3 a').first
            target=await link.get_attribute('href')
            await page.route(target,lambda r:r.fulfill(content_type='text/html',body='<h1>Medio de origen</h1>'))
            await link.focus();await page.keyboard.press('Enter');await page.wait_for_url(target)
            await page.go_back()
            self.assertNotEqual(await page.evaluate('window.qaDocumentId'),before)
            self.assertTrue(await guides_box.evaluate('e=>e.open'))
            self.assertTrue(await link.is_visible())
            self.assertTrue(await radar.evaluate('e=>e.open'))
        finally:
            await context.close();await browser.close()

    async def test_headlines_view_hides_the_lead_photo_without_reserving_a_column(self):
        await self.dense_reading_fixture(with_images=True)
        await self.toggle_view_options()
        await self.page.locator('#density-switch').select_option('headlines')
        await self.page.keyboard.press('Escape')
        self.assertFalse(await self.page.locator('.lead > .media').is_visible())
        title=await self.page.locator('.lead-title').bounding_box()
        lead=await self.page.locator('.lead').bounding_box()
        self.assertLess(title['x']-lead['x'],30)

    async def test_visual_qa_contrast_understands_modern_css_colors(self):
        from scripts.visual_qa import check_dark_card_legibility
        await self.page.locator('.lead .save-story').evaluate("e=>e.style.borderColor='color(srgb 0.470588 0.564706 0.529412)'")
        await check_dark_card_legibility(self.page,1440)

    async def test_compact_spacing_matches_highlights_at_each_width(self):
        for width in (320,768,1440):
            await self.page.set_viewport_size({'width':width,'height':900})
            grid=await self.page.locator('.section-grid').first.evaluate('e=>getComputedStyle(e).gap')
            rail=await self.page.locator('.pulse-followup').evaluate('e=>getComputedStyle(e).gap')
            self.assertEqual(grid,rail,width)

    async def test_visual_alignment_checks_layout_while_a_card_is_hovered(self):
        from scripts.visual_qa import check_shared_alignment
        await self.page.emulate_media(reduced_motion='no-preference')
        await self.page.locator('.rail-list>li').first.hover()
        await self.page.wait_for_timeout(380)
        await check_shared_alignment(self.page,1440)

    async def test_category_labels_and_radar_have_aa_contrast_in_both_themes(self):
        measure='''() => {
          const canvas=document.createElement('canvas');canvas.width=canvas.height=1;const ctx=canvas.getContext('2d');
          function rgba(css){ctx.clearRect(0,0,1,1);ctx.fillStyle=css;ctx.fillRect(0,0,1,1);return [...ctx.getImageData(0,0,1,1).data];}
          function bg(e){if(!e)return [255,255,255];const c=rgba(getComputedStyle(e).backgroundColor);if(c[3]===255)return c.slice(0,3);const b=bg(e.parentElement),a=c[3]/255;return c.slice(0,3).map((v,i)=>v*a+b[i]*(1-a));}
          function lum(c){return c.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);}
          return [...document.querySelectorAll('.section-head .section-num,.section-head .section-count,.section-grid .kicker,.radar-head>span,.coverage-radar>p')].filter(e=>e.getClientRects().length).map(e=>{
            const a=lum(rgba(getComputedStyle(e).color)),b=lum(bg(e));return {text:e.textContent.trim(),ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
          });
        }'''
        for theme in ('light','dark'):
            await self.page.evaluate('(value)=>{const e=document.querySelector("#theme-select");e.value=value;e.dispatchEvent(new Event("change",{bubbles:true}));}',theme)
            ratios=await self.page.evaluate(measure)
            self.assertTrue(ratios)
            self.assertEqual([r for r in ratios if r['ratio']<4.5],[],theme)

    async def test_cinema_guides_stay_complementary_after_sort_and_source_filters(self):
        from datetime import datetime, timezone
        import tempfile
        import fetch_noticias as news
        from scripts.premiere_catalog import load_catalog
        now=datetime(2026,10,31,12,tzinfo=timezone.utc)
        articles=[{'title':f"'Horizonte {i}': la serie de Netflix ya tiene fecha de estreno",
                   'source':'Espinof','source_url':'https://www.espinof.com',
                   'link':f'https://www.espinof.com/qa/estreno-{i}','published':'2026-10-30T11:00:00Z'} for i in range(2)]
        guides=[{'title':'Estrenos Netflix del 26 al 30 de octubre de 2026',
                 'source':'Cine PREMIERE','source_url':'https://cinepremiere.com.mx',
                 'link':'https://cinepremiere.com.mx/qa/guia','published':'2026-10-31T11:00:00Z'}]
        with tempfile.TemporaryDirectory() as folder:
            news.build_site([],now,folder,premiere_items=load_catalog(),premiere_news=articles,release_guides=guides)
            body=Path(folder,'index.html').read_text()
        await self.page.route('**/?cinema-groups=1',lambda route:route.fulfill(content_type='text/html',body=body))
        await self.page.goto(self.url+'?cinema-groups=1')
        details=self.page.locator('.cinema-guides')
        self.assertFalse(await details.evaluate('e=>e.open'))
        primary=self.page.locator('#noticias-cine-streaming')
        self.assertEqual(await primary.locator('[data-content-kind="guide"]').count(),0)
        await self.toggle_view_options()
        for order in ('recent','relevance'):
            await self.page.locator('#source-sort').select_option(order)
            kinds=await primary.locator('.feature,.compact-list>li').evaluate_all('es=>es.map(e=>e.dataset.contentKind)')
            self.assertEqual(kinds,['premiere']*4+['premiere-news']*2)
        await self.page.locator('#source-preference').select_option('Cine PREMIERE')
        self.assertTrue(await details.evaluate('e=>e.open'))
        await self.page.keyboard.press('Escape')
        self.assertTrue(await details.locator('h3 a').is_visible())
        self.assertEqual(await self.page.locator('[data-news-count]').get_attribute('data-news-count'),'0')
        await self.toggle_view_options()
        await self.page.locator('#source-preference').select_option('')
        await self.page.keyboard.press('Escape')
        await details.evaluate('e=>e.open=false')
        await self.page.evaluate("location.hash='estrenos-semana'")
        await self.page.wait_for_timeout(80)
        self.assertTrue(await self.page.locator('#estrenos-semana').is_visible())

    async def test_reading_hierarchy_and_control_labels(self):
        self.assertTrue(await self.page.locator('#search-toggle .control-label').is_visible())
        self.assertTrue(await self.page.locator('#view-options-toggle .control-label').is_visible())
        desktop_gap = await self.page.locator('.section').first.evaluate('el => parseFloat(getComputedStyle(el).marginTop)')
        self.assertLessEqual(desktop_gap, 48)
        await self.page.set_viewport_size({"width": 390, "height": 844})
        self.assertFalse(await self.page.locator('#search-toggle .control-label').is_visible())
        lead_size = await self.page.locator('.lead-title').evaluate('el => parseFloat(getComputedStyle(el).fontSize)')
        self.assertLessEqual(lead_size, 34)
        await self.page.locator('#search-toggle').click()
        self.assertTrue(await self.page.locator('#search-input').is_visible())

    async def test_header_clock_uses_the_device_timezone(self):
        from datetime import datetime, timezone
        context = await self.browser.new_context(timezone_id='America/Santiago')
        try:
            await context.route('https://**/*', lambda route: route.abort())
            page = await context.new_page()
            await page.clock.install(time=datetime(2026, 10, 27, 18, 6, tzinfo=timezone.utc))
            await page.goto(self.url)
            clock = page.locator('#site-clock')
            self.assertEqual(await clock.count(), 1)
            self.assertEqual(await clock.inner_text(), '15:06')
            self.assertIn('America/Santiago', await clock.get_attribute('title'))
            self.assertFalse(await page.locator('#updated-at').is_visible())
            self.assertNotIn('Actualizado', await page.locator('.header-status').inner_text())
            await page.clock.fast_forward(60000)
            self.assertEqual(await clock.inner_text(), '15:07')
        finally:
            await context.close()

    async def test_refresh_bar_reports_estimate_and_pending_publication(self):
        from datetime import datetime, timedelta
        self.assertTrue(await self.page.locator('#refresh-progress').count())
        stamp = await self.page.locator('#updated-at').get_attribute('datetime')
        edition = datetime.fromisoformat(stamp)
        scheduled = edition.replace(minute=7, second=0, microsecond=0)
        if scheduled <= edition:
            scheduled += timedelta(hours=1)
        await self.page.clock.install(time=scheduled - timedelta(minutes=15))
        await self.page.reload()
        progress = self.page.locator('#refresh-progress')
        self.assertIn('15 min', await self.page.locator('#refresh-help').text_content())
        self.assertIn('prevista', await progress.get_attribute('aria-valuetext'))
        await progress.focus()
        await self.page.clock.fast_forward(16 * 60000)
        self.assertIn('pendiente', await self.page.locator('#refresh-help').text_content())
        self.assertEqual(await progress.get_attribute('aria-valuenow'), '0')

    async def test_initial_bar_has_no_loading_animation(self):
        fill = self.page.locator('#refresh-fill')
        self.assertEqual(await fill.evaluate('el => getComputedStyle(el).transitionDuration'), '0s')

    async def test_header_groups_remain_in_one_row_and_mobile_tools_are_reachable(self):
        for width in (320, 375, 390, 768, 1024, 1440, 2560):
            await self.page.set_viewport_size({'width': width, 'height': 900})
            boxes = [await self.page.locator(s).bounding_box() for s in
                     ('.brand-link','#theme-toggle','#search-toggle','#site-clock','.edition-count','#refresh-now')]
            centers = [b['y'] + b['height'] / 2 for b in boxes]
            self.assertLessEqual(max(centers) - min(centers), 4, (width, centers))
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'), width)
            if width < 1024:
                self.assertFalse(await self.page.locator('#view-options-toggle').is_visible())
                await self.page.locator('#menu-toggle').click()
                self.assertTrue(await self.page.locator('#nav-tools #view-options-toggle').is_visible())
                self.assertTrue(await self.page.locator('#nav-tools #library-toggle').is_visible())
                await self.page.locator('#menu-toggle').click()

    async def test_cards_lift_smoothly_and_respect_reduced_motion(self):
        await self.page.emulate_media(reduced_motion='no-preference')
        card = self.page.locator('.section-grid .feature').first
        await card.scroll_into_view_if_needed()
        original = await card.evaluate('el => ({top:el.offsetTop,height:el.offsetHeight})')
        await card.hover()
        await self.page.wait_for_function("getComputedStyle(document.querySelector('.section-grid .feature')).transform !== 'none'")
        moved = await card.evaluate('el => ({top:el.offsetTop,height:el.offsetHeight})')
        self.assertEqual(original, moved)
        await self.page.emulate_media(reduced_motion='reduce')
        self.assertEqual(await card.evaluate('el => getComputedStyle(el).transform'), 'none')

    async def test_resizing_with_view_settings_open_keeps_keyboard_focus_visible(self):
        await self.page.set_viewport_size({'width': 900, 'height': 900})
        await self.toggle_view_options()
        await self.page.locator('#text-size').focus()
        await self.page.set_viewport_size({'width': 1200, 'height': 900})
        await self.page.wait_for_function("document.querySelector('#view-options-toggle').closest('#header-actions')")
        self.assertFalse(await self.page.locator('#view-options-panel').is_visible())
        self.assertEqual(await self.page.evaluate('document.activeElement.id'), 'view-options-toggle')
        await self.toggle_view_options()
        await self.page.locator('#text-size').focus()
        await self.page.set_viewport_size({'width': 900, 'height': 900})
        await self.page.wait_for_function("document.querySelector('#view-options-toggle').closest('#nav-tools')")
        self.assertEqual(await self.page.evaluate('document.activeElement.id'), 'menu-toggle')

    async def test_related_media_open_with_their_own_dates_without_extra_cards(self):
        import sys
        import tempfile
        from datetime import datetime, timezone
        sys.path.insert(0, str(ROOT))
        import fetch_noticias as news
        now = datetime(2026, 10, 28, 13, tzinfo=timezone.utc)
        story = {'category': 'internacional', 'title': 'Cobertura internacional de prueba',
                 'sources': ['BioBioChile'], 'source_url': 'https://www.biobiochile.cl',
                 'link': 'https://www.biobiochile.cl/nota', 'published': now.isoformat(),
                 'related_coverages': [
                     {'source': 'CNN Chile', 'source_url': 'https://www.cnnchile.com',
                      'title': 'Titular original de CNN Chile',
                      'link': 'https://news.google.com/rss/articles/testCNN',
                      'published': '2026-10-28T10:55:00Z'},
                     {'source': 'Teletrece', 'source_url': 'https://www.t13.cl',
                      'title': 'Titular original de Teletrece',
                      'link': 'https://news.google.com/rss/articles/testT13',
                      'published': '2026-10-28T11:05:00Z'}]}
        with tempfile.TemporaryDirectory() as folder:
            news.build_site([story], now, folder)
            body = Path(folder, 'index.html').read_text()
        await self.page.route('**/?related-fixture=1', lambda route: route.fulfill(
            status=200, content_type='text/html', body=body))
        for width in (390, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 900})
            await self.page.goto(self.url + '?related-fixture=1')
            self.assertEqual(await self.page.locator('.edition-count').get_attribute('data-news-count'), '1')
            trigger = self.page.locator('[data-coverage-trigger]')
            await trigger.click()
            dialog = self.page.locator('.coverage-dialog')
            self.assertTrue(await dialog.is_visible())
            self.assertIn('CNN Chile', await dialog.inner_text())
            self.assertIn('Teletrece', await dialog.inner_text())
            row = dialog.locator('li').filter(has_text='Titular original de CNN Chile')
            self.assertEqual(await row.locator('time').get_attribute('datetime'), '2026-10-28T10:55:00Z')
            self.assertIsNone(await row.locator('a').get_attribute('target'))
            self.assertFalse(await dialog.evaluate('el=>el.scrollWidth > el.clientWidth + 2'))
            bounds = await dialog.bounding_box()
            # Dialog padding is inside the modal, not part of the backdrop.
            await self.page.mouse.click(bounds['x'] + 8, bounds['y'] + 8)
            self.assertTrue(await dialog.is_visible())
            # A pointer gesture beginning inside must not light-dismiss the modal.
            await self.page.mouse.move(bounds['x'] + 8, bounds['y'] + 8)
            await self.page.mouse.down()
            await self.page.mouse.move(2, 2)
            await self.page.mouse.up()
            self.assertTrue(await dialog.is_visible())
            await self.page.mouse.click(2, 2)
            await dialog.wait_for(state='hidden')
            await self.page.wait_for_function("document.activeElement.hasAttribute('data-coverage-trigger')")
            await trigger.click()
            await self.page.keyboard.press('Escape')
            self.assertFalse(await dialog.is_visible())
            self.assertTrue(await trigger.evaluate('el=>document.activeElement === el'))

    async def test_refresh_same_edition_preserves_reading_position(self):
        button = self.page.locator('#refresh-now')
        self.assertEqual(await button.count(), 1)
        body = json.dumps({'updated': await self.page.locator('#updated-at').get_attribute('datetime')})
        requests = []
        async def current_edition(route):
            requests.append((route.request.method, route.request.url))
            await route.fulfill(content_type='application/json', body=body)
        await self.page.route('**/edition.json?edition_check=*', current_edition)
        await self.page.evaluate('window.scrollTo(0, 400)')
        before = await self.page.evaluate('scrollY')
        box = await button.bounding_box()
        await self.page.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        await self.page.wait_for_function("document.querySelector('#refresh-status').textContent.includes('No hay una edición')")
        self.assertEqual(await self.page.evaluate('scrollY'), before)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][0], 'GET')
        self.assertTrue(requests[0][1].startswith(self.url))
        self.assertTrue(await button.is_enabled())
        self.assertEqual(await button.get_attribute('aria-busy'), 'false')

    async def test_refresh_loads_new_edition_and_keeps_search_context(self):
        from datetime import datetime, timedelta
        self.assertEqual(await self.page.locator('#refresh-now').count(), 1)
        previous = await self.page.locator('#updated-at').get_attribute('datetime')
        newer = (datetime.fromisoformat(previous) + timedelta(minutes=1)).isoformat()
        body = (ROOT / 'public/index.html').read_text().replace(previous, newer)
        await self.page.route('**/edition.json?edition_check=*', lambda route: route.fulfill(content_type='application/json', body=json.dumps({'updated': newer})))
        await self.page.route(self.url + '?edition=*', lambda route: route.fulfill(content_type='text/html', body=body))
        await self.page.locator('#search-toggle').click()
        await self.page.locator('#search-input').fill('Brasil')
        history_length = await self.page.evaluate('history.length')
        await self.page.locator('#refresh-now').click()
        await self.page.wait_for_function('stamp => document.querySelector("#updated-at").dateTime === stamp', arg=newer)
        self.assertEqual(await self.page.locator('#search-input').input_value(), 'Brasil')
        self.assertTrue(await self.page.locator('#search-panel').is_visible())
        self.assertEqual(await self.page.evaluate('history.length'), history_length)

    async def test_refresh_failure_keeps_news_available_and_allows_retry(self):
        button = self.page.locator('#refresh-now')
        self.assertEqual(await button.count(), 1)
        stamp = await self.page.locator('#updated-at').get_attribute('datetime')
        responses = [(503, 'Servicio no disponible'), (200, json.dumps({'updated': 'fecha inválida'})),
                     (200, json.dumps({'updated': stamp}))]
        async def respond(route):
            status, body = responses.pop(0)
            await route.fulfill(status=status, content_type='application/json', body=body)
        await self.page.route('**/edition.json?edition_check=*', respond)
        for _ in range(2):
            await button.click()
            await self.page.wait_for_function("document.querySelector('#refresh-status').textContent.includes('No se pudo comprobar')")
            self.assertTrue(await self.page.locator('.lead-title').is_visible())
            self.assertTrue(await button.is_enabled())
        await button.click()
        await self.page.wait_for_function("document.querySelector('#refresh-status').textContent.includes('No hay una edición')")

    async def test_refresh_timeout_releases_the_button(self):
        button = self.page.locator('#refresh-now')
        self.assertEqual(await button.count(), 1)
        await self.page.clock.install()
        pending = []
        await self.page.route('**/edition.json?edition_check=*', lambda route: pending.append(route))
        await button.click()
        await self.page.wait_for_function("document.querySelector('#refresh-now').getAttribute('aria-busy') === 'true'")
        await self.page.clock.fast_forward(12000)
        await self.page.wait_for_function("document.querySelector('#refresh-now').getAttribute('aria-busy') === 'false'")
        self.assertIn('No se pudo comprobar', await self.page.locator('#refresh-status').inner_text())
        self.assertTrue(await button.is_enabled())

    async def test_refresh_help_is_visible_on_hover_focus_and_touch(self):
        progress = self.page.locator('#refresh-progress')
        help_text = self.page.locator('#refresh-help')
        self.assertEqual(await help_text.count(), 1)
        await progress.hover()
        self.assertTrue(await help_text.is_visible())
        await help_text.hover()
        self.assertTrue(await help_text.is_visible())
        await self.page.keyboard.press('Escape')
        self.assertFalse(await help_text.is_visible())
        for width in (320, 390, 768, 1024, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 900})
            await self.page.locator('.brand-link').focus()
            await progress.focus()
            self.assertTrue(await help_text.is_visible(), width)
            bounds = await help_text.bounding_box()
            self.assertGreaterEqual(bounds['x'], 0, width)
            self.assertLessEqual(bounds['x'] + bounds['width'], width, width)
            await self.page.keyboard.press('Escape')
            self.assertFalse(await help_text.is_visible())
        context = await self.browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
        try:
            await context.route('https://**/*', lambda route: route.abort())
            page = await context.new_page()
            await page.goto(self.url)
            await page.locator('#refresh-progress').tap()
            self.assertTrue(await page.locator('#refresh-help').is_visible())
            await page.touchscreen.tap(10, 400)
            self.assertFalse(await page.locator('#refresh-help').is_visible())
        finally:
            await context.close()

    async def test_view_selector_shows_current_mode_and_preserves_choice(self):
        await self.toggle_view_options()
        selector = self.page.get_by_label('Vista', exact=True)
        self.assertEqual(await selector.evaluate('el => el.tagName'), 'SELECT')
        self.assertEqual(await selector.input_value(), 'compact')
        self.assertEqual(await selector.locator('option:checked').inner_text(), 'Compacta')
        for mode, css_class in (('compact', 'is-compact'), ('headlines', 'is-headlines'), ('editorial', '')):
            await selector.select_option(mode)
            self.assertEqual(await self.page.locator('#contenido').evaluate("el => [...el.classList].filter(c => c === 'is-compact' || c === 'is-headlines').join(' ')"), css_class)
            await self.page.reload()
            await self.toggle_view_options()
            self.assertEqual(await selector.input_value(), mode)
        await self.page.locator('#text-size').select_option('large')
        await selector.select_option('compact')
        self.assertEqual(await self.page.locator('#text-size').input_value(), 'large')

    async def test_history_can_be_opened_with_keyboard_without_javascript(self):
        from scripts.editorial_signals import render_signals
        published = '2026-10-26T10:16:00+00:00'
        timeline = render_signals([], [[{'title': 'Publicación de prueba',
            'link': 'https://example.org/historia', 'published': published}]])
        body = (ROOT / 'public/index.html').read_text().replace('</main>', timeline.replace('timeline-title-0', 'qa-timeline') + '</main>')
        context = await self.browser.new_context(java_script_enabled=False)
        try:
            await context.route('https://**/*', lambda route: route.abort())
            await context.route('**/?timeline-qa=1', lambda route: route.fulfill(content_type='text/html', body=body))
            page = await context.new_page()
            await page.goto(self.url + '?timeline-qa=1')
            history = page.locator('details[aria-labelledby="qa-timeline"]')
            self.assertFalse(await history.locator('a').is_visible())
            await history.locator('summary').focus()
            await page.keyboard.press('Enter')
            self.assertTrue(await history.locator('a').is_visible())
            self.assertEqual(await history.locator('time').get_attribute('datetime'), published)
            self.assertEqual(await history.locator('time').inner_text(), '26 oct 2026, 07:16')
        finally:
            await context.close()

    async def test_card_actions_leave_category_clear_and_have_separate_touch_targets(self):
        for width in (320, 390, 768, 1024, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 900})
            cards = self.page.locator('.lead,.rail-list li,.section-grid .feature,.section-grid .compact-list li').filter(has=self.page.locator('.save-story'))
            for card in await cards.all():
                if not await card.is_visible():
                    continue
                self.assertEqual(await card.locator('.kicker .card-actions').count(), 0, width)
                footer = card.locator('.card-footer')
                self.assertEqual(await footer.locator('.meta').count(), 1)
                buttons = await footer.locator('.save-story,.share-story').all()
                boxes = [await b.bounding_box() for b in buttons]
                for box in boxes:
                    self.assertGreaterEqual(box['width'], 44, width)
                    self.assertGreaterEqual(box['height'], 44, width)
                self.assertLessEqual(boxes[0]['x'] + boxes[0]['width'], boxes[1]['x'], width)

    async def test_section_photos_keep_landscape_ratio_with_long_headlines(self):
        await self.page.route('https://images.example/*.png', lambda route: route.fulfill(
            content_type='image/png', body=(ROOT / 'static' / 'icon-192.png').read_bytes()))
        await self.load_latam_lead_fixture('<meta property="og:image" content="https://images.example/{publisher}.png">')
        for width in (320, 390, 768, 1024, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 900})
            card = self.page.locator('.section-grid .feature').first
            await card.locator('h3 a').evaluate("el => el.textContent = 'Un titular excepcionalmente largo sobre ciencia, salud y tecnología que conserva todo su texto sin alargar ni deformar la fotografía de la noticia'")
            image = await card.locator('.media').bounding_box()
            self.assertAlmostEqual(image['width'] / image['height'], 4 / 3, delta=.03, msg=str(width))
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'), width)

    async def test_latam_visuals_are_visible_and_respect_reader_density(self):
        await self.load_latam_lead_fixture(coverage_countries=['AR', 'BR', 'CO', 'MX'])
        await self.page.locator('#contenido').evaluate("el=>el.classList.remove('is-compact','is-headlines')")
        figures = self.page.locator('.cat-latinoamerica .section-grid .media--region')
        self.assertGreater(await figures.count(), 0)
        for width in (320, 390, 768, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 1000})
            self.assertTrue(await figures.first.is_visible(), width)
            self.assertTrue(await figures.first.locator('.region-label').is_visible(), width)
            fallback = self.page.locator('.section-grid .media--region:visible').first
            box = await fallback.bounding_box()
            for part in ('.source-mark', '.region-label'):
                child = await fallback.locator(part).bounding_box()
                self.assertGreaterEqual(child['y'], box['y'], (width, part))
                self.assertLessEqual(child['y'] + child['height'], box['y'] + box['height'], (width, part))
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'), width)
        # Las miniaturas también deben poder ocultarse al elegir una vista densa.
        await self.page.locator('#contenido').evaluate("el => el.classList.add('is-compact')")
        self.assertFalse(await figures.first.is_visible())
        await self.page.locator('#contenido').evaluate("el => {el.classList.remove('is-compact'); el.classList.add('is-headlines')}")
        self.assertFalse(await figures.first.is_visible())

    async def load_latam_lead_fixture(self, publisher_html=None, coverage_countries=None):
        import sys, tempfile
        from datetime import datetime, timezone
        sys.path.insert(0, str(ROOT))
        import fetch_noticias as news
        now = datetime(2026, 10, 26, 2, tzinfo=timezone.utc)
        stories = [{"category": "latinoamerica", "title": f"Brasil y México cooperan {i}",
                    "link": f"https://medio{i}.example/nota", "source_url": f"https://medio{i}.example",
                    "sources": [f"Medio {i}"], "image": "", "summary": "", "metadata_only": True,
                    "coverage_countries": coverage_countries or ["BR", "MX"], "published": now.isoformat()}
                   for i in range(12)]
        if publisher_html:
            from unittest.mock import patch
            from urllib.parse import urlsplit
            from scripts.article_images import enrich_visible_images, image_from_html
            for story in stories:
                story['metadata_only'] = False
            with patch('scripts.article_images.permitted_url', return_value=True):
                enrich_visible_images(stories, news.select(stories, now), now,
                                      fetch_image=lambda url: image_from_html(
                                          publisher_html.replace('{publisher}', urlsplit(url).hostname), url))
            self.assertTrue(all(story['image'] for story in stories))
        with tempfile.TemporaryDirectory() as folder:
            if publisher_html:
                history = Path(folder, 'history.json')
                news.save_history(history, stories, now)
                stories = news.load_history(history)
            news.build_site(stories, now, folder)
            body = Path(folder, 'index.html').read_text()
        await self.page.route('**/?latam-visual=1', lambda route: route.fulfill(status=200, content_type='text/html', body=body))
        await self.page.goto(self.url + '?latam-visual=1')

    async def test_latam_photos_survive_enrichment_history_and_load_as_images(self):
        # Recurso controlado de prueba, nunca se publica como foto de una noticia.
        await self.page.route('https://images.example/*.png', lambda route: route.fulfill(
            content_type='image/png', body=(ROOT / 'static' / 'icon-192.png').read_bytes()))
        await self.load_latam_lead_fixture('<meta property="og:image" content="https://images.example/{publisher}.png">')
        for width in (390, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 1000})
            image = self.page.locator('.section-grid .media > img').first
            await image.scroll_into_view_if_needed()
            await self.page.wait_for_function("[...document.querySelectorAll('.section-grid .media > img')].some(img=>img.complete&&img.naturalWidth>0)")
            self.assertGreater(await image.evaluate('img=>img.naturalWidth'), 0)
            self.assertEqual(await self.page.locator('.media--region').count(), 0)

    async def test_latam_lead_respects_dense_views(self):
        await self.load_latam_lead_fixture()
        figure = self.page.locator('.lead .media--region')
        self.assertFalse(await figure.is_visible())
        self.assertTrue(await self.page.locator('.lead .source-name').is_visible())
        for density in ('is-compact', 'is-headlines'):
            await self.page.locator('#contenido').evaluate('(el, density) => el.className=density', density)
            self.assertFalse(await figure.is_visible(), density)

    async def test_latam_rail_countries_and_mark_fit_inside_thumbnail(self):
        await self.load_latam_lead_fixture()
        await self.page.locator('#contenido').evaluate("el=>el.classList.remove('is-compact','is-headlines')")
        for width in (320, 390, 768, 1024, 1440):
            await self.page.set_viewport_size({'width': width, 'height': 1000})
            figure = self.page.locator('.rail-item .media--region').first
            bounds = await figure.bounding_box()
            for selector in ('.source-mark', '.region-label'):
                box = await figure.locator(selector).bounding_box()
                self.assertGreaterEqual(box['y'], bounds['y'], (width, selector))
                self.assertLessEqual(box['y'] + box['height'], bounds['y'] + bounds['height'], (width, selector))
    async def prime_previous_edition(self):
        await self.page.evaluate("""() => {
          const edition = Date.parse(document.querySelector('#updated-at').dateTime);
          localStorage.setItem('noticias:last-edition:v1:' + location.pathname, String(edition - 25 * 3600000));
        }""")
        await self.page.reload()

    async def test_visit_updates_are_quiet_first_time_and_not_repeated_on_reload(self):
        self.assertFalse(await self.page.locator('#visit-updates').is_visible())
        await self.prime_previous_edition()
        button = self.page.locator('#visit-updates')
        self.assertTrue(await button.is_visible())
        self.assertGreater(await self.page.locator('.new-story-label').count(), 0)
        await button.click()
        self.assertTrue(await self.page.evaluate("document.activeElement.matches('a[data-first-seen]')"))
        await self.page.reload()
        self.assertFalse(await button.is_visible())
        self.assertEqual(await self.page.locator('.new-story-label').count(), 0)

    async def test_visit_updates_respect_filters_and_reset_preserves_order(self):
        await self.prime_previous_edition()
        total = await self.page.locator('#visit-updates').text_content()
        await self.toggle_view_options()
        await self.page.locator('#source-sort').select_option('recent')
        category = self.page.locator('#category-preference')
        await category.select_option(index=1)
        self.assertTrue(await self.page.locator('#preferences-reset').is_visible())
        expected = await self.page.evaluate("""() => [...document.querySelectorAll('.new-story-label')]
            .filter(el => !el.closest('[data-source-hidden],[data-filtered],[hidden]')).length""")
        self.assertEqual(await self.page.locator('#visit-updates').is_visible(), expected > 0)
        if expected:
            self.assertTrue((await self.page.locator('#visit-updates').text_content()).startswith(str(expected) + ' '))
        await self.page.locator('#preferences-reset').click()
        self.assertEqual(await category.input_value(), '')
        self.assertEqual(await self.page.locator('#source-sort').input_value(), 'recent')
        self.assertEqual(await self.page.locator('#visit-updates').text_content(), total)
        await self.toggle_view_options()
        for width in (320, 390, 768, 1024, 1440, 1920, 2560):
            await self.page.set_viewport_size({'width': width, 'height': 1000})
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'), width)
        await self.page.set_viewport_size({'width': 390, 'height': 1000})
        await self.page.screenshot(path='/tmp/news-discovery-return-390.png')
        await self.page.set_viewport_size({'width': 1440, 'height': 1000})
        await self.page.screenshot(path='/tmp/news-discovery-return-1440.png')

    async def test_visit_updates_ignore_corrupt_and_newer_watermarks(self):
        for value in ('broken', '-1', 'Infinity', '99999999999999'):
            await self.page.evaluate("v => localStorage.setItem('noticias:last-edition:v1:' + location.pathname, v)", value)
            await self.page.reload()
            self.assertFalse(await self.page.locator('#visit-updates').is_visible(), value)
        await self.page.evaluate("""() => {
          const newer = Date.parse(document.querySelector('#updated-at').dateTime) + 60000;
          localStorage.setItem('noticias:last-edition:v1:' + location.pathname, String(newer));
        }""")
        before = await self.page.evaluate("localStorage.getItem('noticias:last-edition:v1:' + location.pathname)")
        await self.page.reload()
        self.assertFalse(await self.page.locator('#visit-updates').is_visible())
        self.assertEqual(await self.page.evaluate("localStorage.getItem('noticias:last-edition:v1:' + location.pathname)"), before)

    async def test_article_back_navigation_preserves_scroll_and_preferences(self):
        await self.toggle_view_options()
        await self.page.locator('#text-size').select_option('large')
        await self.toggle_view_options()
        link = self.page.locator('.section-grid h3 a').first
        await link.scroll_into_view_if_needed()
        before = await self.page.evaluate('scrollY')
        destination = await link.get_attribute('href')
        await self.page.route(destination, lambda route: route.fulfill(status=200, content_type='text/html', body='<h1>Artículo original</h1>'))
        await link.click()
        await self.page.wait_for_url(destination)
        self.assertEqual(len(self.context.pages), 1)
        await self.page.go_back()
        self.assertEqual(await self.page.locator('#text-size').input_value(), 'large')
        await self.page.wait_for_function('Math.abs(scrollY - ' + str(before) + ') < 40')

    async def test_back_restores_expanded_news_and_position(self):
        more = self.page.locator('[data-show-more]:visible').first
        grid = self.page.locator('#' + await more.get_attribute('aria-controls'))
        link = grid.locator('[data-extra] h3 a').first
        destination = await link.get_attribute('href')
        link = grid.locator('h3 a[href=' + json.dumps(destination) + ']').first
        await more.click()
        await link.scroll_into_view_if_needed()
        before = await self.page.evaluate('scrollY')
        await self.page.route(destination, lambda route: route.fulfill(status=200, content_type='text/html', body='<h1>Artículo original</h1>'))
        await link.click()
        await self.page.wait_for_url(destination)
        await self.page.go_back()
        self.assertTrue(await link.is_visible())
        await self.page.wait_for_function('Math.abs(scrollY - ' + str(before) + ') < 40')

    async def test_back_restores_search_and_results(self):
        await self.page.locator('#search-toggle').click()
        await self.page.locator('#search-category').select_option('cultura')
        before = await self.page.locator('#search-results li').count()
        self.assertGreater(before, 0)
        link = self.page.locator('#search-results a').first
        destination = await link.get_attribute('href')
        await self.page.route(destination, lambda route: route.fulfill(status=200, content_type='text/html', body='<h1>Artículo original</h1>'))
        await link.click()
        await self.page.wait_for_url(destination)
        await self.page.go_back()
        self.assertTrue(await self.page.locator('#search-panel').is_visible())
        self.assertEqual(await self.page.locator('#search-category').input_value(), 'cultura')
        self.assertEqual(await self.page.locator('#search-results li').count(), before)

    async def test_mobile_theme_control_is_visible_and_works(self):
        for width in (320, 360, 375, 390, 479):
            await self.page.set_viewport_size({'width': width, 'height': 844})
            toggle = self.page.locator('#theme-toggle')
            self.assertTrue(await toggle.is_visible(), width)
            self.assertTrue(await toggle.evaluate('el => {const r=el.getBoundingClientRect(); return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));}'), width)
            self.assertLessEqual((await self.page.locator('.site-header').bounding_box())['height'], 80)
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'), width)
        await self.page.locator('#theme-toggle').click()
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'dark')
        await self.page.locator('#theme-toggle').click()
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')

    async def test_menu_covers_all_published_categories_and_real_targets(self):
        missing = await self.page.evaluate("""() => {
          const categories = new Set([...document.querySelectorAll('main h2 a[data-key],main h3 a[data-key]')].map(a=>a.dataset.key));
          const parents={'salud-ciencia':'tecnologia','medioambiente':'tecnologia','politica':'nacional','regiones':'nacional'};
          return [...categories].filter(key=>!document.querySelector('#site-nav a[href="#cat-'+(parents[key]||key)+'"]'));
        }""")
        self.assertEqual(missing, [])
        self.assertTrue(await self.page.evaluate("""() => [...document.querySelectorAll('#site-nav a')]
          .every(a=>!a.hash||document.getElementById(a.hash.slice(1)))"""))
        self.assertEqual(await self.page.locator('#site-nav a[href="#cat-medioambiente"]').count(), 0)
        self.assertEqual(await self.page.locator('#site-nav a[href="#cat-nacional"]').inner_text(), 'Chile')
        self.assertEqual(await self.page.locator('#site-nav a[href="#cat-salud-ciencia"]').count(), 0)
        self.assertEqual(await self.page.locator('#site-nav a[href="#cat-tecnologia"]').inner_text(), 'Ciencia y tecnología')

    async def test_grouped_menu_topics_reveal_and_highlight_their_news(self):
        for width in (1440, 390):
            await self.page.set_viewport_size({'width': width, 'height': 1000})
            await self.page.reload()
            for category in ('nacional', 'tecnologia'):
                if width < 1024:
                    await self.page.locator('#menu-toggle').click()
                link = self.page.locator('#site-nav a[href="#cat-' + category + '"]')
                await link.click()
                target = self.page.locator('#cat-' + category)
                self.assertTrue(await target.is_visible(), (width, category))
                self.assertTrue(await target.locator('a[data-key="' + category + '"]').count())
                await self.page.wait_for_function("document.querySelector('#site-nav a[href=\"#cat-" + category + "\"]').getAttribute('aria-current') === 'location'")
                if width < 1024:
                    self.assertFalse(await self.page.locator('#site-nav').is_visible())
        await self.page.set_viewport_size({'width': 1440, 'height': 1000})
        await self.toggle_view_options()
        await self.page.locator('#category-preference').select_option('cultura')
        await self.toggle_view_options()
        await self.page.locator('#site-nav a[href="#cat-tecnologia"]').click()
        await self.page.locator('#cat-tecnologia [data-topic-filter="medioambiente"]').click()
        self.assertTrue(await self.page.locator('#cat-medioambiente').is_visible())
        self.assertEqual(await self.page.locator('#category-preference').input_value(), '')
        await self.toggle_view_options()
        await self.page.locator('#category-preference').select_option('cultura')
        await self.toggle_view_options()
        await self.page.locator('#site-nav a[href="#cat-nacional"]').click()
        self.assertTrue(await self.page.locator('#cat-nacional .feature').is_visible())
        self.assertEqual(await self.page.locator('#category-preference').input_value(), '')

    async def test_grouped_category_hash_works_on_direct_load_and_reload(self):
        # Salud conserva su ancla (enlaces ya compartidos) aunque no tenga entrada en el menú.
        for category in ('tecnologia', 'salud-ciencia'):
            if not await self.page.locator('#cat-' + category).count():
                continue  # Una edición real puede no publicar este tema; el caso Salud se prueba con fixture propio.
            await self.page.goto(self.url + '?category-entry=1#cat-' + category)
            target = self.page.locator('#cat-' + category)
            await target.wait_for(state='visible', timeout=2000)
            await self.page.wait_for_function("document.querySelector('#cat-" + category + "').getBoundingClientRect().top > 0 && document.querySelector('#cat-" + category + "').getBoundingClientRect().top < 180")
            await self.page.reload()
            self.assertTrue(await target.is_visible())

    async def test_back_to_topic_hash_preserves_later_category_filter(self):
        await self.page.goto(self.url+'#cat-medioambiente')
        await self.toggle_view_options()
        await self.page.locator('#category-preference').select_option('cultura')
        await self.toggle_view_options()
        hidden = await self.page.locator('[data-source-hidden]').count()
        link = self.page.locator('.section-grid h3 a[data-key="cultura"]').first
        destination = await link.get_attribute('href')
        await self.page.route(destination, lambda route: route.fulfill(status=200, content_type='text/html', body='<h1>Noticia</h1>'))
        await link.click()
        await self.page.wait_for_url(destination)
        await self.page.go_back()
        self.assertEqual(await self.page.locator('#category-preference').input_value(), 'cultura')
        self.assertEqual(await self.page.evaluate('JSON.parse(localStorage.getItem("noticias:category:v1"))'), 'cultura')
        self.assertEqual(await self.page.locator('[data-source-hidden]').count(), hidden)

    async def test_sidebar_arrow_is_centered_on_desktop_and_mobile(self):
        for width in (320, 390, 768, 1440):
            await self.page.set_viewport_size({'width':width,'height':844})
            if width < 1024:
                await self.page.locator('#menu-toggle').click()
            bounds = await self.page.locator('#site-nav').bounding_box()
            edge = await self.page.locator('#sidebar-edge').bounding_box()
            self.assertAlmostEqual(edge['y'] + edge['height']/2, bounds['y'] + bounds['height']/2, delta=1, msg=width)
            if width < 1024:
                await self.page.locator('#menu-toggle').click()

    async def test_sidebar_colors_distinguish_active_section_from_hover(self):
        nav = self.page.locator('#site-nav')
        home = nav.locator('a[href="#portada"]')
        chile = nav.locator('a[href="#cat-nacional"]')
        edge = self.page.locator('#sidebar-edge')
        for theme, width, surface, active, hover, marker in (
            ('light', 1440, 'rgb(250, 249, 246)', 'rgb(233, 228, 218)', 'rgb(242, 239, 233)', 'rgb(180, 71, 56)'),
            ('dark', 390, 'rgb(28, 31, 35)', 'rgb(52, 58, 67)', 'rgb(40, 44, 48)', 'rgb(255, 144, 127)'),
        ):
            await self.page.set_viewport_size({'width': width, 'height': 900})
            await self.page.evaluate("theme => localStorage.setItem('noticias:theme:v1', theme)", theme)
            await self.page.reload()
            if width < 1024:
                await self.page.locator('#menu-toggle').click()
            await nav.wait_for(state='visible')
            await self.page.wait_for_function(
                'document.querySelector(\'#site-nav a[href="#portada"]\').getAttribute("aria-current") === "location"'
            )
            self.assertEqual(await nav.evaluate('el => getComputedStyle(el).backgroundColor'), surface)
            self.assertEqual(await edge.evaluate('el => getComputedStyle(el).backgroundColor'), surface)
            self.assertEqual(await home.evaluate('el => getComputedStyle(el).backgroundColor'), active)
            self.assertEqual(await home.evaluate('el => getComputedStyle(el).borderInlineStartColor'), marker)
            await chile.hover()
            self.assertEqual(await chile.evaluate('el => getComputedStyle(el).backgroundColor'), hover)
            self.assertEqual(await home.evaluate('el => getComputedStyle(el).backgroundColor'), active)
            self.assertIsNone(await chile.get_attribute('aria-current'))
            self.assertGreater(await chile.evaluate("el => parseFloat(getComputedStyle(el, '::before').width)"), 0)

    async def test_archive_preserves_manual_theme_and_has_no_mobile_overflow(self):
        await self.page.locator('#theme-toggle').click()
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'dark')
        await self.page.goto(self.url + 'archivo/index.html')
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'dark')
        toggle = self.page.locator('#theme-toggle')
        self.assertTrue(await toggle.is_visible())
        await toggle.click()
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')
        for width in (320,390,768,1440):
            await self.page.set_viewport_size({'width':width,'height':844})
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'), width)
            self.assertTrue(await toggle.is_visible())
        await self.page.screenshot(path='/tmp/news-pending-archive-light.png')
        await self.page.goto(self.url)
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')

    async def test_archive_section_filters_survive_navigation_and_announce_results(self):
        import tempfile
        from datetime import datetime, timezone
        import fetch_noticias as news
        now = datetime(2026, 10, 25, 15, tzinfo=timezone.utc)
        archive = [
            {"title": title, "category": category, "published": "2026-10-24T15:00:00Z",
             "sources": ["Medio de prueba"], "link": f"https://medio.example/{index}"}
            for index, (title, category) in enumerate([
                ("Titular nacional uno", "nacional"), ("Titular nacional dos", "nacional"),
                ("Titular deportivo", "deportes")])
        ]
        with tempfile.TemporaryDirectory() as folder:
            news.build_site([], now, folder, signals_archive=archive)
            files = {"": Path(folder, "index.html").read_text(),
                     "archivo/": Path(folder, "archivo", "index.html").read_text(),
                     "archivo/2026-10-24.html": Path(folder, "archivo", "2026-10-24.html").read_text()}
        def local_path(url):
            return url.removeprefix(self.url).split("?", 1)[0]
        async def archive_fixture(route):
            await route.fulfill(content_type="text/html", body=files[local_path(route.request.url)])
        await self.page.route(lambda url: url.startswith(self.url) and local_path(url) in files, archive_fixture)
        for width in (320, 1440):
            await self.page.set_viewport_size({"width": width, "height": 900})
            await self.page.goto(self.url)
            await self.page.locator('a[href="archivo/"]:visible').first.click()
            await self.page.get_by_role("link", name="Sábado 24 de octubre de 2026").click()
            section = self.page.locator("section[data-section]:visible")
            group = self.page.get_by_role("group", name="Filtrar por sección")
            sports = group.get_by_role("button", name="Deportes")
            total = group.get_by_role("button", name="Todas")
            national = group.locator('[data-section-filter="nacional"]')
            status = self.page.get_by_role('status')
            self.assertEqual(await section.count(), 2)
            await national.focus()
            await national.press("Enter")
            self.assertTrue(self.page.url.endswith("?seccion=nacional"))
            self.assertEqual(await national.get_attribute("aria-pressed"), "true")
            self.assertIn("2 titulares", await status.inner_text())
            await sports.click()
            await self.page.reload()
            self.assertTrue(self.page.url.endswith("?seccion=deportes"))
            self.assertEqual(await section.get_attribute("data-section"), "deportes")
            self.assertIn("1 titular", await status.inner_text())
            await section.get_by_role("link", name="Titular deportivo").focus()
            await self.page.go_back()
            self.assertEqual(await section.get_attribute("data-section"), "nacional")
            self.assertTrue(await national.evaluate("button => button === document.activeElement"))
            await self.page.go_forward()
            self.assertEqual(await section.get_attribute("data-section"), "deportes")
            await total.click()
            self.assertTrue(self.page.url.endswith("2026-10-24.html"))
            self.assertEqual(await section.count(), 2)
            self.assertIn("3 titulares", await status.inner_text())
            self.assertFalse(await self.page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"))
            await self.page.goto(self.url + "archivo/2026-10-24.html?seccion=inexistente&vista=compacta")
            self.assertEqual(await section.count(), 2)
            await sports.click()
            self.assertIn("vista=compacta", self.page.url)
            await self.page.get_by_role("link", name="Ver todos los días").click()
            self.assertTrue(self.page.url.endswith("archivo/"))

    async def test_legacy_health_url_reveals_grouped_news_without_extra_menu_entry(self):
        from datetime import datetime, timezone
        import tempfile
        import fetch_noticias as news
        now = datetime(2026,10,25,15,tzinfo=timezone.utc)
        stories = [{'title':f'Nota {category} {i}', 'category':category, 'sources':[f'Medio {i}'],
                    'link':f'https://editor{i}.example/{category}', 'published':now.isoformat(), 'image':'', 'summary':''}
                   for i,category in enumerate(['tecnologia']*12 + ['salud-ciencia']*4)]
        with tempfile.TemporaryDirectory() as folder:
            news.build_site(stories, now, folder)
            body = Path(folder,'index.html').read_text()
        await self.page.route('**/?legacy-health=1', lambda route: route.fulfill(status=200,content_type='text/html',body=body))
        await self.page.goto(self.url + '?legacy-health=1#cat-salud-ciencia')
        await self.page.locator('#cat-salud-ciencia').wait_for(state='visible', timeout=2000)
        self.assertEqual(await self.page.locator('#site-nav a[href="#cat-salud-ciencia"]').count(), 0)
        await self.page.wait_for_function("document.querySelector('#site-nav a[href=\"#cat-tecnologia\"]').getAttribute('aria-current') === 'location'")

    async def test_defaults_are_light_normal_recent_and_sections_have_no_rules(self):
        await self.page.emulate_media(color_scheme='dark')
        await self.page.reload()
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')
        self.assertEqual(await self.page.locator('#text-size').input_value(), 'normal')
        self.assertEqual(await self.page.locator('#source-sort').input_value(), 'recent')
        for selector, edge in (('.section-head','borderBottomWidth'),('.rail-title','borderTopWidth')):
            self.assertEqual(await self.page.locator(selector).first.evaluate('(el, edge) => getComputedStyle(el)[edge]', edge), '0px')

    async def test_recent_and_editorial_sort_include_the_first_card(self):
        grid = self.page.locator('.section-grid').first
        await grid.evaluate("""grid => {
          const cards=[...grid.querySelectorAll('.feature,.compact-list li')];
          cards.forEach((card,i)=>card.dataset.originalOrder=String(i+2));
          cards[0].dataset.originalOrder='1'; cards[1].dataset.originalOrder='0';
          cards[0].querySelector('time').dateTime=new Date().toISOString();
        }""")
        await self.toggle_view_options()
        await self.page.locator('#source-sort').select_option('relevance')
        self.assertFalse(await grid.locator('.feature,.compact-list li').first.evaluate("el=>el.classList.contains('feature')"))
        await self.page.locator('#source-sort').select_option('recent')
        self.assertTrue(await grid.locator('.feature,.compact-list li').first.evaluate("el=>el.classList.contains('feature')"))
        dates = await grid.evaluate("grid=>[...grid.querySelectorAll('.feature,.compact-list li')].map(el=>Date.parse(el.querySelector('time').dateTime)||0)")
        self.assertEqual(dates, sorted(dates, reverse=True))

    async def test_desktop_sidebar_defaults_visible_and_choice_survives_reload(self):
        nav, toggle = self.page.locator('#site-nav'), self.page.locator('#sidebar-edge')
        self.assertFalse(await self.page.locator('#menu-toggle').is_visible())
        self.assertTrue(await nav.is_visible())
        self.assertEqual(await toggle.get_attribute('aria-expanded'), 'true')
        await toggle.click()
        self.assertFalse(await nav.is_visible())
        await self.page.reload()
        self.assertFalse(await nav.is_visible())
        await toggle.click()
        self.assertTrue(await nav.is_visible())
        self.assertFalse(await nav.evaluate("el => el.scrollWidth > el.clientWidth + 2"))

    async def test_mobile_closes_on_escape_and_navigation_then_restores_desktop(self):
        await self.page.set_viewport_size({"width": 390, "height": 844})
        nav, toggle = self.page.locator('#site-nav'), self.page.locator('#menu-toggle')
        self.assertFalse(await nav.is_visible())
        await toggle.click()
        self.assertTrue(await nav.is_visible())
        await self.page.keyboard.press('Escape')
        self.assertFalse(await nav.is_visible())
        self.assertTrue(await toggle.evaluate('el => el === document.activeElement'))
        await toggle.click()
        await nav.locator('a').first.click()
        self.assertFalse(await nav.is_visible())
        await self.page.set_viewport_size({"width": 1440, "height": 1000})
        self.assertTrue(await nav.is_visible())

    async def test_mobile_menu_starts_at_sections_and_closes_before_background_focus(self):
        await self.page.set_viewport_size({'width':390,'height':844})
        await self.page.locator('#menu-toggle').click()
        self.assertTrue(await self.page.evaluate("!!document.activeElement.closest('#site-nav')"))
        await self.page.locator('#site-nav a').last.focus()
        await self.page.keyboard.press('Tab')
        self.assertEqual(await self.page.evaluate('document.activeElement.id'), 'view-options-toggle')
        await self.page.keyboard.press('Tab')
        self.assertEqual(await self.page.evaluate('document.activeElement.id'), 'library-toggle')
        await self.page.keyboard.press('Tab')
        self.assertEqual(await self.page.evaluate('document.activeElement.id'), 'sidebar-edge')
        await self.page.keyboard.press('Tab')
        self.assertFalse(await self.page.locator('#site-nav').is_visible())
        self.assertFalse(await self.page.locator('#nav-backdrop').is_visible())
        self.assertTrue(await self.page.evaluate("document.activeElement.matches('[data-carousel-pause]')"))

    async def test_sidebar_resize_returns_focus_only_when_a_sidebar_control_disappears(self):
        for selector in ("#site-nav a", "#sidebar-edge", "#search-toggle"):
            with self.subTest(control=selector):
                await self.page.set_viewport_size({"width": 1440, "height": 900})
                await self.page.locator("#header-actions #view-options-toggle").wait_for(state="attached")
                control = self.page.locator(selector).first
                await control.focus()
                self.assertTrue(await control.evaluate("el => document.activeElement === el"))
                await self.page.set_viewport_size({"width": 390, "height": 850})
                await self.page.locator("#nav-tools #view-options-toggle").wait_for(state="attached")
                expected = selector if selector == "#search-toggle" else "#menu-toggle"
                await self.page.wait_for_function("id => document.activeElement.id === id", arg=expected[1:])
                self.assertEqual(await self.page.locator("#menu-toggle").get_attribute("aria-expanded"), "false")

    async def test_reopening_scrolled_mobile_menu_keeps_focused_link_visible(self):
        await self.page.set_viewport_size({'width':844,'height':390})
        await self.page.locator('#menu-toggle').click()
        await self.page.locator('#site-nav').evaluate('el=>el.scrollTop=el.scrollHeight')
        await self.page.locator('#sidebar-edge').click()
        before = await self.page.evaluate('scrollY')
        await self.page.locator('#menu-toggle').click()
        bounds = await self.page.locator('#site-nav').bounding_box()
        focused = await self.page.evaluate("""()=>{const r=document.activeElement.getBoundingClientRect();return {top:r.top,bottom:r.bottom,inNav:!!document.activeElement.closest('#site-nav')}}""")
        self.assertTrue(focused['inNav'])
        self.assertGreaterEqual(focused['top'], bounds['y'])
        self.assertLessEqual(focused['bottom'], bounds['y'] + bounds['height'])
        self.assertEqual(await self.page.evaluate('scrollY'), before)

    async def test_theme_follows_system_and_manual_choice_is_retained(self):
        await self.page.emulate_media(color_scheme='dark')
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')
        await self.toggle_view_options()
        await self.page.locator('#theme-select').select_option('system')
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'dark')
        await self.page.locator('#theme-select').select_option('light')
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')
        await self.page.reload()
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')
        await self.toggle_view_options()
        await self.page.locator('#theme-select').select_option('system')
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'dark')
        await self.page.emulate_media(color_scheme='light')
        await self.page.wait_for_function("document.documentElement.dataset.theme === 'light'")
        self.assertEqual(await self.page.locator('html').get_attribute('data-theme'), 'light')

    async def test_carousel_is_clean_and_keeps_keyboard_navigation(self):
        track = self.page.locator('.breaking-track')
        self.assertGreaterEqual(await track.locator('a').count(), 3)
        self.assertEqual(await self.page.locator('[data-carousel-prev],[data-carousel-next],.carousel-controls').count(), 0)
        pause = self.page.locator('[data-carousel-pause]')
        self.assertEqual(await pause.text_content(), 'Lo último')
        self.assertEqual(await pause.evaluate('el => getComputedStyle(el).borderTopWidth'), '0px')
        await track.focus()
        await self.page.keyboard.press('ArrowRight')
        await self.page.wait_for_function("document.querySelector('.breaking-track').scrollLeft > 10")

    async def test_signature_and_typographic_fallback_across_widths(self):
        signature = self.page.locator('.designer-signature')
        self.assertEqual(await signature.get_attribute('href'), 'https://www.linkedin.com/in/medinacaj/')
        self.assertEqual(await signature.get_attribute('target'), '_blank')
        self.assertIn('noopener', await signature.get_attribute('rel'))
        for width in (320, 390, 768, 1024, 1440):
            await self.page.set_viewport_size({"width": width, "height": 1000})
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'), width)
            for figure in await self.page.locator('.media--source:not(.media--date):not(.media--region)').all():
                self.assertFalse(await figure.is_visible())
        ARTIFACTS.mkdir(exist_ok=True)
        for theme in ('light', 'dark'):
            await self.toggle_view_options()
            await self.page.locator('#theme-select').select_option(theme)
            await self.toggle_view_options()
            for width in (390, 1440):
                await self.page.set_viewport_size({"width": width, "height": 1000})
                await self.page.evaluate('scrollTo(0,0)')
                await self.page.screenshot(path=str(ARTIFACTS / f'{theme}-{width}.png'))
                await signature.scroll_into_view_if_needed()
                await self.page.screenshot(path=str(ARTIFACTS / f'footer-{theme}-{width}.png'))

    async def test_header_buttons_do_not_overlap_and_text_lead_is_compact(self):
        lead = await self.page.locator('.lead').bounding_box()
        self.assertLess(lead['height'], 420)
        for width in (320, 390, 1024, 1440):
            await self.page.set_viewport_size({"width": width, "height": 1000})
            boxes = [await item.bounding_box() for item in await self.page.locator('.bar-inner .icon-btn:visible').all()]
            boxes.sort(key=lambda box: box['x'])
            self.assertTrue(all(a['x'] + a['width'] <= b['x'] for a, b in zip(boxes, boxes[1:])), boxes)

    async def test_menu_and_search_preferences_do_not_cover_each_other(self):
        await self.page.set_viewport_size({"width": 390, "height": 844})
        await self.page.locator('#search-toggle').click()
        await self.page.locator('#menu-toggle').click()
        self.assertFalse(await self.page.locator('#search-panel').is_visible())
        await self.toggle_view_options()
        self.assertTrue(await self.page.locator('#site-nav').is_visible())
        self.assertTrue(await self.page.locator('#view-options-panel').is_visible())
        await self.page.keyboard.press('Escape')
        self.assertFalse(await self.page.locator('#site-nav').is_visible())

    async def test_active_navigation_returns_to_portada(self):
        await self.page.locator('.site-footer').scroll_into_view_if_needed()
        await self.page.wait_for_timeout(100)
        await self.page.evaluate('scrollTo(0,0)')
        await self.page.wait_for_function("document.querySelector('.site-nav a[href=\"#portada\"]').getAttribute('aria-current') === 'location'", timeout=2500)

    async def test_existing_search_and_saved_stories_work_with_new_layout(self):
        import sys
        sys.path.insert(0, str(ROOT))
        from scripts.visual_qa import check_search, check_view_options_bounds
        async def no_overflow(stage):
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'), stage)
        for width in (390, 1440):
            await self.page.set_viewport_size({"width": width, "height": 1000})
            await check_search(self.page, width, no_overflow)
            await self.toggle_view_options()
            await check_view_options_bounds(self.page, width)
            await self.toggle_view_options()
        await self.page.locator('.save-story:visible').first.click()
        await self.toggle_library()
        self.assertGreater(await self.page.locator('#saved-stories a').count(), 0)

    async def test_without_javascript_news_and_navigation_remain_available(self):
        context = await self.browser.new_context(java_script_enabled=False, viewport={"width": 390, "height": 844})
        await context.route('https://**/*', lambda route: route.abort())
        page = await context.new_page()
        await page.goto(self.url)
        self.assertTrue(await page.locator('#site-nav').is_visible())
        self.assertGreater(await page.locator('main h2 a, main h3 a').count(), 0)
        self.assertGreaterEqual(await page.locator('.breaking-track a').count(), 3)
        self.assertFalse(await page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'))
        await context.close()

    async def test_latest_is_one_compact_line_at_every_width(self):
        await self.page.locator('.breaking-track a').first.evaluate("el => el.textContent = 'Un titular muy largo sobre noticias internacionales y cultura '.repeat(12)")
        for width in (320, 390, 768, 1024, 1440):
            await self.page.set_viewport_size({"width": width, "height": 1000})
            box = await self.page.locator('.breaking').bounding_box()
            self.assertLessEqual(box['height'], 60, (width, box))
            track = self.page.locator('.breaking-track')
            self.assertEqual(await track.evaluate("el => getComputedStyle(el).scrollbarWidth"), 'none')
            first = await track.locator('li').first.bounding_box()
            self.assertAlmostEqual(first['width'], await track.evaluate('el => el.clientWidth'), delta=2)
            title = await track.locator('a').first.bounding_box()
            self.assertLessEqual(title['height'], 26)
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'))

    async def test_edge_chevron_collapses_and_reopens_sidebar(self):
        edge = self.page.locator('#sidebar-edge')
        self.assertEqual(await edge.count(), 1)
        self.assertTrue(await edge.is_visible())
        self.assertTrue(await edge.evaluate("el=>{const r=el.getBoundingClientRect();return document.elementFromPoint(r.left-1,r.top+r.height/2)?.closest('#sidebar-edge')===el}"))
        self.assertEqual(await edge.get_attribute('aria-expanded'), 'true')
        await edge.click()
        self.assertFalse(await self.page.locator('#site-nav').is_visible())
        self.assertTrue(await edge.is_visible())
        self.assertEqual(await edge.get_attribute('aria-expanded'), 'false')
        self.assertLessEqual((await edge.bounding_box())['x'], 2)
        self.assertTrue(await edge.evaluate("el=>{const r=el.getBoundingClientRect();return document.elementFromPoint(r.right+3,r.top+r.height/2)?.closest('#sidebar-edge')===el}"))
        await self.page.reload()
        self.assertFalse(await self.page.locator('#site-nav').is_visible())
        await edge.click()
        self.assertTrue(await self.page.locator('#site-nav').is_visible())
        self.assertEqual(await self.page.locator('#menu-toggle').get_attribute('aria-expanded'), 'true')
        await self.page.set_viewport_size({"width": 390, "height": 844})
        self.assertFalse(await edge.is_visible())
        await self.page.locator('#menu-toggle').click()
        self.assertTrue(await edge.is_visible())
        await edge.click()
        self.assertFalse(await self.page.locator('#site-nav').is_visible())
        self.assertFalse(await self.page.locator('#nav-backdrop').is_visible())

    async def test_themes_are_neutral_and_card_text_has_real_contrast(self):
        def hex_value(color):
            import re
            rgb = [int(number) for number in re.findall(r'\d+', color)[:3]]
            return '#' + ''.join(f'{value:02x}' for value in rgb)
        def luminance(color):
            values = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
            return sum(w * (v / 12.92 if v <= .04045 else ((v + .055)/1.055)**2.4)
                       for w, v in zip((.2126, .7152, .0722), values))
        def contrast(first, second):
            a, b = sorted((luminance(first), luminance(second)), reverse=True)
            return (a + .05)/(b + .05)
        for theme in ('light', 'dark'):
            await self.toggle_view_options()
            await self.page.locator('#theme-select').select_option(theme)
            await self.toggle_view_options()
            await self.page.wait_for_function('theme => document.documentElement.dataset.theme === theme', arg=theme)
            colors = await self.page.evaluate("""() => {
                const card = document.querySelector('.lead');
                const style = getComputedStyle(card);
                return {paper:getComputedStyle(document.body).backgroundColor,
                    nav:getComputedStyle(document.querySelector('.site-nav')).backgroundColor,
                    card:style.backgroundColor, ink:style.color,
                    muted:getComputedStyle(card.querySelector('.meta')).color,
                    label:getComputedStyle(document.querySelector('.breaking-label')).color,
                    strip:getComputedStyle(document.querySelector('.breaking')).backgroundColor};
            }""")
            colors = {key: hex_value(value) for key, value in colors.items()}
            for surface in ('paper', 'nav', 'card'):
                values = [int(colors[surface][i:i+2], 16) for i in (1, 3, 5)]
                self.assertLessEqual(max(values)-min(values), 24, (theme, surface, colors))
            self.assertGreaterEqual(contrast(colors['label'], colors['strip']), 4.5)
            self.assertGreaterEqual(contrast(colors['ink'], colors['card']), 4.5)
            self.assertGreaterEqual(contrast(colors['muted'], colors['card']), 4.5)
            favorite = self.page.locator('.lead .save-story')
            if await favorite.get_attribute('aria-pressed') != 'true': await favorite.click()
            await self.page.mouse.move(0, 0)
            chosen = await favorite.evaluate("""async el => {
                await Promise.allSettled(el.getAnimations().map(animation => animation.finished));
                const canvas = document.createElement('canvas');
                canvas.width = canvas.height = 1;
                const ctx = canvas.getContext('2d');
                const rgb = color => {
                    ctx.clearRect(0, 0, 1, 1); ctx.fillStyle = color; ctx.fillRect(0, 0, 1, 1);
                    return 'rgb(' + [...ctx.getImageData(0, 0, 1, 1).data].slice(0, 3).join(',') + ')';
                };
                return {ink:rgb(getComputedStyle(el).color), bg:rgb(getComputedStyle(el).backgroundColor)};
            }""")
            self.assertGreaterEqual(contrast(hex_value(chosen['ink']), hex_value(chosen['bg'])), 4.5)
            if theme == 'dark':
                self.assertGreaterEqual(contrast(colors['paper'], colors['card']), 1.5)
            else:
                self.assertGreater(luminance(colors['card']), .9)

    async def test_clock_is_right_aligned_and_count_matches_published_cards(self):
        expected = await self.page.locator('main .lead h2 a, main .rail-item h3 a, main .section:not(.cat-agenda) .feature h3 a, main .section:not(.cat-agenda) .compact h3 a').evaluate_all('nodes => new Set(nodes.map(a => a.href)).size')
        count = self.page.locator('.edition-count')
        self.assertEqual(await count.count(), 1)
        self.assertEqual(int(await count.get_attribute('data-news-count')), expected)
        for width in (320, 390, 768, 1024, 1440):
            await self.page.set_viewport_size({"width": width, "height": 1000})
            date = self.page.locator('#site-clock')
            self.assertTrue(await date.is_visible(), width)
            bounds = await date.bounding_box()
            bar = await self.page.locator('.bar-inner').bounding_box()
            self.assertGreater(bounds['x'] + bounds['width'], bar['x'] + bar['width'] - 40)
            self.assertTrue(await count.is_visible())
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'))

    async def test_footer_has_only_useful_links_attribution_and_signature(self):
        footer = self.page.locator('.site-footer')
        for width in (320, 390, 768, 1024, 1440):
            await self.page.set_viewport_size({"width": width, "height": 1000})
            await footer.scroll_into_view_if_needed()
            text = await footer.inner_text()
            self.assertNotIn('Datos de esta edición', text)
            self.assertNotIn('Última actualización', text)
            self.assertNotIn('©', text)
            self.assertTrue(await footer.locator('.designer-signature').is_visible())
            self.assertTrue(await footer.locator('.designer-signature').evaluate("el => {const r=el.getBoundingClientRect(); return [r.x+8,r.x+r.width/2,r.right-8].every(x => el.contains(document.elementFromPoint(x,r.y+r.height/2))); }"), width)
            self.assertLessEqual((await footer.bounding_box())['height'], 140 if width >= 1024 else 280)

    async def test_latest_slides_continuously_and_pauses(self):
        await self.page.emulate_media(reduced_motion='no-preference')
        await self.page.reload()
        await self.page.mouse.move(0, 0)
        track = self.page.locator('.breaking-track')
        await self.page.wait_for_timeout(600)
        first = await track.evaluate('el => el.scrollLeft')
        self.assertGreater(first, 10)
        await self.page.wait_for_timeout(600)
        second = await track.evaluate('el => el.scrollLeft')
        self.assertGreater(second, first + 10)
        self.assertLess(second - first, 70)
        await track.hover()
        before = await track.evaluate('el => el.scrollLeft')
        await self.page.wait_for_timeout(400)
        self.assertAlmostEqual(await track.evaluate('el => el.scrollLeft'), before, delta=2)
        pause = self.page.locator('[data-carousel-pause]')
        await pause.click()
        await self.page.mouse.move(0, 0)
        before = await track.evaluate('el => el.scrollLeft')
        await self.page.wait_for_timeout(400)
        self.assertAlmostEqual(await track.evaluate('el => el.scrollLeft'), before, delta=2)
        await pause.click()
        await self.page.mouse.move(0, 0)
        await self.page.locator('.brand-link').focus()
        await self.page.wait_for_function('document.querySelector(".breaking-track").scrollLeft > ' + str(before + 10))
        clone = track.locator('[data-carousel-clone]')
        self.assertEqual(await clone.get_attribute('aria-hidden'), 'true')
        self.assertEqual(await clone.locator('a').get_attribute('tabindex'), '-1')
        await track.hover()
        await track.evaluate('el => el.scrollLeft = el.clientWidth * 5.8')
        destination = await clone.locator('a').get_attribute('href')
        await self.page.route(destination, lambda route: route.fulfill(status=200, content_type='text/html', body='<h1>Artículo original</h1>'))
        await clone.locator('a').click()
        await self.page.wait_for_url(destination)
        self.assertEqual(len(self.context.pages), 1)
        await self.page.go_back()
        await self.page.locator('.brand-link').focus()
        await self.page.mouse.move(0, 0)
        await track.evaluate('el => el.scrollLeft = el.clientWidth * 6 - 5')
        await self.page.wait_for_function('document.querySelector(".breaking-track").scrollLeft < 100')
        self.assertLess(await self.page.locator('.breaking-track').evaluate('el => el.scrollLeft'), 100)

    async def test_reduced_motion_does_not_auto_start(self):
        pause = self.page.locator('[data-carousel-pause]')
        self.assertEqual(await pause.count(), 1)
        self.assertEqual(await pause.get_attribute('aria-pressed'), 'true')
        await self.page.wait_for_timeout(6500)
        self.assertEqual(await self.page.locator('.breaking-track').evaluate('el => el.scrollLeft'), 0)

    async def test_shared_grid_aligns_all_bands_open_and_closed(self):
        for width in (320, 390, 768, 1024, 1440, 1920, 2560):
            await self.page.set_viewport_size({"width": width, "height": 1000})
            for collapsed in ((False, True) if width >= 1024 else (False,)):
                if width >= 1024:
                    actual = await self.page.locator('html').get_attribute('data-sidebar')
                    if (actual == 'hidden') != collapsed: await self.page.locator('#sidebar-edge').click()
                boxes = await self.page.evaluate("""() => {
                    const selectors=['.bar-inner','.breaking-inner','main.container','.newsletter-invite-inner','.site-footer > .container'];
                    return selectors.map(selector => {const el=document.querySelector(selector), r=el.getBoundingClientRect(), css=getComputedStyle(el);
                      return {selector,x:r.x,width:r.width,left:r.x+parseFloat(css.paddingLeft),right:r.right-parseFloat(css.paddingRight)};});
                }""")
                main = boxes[2]
                for box in boxes:
                    if box['selector'] == '.breaking-inner':
                        self.assertAlmostEqual(box['x'], 0, delta=1, msg=(width, collapsed, boxes))
                        self.assertAlmostEqual(box['width'], width, delta=1, msg=(width, collapsed, boxes))
                        continue
                    self.assertAlmostEqual(box['left'], main['left'], delta=1, msg=(width, collapsed, boxes))
                    self.assertAlmostEqual(box['right'], main['right'], delta=1, msg=(width, collapsed, boxes))
                sidebar = 216 if width >= 1024 and not collapsed else 0
                gutter = 12 if width <= 360 else 16 if width <= 767 else 32
                self.assertAlmostEqual(main['left'], sidebar + gutter, delta=1, msg=(width, collapsed, boxes))
                self.assertAlmostEqual(main['right'], width - gutter, delta=1, msg=(width, collapsed, boxes))
                self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'))
        await self.page.set_viewport_size({"width": 1920, "height": 1080})
        ARTIFACTS.mkdir(exist_ok=True)
        for collapsed in (False, True):
            actual = await self.page.locator('html').get_attribute('data-sidebar')
            if (actual == 'hidden') != collapsed: await self.page.locator('#sidebar-edge').click()
            await self.page.screenshot(path=str(ARTIFACTS / f'aligned-1920-{collapsed}.png'))

    async def test_latest_is_36px_edge_to_edge_with_navigation_below_it(self):
        from scripts.visual_qa import check_shared_alignment
        for width in (320,390,768,1024,1440,1920,2560):
            await self.page.set_viewport_size({'width':width,'height':1000})
            await self.page.evaluate('scrollTo(0,0)')
            for scrolled in (False,True):
                if scrolled: await self.page.evaluate('scrollTo(0,300)')
                strip=await self.page.locator('.breaking').bounding_box()
                self.assertAlmostEqual(strip['x'],0,delta=1,msg=(width,scrolled,strip))
                self.assertAlmostEqual(strip['width'],width,delta=1,msg=(width,scrolled,strip))
                self.assertAlmostEqual(strip['height'],36,delta=1,msg=(width,scrolled,strip))
                if width<1024: await self.page.locator('#menu-toggle').click()
                nav=await self.page.locator('#site-nav').bounding_box()
                self.assertAlmostEqual(nav['y'],strip['y']+strip['height'],delta=1,msg=(width,scrolled,nav,strip))
                self.assertTrue(await self.page.locator('.breaking').evaluate('el=>{const r=el.getBoundingClientRect();return el.contains(document.elementFromPoint(24,r.y+r.height/2));}'))
                if width<1024: await self.page.locator('#menu-toggle').click()
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth>innerWidth+2'))
            await check_shared_alignment(self.page,width)

    async def test_compact_photo_portada_and_highlights_share_edges_without_blank_rows(self):
        import tempfile
        from datetime import datetime,timezone
        import fetch_noticias as news
        now=datetime(2026,10,28,18,tzinfo=timezone.utc)
        titles=('Titular principal de prueba con una fotografía y varias líneas para comprobar toda la portada',
                'Una noticia destacada breve sin fotografía',
                'Una segunda noticia de prueba con una fotografía cuadrada y un titular de varias líneas',
                'Tercera noticia destacada con fotografía y otras fuentes para consultar',
                'Una noticia adicional de reserva para conservar la sección del portal')
        stories=[{'category':'internacional','title':title,'link':f'https://fixture.example/news/{i}',
                  'sources':[f'Fuente informativa {n}' for n in range(4 if i==0 else 2)],
                  'published':now.isoformat(),'image':'https://fixture.example/photo.png' if i!=1 else ''}
                 for i,title in enumerate(titles)]
        with tempfile.TemporaryDirectory() as folder:
            news.build_site(stories,now,folder)
            body=Path(folder,'index.html').read_text()
        await self.page.route('**/?photo-alignment=1',lambda route:route.fulfill(status=200,content_type='text/html',body=body))
        # Recurso local decodificable: ejercita la fotografía cargada, sin depender de un editor externo.
        await self.page.route('https://fixture.example/photo.png',lambda route:route.fulfill(status=200,content_type='image/png',body=(ROOT/'static/og-image.png').read_bytes()))
        await self.page.goto(self.url+'?photo-alignment=1')
        await self.page.wait_for_function('document.querySelector(".lead .media > img").naturalWidth>0')
        for width in (1280,1440,1920,2560):
            await self.page.set_viewport_size({'width':width,'height':1100})
            for collapsed in (False,True):
                actual=await self.page.locator('html').get_attribute('data-sidebar')
                if (actual=='hidden')!=collapsed: await self.page.locator('#sidebar-edge').click()
                for text_size in ('normal','large'):
                    await self.page.locator('#contenido').evaluate('(el,size)=>el.dataset.textSize=size',text_size)
                    # También cubre el rótulo que gana altura al mostrar las novedades de una visita.
                    await self.page.locator('#visit-updates').evaluate('el=>{el.hidden=false;el.textContent="12 nuevas · Ver";}')
                    lead=await self.page.locator('.lead').bounding_box()
                    followup=await self.page.locator('.pulse-followup > li').bounding_box()
                    panel=await self.page.locator('.pulse-panel').bounding_box()
                    title=await self.page.locator('.lead-title').bounding_box()
                    rail_heading=await self.page.locator('#front-destacadas').bounding_box()
                    image=await self.page.locator('.lead > .media').bounding_box()
                    self.assertGreaterEqual(followup['y'],lead['y']+lead['height']-2,(width,collapsed,text_size))
                    self.assertGreaterEqual(followup['x'],lead['x'])
                    self.assertLessEqual(panel['x']+panel['width'],lead['x']+lead['width']+1)
                    self.assertLessEqual(followup['x']+followup['width'],panel['x'])
                    self.assertGreaterEqual(rail_heading['x'],title['x']+title['width'])
                    self.assertAlmostEqual(panel['y']+panel['height'],followup['y']+followup['height'],delta=2)
                    self.assertEqual(await self.page.locator('.pulse-panel li').count(),2)
                    self.assertAlmostEqual(image['width'], lead['width'], delta=2)
                    self.assertGreater(image['height'],200)
                    footer=await self.page.locator('.lead > .card-footer').bounding_box()
                    self.assertLessEqual(footer['y']-(title['y']+title['height']),40,(width,collapsed,text_size))
                    self.assertGreater(await self.page.locator('.lead > .media > img').evaluate('el=>el.naturalWidth'),0)
                    self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth>innerWidth+2'))
        # Si hay menos destacadas, no se reserva una fila vacía para la tercera.
        await self.page.set_viewport_size({'width':1440,'height':1100})
        for remaining in (2,1):
            await self.page.locator('.rail-list > li').last.evaluate('el=>el.remove()')
            self.assertEqual(await self.page.locator('.rail-list > li').count(),remaining)
            panel=await self.page.locator('.pulse-panel').bounding_box()
            lead=await self.page.locator('.lead').bounding_box()
            self.assertLessEqual(panel['x']+panel['width'],lead['x']+lead['width']+1)
            front=await self.page.locator('.pulse-front').bounding_box()
            self.assertAlmostEqual(panel['y']+panel['height'],front['y']+front['height'],delta=2)
        await self.page.locator('.lead .media > img').evaluate('el=>el.src="https://fixture.example/missing.jpg"')
        await self.page.wait_for_function('document.querySelector(".lead > .media").classList.contains("media--source")')
        self.assertFalse(await self.page.locator('.lead-heading').is_visible())
        self.assertLess((await self.page.locator('.lead').bounding_box())['height'],420)
        self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth>innerWidth+2'))

    async def test_header_has_a_solid_neutral_surface_in_both_themes(self):
        for theme in ('light', 'dark'):
            await self.page.locator('html').evaluate('(el,theme)=>el.dataset.theme=theme', theme)
            colors = await self.page.locator('.sticky-bar').evaluate('''el=>{
                const style=getComputedStyle(el);
                const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');
                ctx.fillStyle=style.backgroundColor;ctx.fillRect(0,0,1,1);
                return {image:style.backgroundImage,rgba:[...ctx.getImageData(0,0,1,1).data]};
            }''')
            self.assertEqual(colors['image'], 'none', (theme, colors))
            self.assertEqual(colors['rgba'][3], 255)
            self.assertLessEqual(max(colors['rgba'][:3])-min(colors['rgba'][:3]), 16)

    async def test_cinema_has_its_own_category_and_rootly_controls_remain_responsive(self):
        from datetime import datetime, timedelta, timezone
        import tempfile
        import fetch_noticias as news
        now = datetime.now(timezone.utc)
        guides = [{"title": f"Estrenos Netflix esta semana · Guía QA {i}",
                   "source": "Cine PREMIERE", "source_url": "https://cinepremiere.com.mx",
                   "link": f"https://cinepremiere.com.mx/qa/{i}", "published": now.isoformat()}
                  for i in range(2)]
        satire = [{"title": f"Historia de humor QA {i}", "source":"El Chigüire Bipolar",
                   "source_url":"https://www.elchiguirebipolar.net",
                   "link":f"https://www.elchiguirebipolar.net/qa/{i}/", "published":now.isoformat()}
                  for i in range(2)]
        stories = [{"title":f"Noticia cultural de prueba {i}", "link":f"https://qa.example/cultura/{i}",
                    "source_url":"https://qa.example", "sources":["Medio QA"],
                    "category":"cultura" if i else "nacional", "published":(now-timedelta(hours=1)).isoformat(),
                    "first_seen":now.isoformat(), "image":"", "summary":""} for i in range(9)]
        with tempfile.TemporaryDirectory() as folder:
            news.build_site(stories,now,folder,release_guides=guides,satire_items=satire)
            document = (Path(folder)/'index.html').read_text()
        await self.page.route('**/qa-cultura.html',lambda route:route.fulfill(body=document,content_type='text/html'))
        await self.page.goto(self.url+'qa-cultura.html')
        block = self.page.locator('#cat-cultura')
        cinema = self.page.locator('#cat-cine-streaming')
        self.assertEqual(await self.page.locator('nav a[href="#cat-cultura"]').count(),1)
        self.assertEqual(await self.page.locator('.weekly-releases,.satire-links,.release-grid,.nav-subitem').count(),0)
        self.assertEqual(await self.page.locator('nav a[href="#cat-cine-streaming"]').count(),1)
        self.assertEqual(await cinema.locator('.section-grid').count(),1)
        self.assertEqual(await block.locator('[data-content-kind="guide"]').count(),0)
        self.assertEqual(await cinema.locator('[data-content-kind="satire"]').count(),0)
        self.assertEqual(await block.locator('.section-grid').count(),1)
        self.assertIn('Guía publicada',await cinema.inner_text())
        self.assertIn('Guía de México',await cinema.inner_text())
        self.assertIn('Ficción satírica',await block.inner_text())
        self.assertEqual(await block.locator('a[target]').count(),0)
        self.assertEqual(await self.page.locator('.edition-count').get_attribute('data-news-count'),'9')
        satire_card = block.locator('.feature[data-content-kind="satire"],li[data-content-kind="satire"]').first
        guide_card = cinema.locator('.feature[data-content-kind="guide"],li[data-content-kind="guide"]').first
        self.assertIn('sátira y humor',(await satire_card.locator('.kicker').inner_text()).lower())
        self.assertIn('guía semanal',(await guide_card.locator('.kicker').inner_text()).lower())
        await satire_card.locator('.save-story').click()
        await self.toggle_library()
        self.assertIn('Sátira y humor:',await self.page.locator('#saved-stories').inner_text())
        await self.page.locator('[data-close-panel="library-panel"]').click()
        await self.page.evaluate('Object.defineProperty(navigator,"share",{configurable:true,value:async p=>{window.qaShared=p;}})')
        share = satire_card.locator('.share-story')
        self.assertIn('Compartir contenido',await share.get_attribute('aria-label'))
        await share.click()
        self.assertTrue((await self.page.evaluate('window.qaShared.title')).startswith('Sátira y humor:'))
        await self.page.locator('#search-toggle').click()
        await self.page.locator('#search-input').fill('Sátira y humor')
        self.assertIn('Historia de humor QA',await self.page.locator('#search-results').inner_text())
        await self.page.locator('#search-toggle').click()
        more=block.locator('[data-show-more]')
        await more.click()
        self.assertIn('contenidos',await more.inner_text())
        for theme in ('light','dark'):
            await self.page.evaluate('(v)=>document.documentElement.dataset.theme=v',theme)
            for width in (320,390,768,1024,1440,1920):
                await self.page.set_viewport_size({"width":width,"height":1000})
                bounds=await cinema.evaluate("""el=>{
                    const g=el.querySelector('.section-grid').getBoundingClientRect(),r=el.getBoundingClientRect();
                    const cards=[...el.querySelectorAll('.feature,.compact-list>li')].filter(c=>c.getClientRects().length);
                    const right=Math.max(...cards.map(c=>c.getBoundingClientRect().right));
                    return {left:g.left-r.left,right:g.right-r.right,unused:g.right-right,overflow:document.documentElement.scrollWidth-innerWidth};
                }""")
                self.assertAlmostEqual(bounds['left'],0,delta=1)
                self.assertAlmostEqual(bounds['right'],0,delta=1)
                self.assertAlmostEqual(bounds['unused'],0,delta=1)
                self.assertLessEqual(bounds['overflow'],1,(theme,width,bounds))
            for density in ('compact','headlines'):
                await self.page.locator('#contenido').evaluate("""(el,v)=>{
                  el.classList.toggle('is-compact',v==='compact');el.classList.toggle('is-headlines',v==='headlines');el.dataset.textSize='large';
                }""",density)
                for width in (320,1440):
                    await self.page.set_viewport_size({"width":width,"height":1000})
                    self.assertLessEqual(await self.page.evaluate('document.documentElement.scrollWidth-innerWidth'),1)
            await self.page.locator('#contenido').evaluate("el=>{el.classList.remove('is-compact','is-headlines');el.dataset.textSize='normal';}")
        await self.page.evaluate('document.documentElement.dataset.theme="light"')
        ARTIFACTS.mkdir(exist_ok=True)
        for width in (1440,390):
            await self.page.set_viewport_size({"width":width,"height":1000})
            await cinema.scroll_into_view_if_needed()
            await cinema.screenshot(path=str(ARTIFACTS/f'cinema-rootly-{width}.png'))
        styles=await guide_card.evaluate("el=>({radius:parseFloat(getComputedStyle(el).borderRadius),font:getComputedStyle(el.querySelector('h3')).fontFamily})")
        self.assertGreaterEqual(styles['radius'],16)
        shared_font=await block.locator('h3').first.evaluate('el=>getComputedStyle(el).fontFamily')
        self.assertEqual(styles['font'],shared_font)
        self.assertGreaterEqual(await guide_card.locator('.share-story').evaluate("el=>parseFloat(getComputedStyle(el).borderRadius)"),100)

    async def test_single_cinema_card_fills_the_grid_in_each_reading_view(self):
        from datetime import datetime, timezone
        import tempfile
        import fetch_noticias as news
        now=datetime.now(timezone.utc)
        guide={"title":"Estrenos Netflix esta semana · Guía QA única","source":"Cine PREMIERE",
               "source_url":"https://cinepremiere.com.mx","link":"https://cinepremiere.com.mx/qa/unica",
               "published":now.isoformat()}
        story={"title":"Noticia QA","category":"nacional","sources":["Medio QA"],
               "source_url":"https://qa.example","link":"https://qa.example/qa/unica",
               "published":now.isoformat(),"first_seen":now.isoformat(),"image":"","summary":""}
        with tempfile.TemporaryDirectory() as folder:
            news.build_site([story],now,folder,release_guides=[guide])
            document=(Path(folder)/'index.html').read_text()
        await self.page.route('**/qa-cine-unico.html',lambda route:route.fulfill(body=document,content_type='text/html'))
        await self.page.goto(self.url+'qa-cine-unico.html')
        grid=self.page.locator('#cat-cine-streaming .section-grid')
        self.assertEqual(await grid.locator('.feature,.compact-list>li').count(),1)
        for mode in ('normal','compact','headlines'):
            await self.page.locator('#contenido').evaluate("(el,m)=>{el.classList.toggle('is-compact',m==='compact');el.classList.toggle('is-headlines',m==='headlines');}",mode)
            for width in (320,768,1024,1440,1920):
                await self.page.set_viewport_size({"width":width,"height":1000})
                sizes=await grid.evaluate("el=>({grid:el.getBoundingClientRect().width,card:el.querySelector('.feature').getBoundingClientRect().width})")
                self.assertAlmostEqual(sizes['grid'],sizes['card'],delta=1,msg=str((mode,width,sizes)))

    async def test_business_directory_is_grouped_accessible_and_keeps_verified_links(self):
        await self.page.goto(self.url+'sobre-el-portal.html#fuentes-negocios')
        directory=self.page.locator('section[aria-labelledby="fuentes-negocios"]')
        self.assertTrue(await directory.is_visible())
        groups=directory.locator('details')
        self.assertGreaterEqual(await groups.count(),5)
        for group in await groups.all():
            await group.locator('summary').click()
            self.assertTrue(await group.evaluate('el=>el.open'))
        links=directory.locator('li a')
        self.assertGreater(await links.count(),80)
        for width in (320,390,768,1440):
            await self.page.set_viewport_size({'width':width,'height':1000})
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth>innerWidth+2'))
        self.assertTrue(await directory.get_by_role('link',name='El Referente',exact=True).is_visible())
        self.assertEqual(await directory.locator('a[href*="redinnova.com"],a[href*="startupschilenas.cl"]').count(),0)
        self.assertTrue(all(value.startswith('https://') for value in await links.evaluate_all('els=>els.map(el=>el.href)')))
        self.assertEqual(await directory.locator('a[target="_blank"]').count(),0)

    async def test_radar_cards_keep_counts_close_and_wrap_long_titles(self):
        import tempfile
        from datetime import datetime, timezone
        import fetch_noticias as news
        now = datetime(2026, 10, 28, 13, tzinfo=timezone.utc)
        stories = [{'category':'internacional', 'title':title,
                    'link':f'https://qa.example/radar/{index}',
                    'sources':['A','B','C','D'], 'published':now.isoformat()}
                   for index,title in enumerate(('Una noticia breve',
                     'Un titular internacional extenso que debe conservar su lectura dentro de la tarjeta del radar de cobertura',
                     'Unapalabrasinespacios' * 12))]
        with tempfile.TemporaryDirectory() as folder:
            news.build_site(stories, now, folder)
            body = Path(folder, 'index.html').read_text()
        await self.page.route('**/?radar-fixture=1', lambda route: route.fulfill(status=200,content_type='text/html',body=body))
        await self.page.goto(self.url + '?radar-fixture=1')
        await self.page.locator('.coverage-radar > summary').click()
        self.assertTrue(await self.page.locator('.coverage-radar').evaluate('el=>el.open'))
        for width in (320,390,768,1024,1440,1920,2560):
            await self.page.set_viewport_size({'width':width,'height':1000})
            cards = self.page.locator('.coverage-radar ul > li')
            self.assertEqual(await cards.count(), 3)
            metrics = await cards.evaluate_all('''els=>els.map(el=>{
                const r=el.getBoundingClientRect(),a=el.querySelector('a').getBoundingClientRect(),s=el.querySelector('span').getBoundingClientRect(),css=getComputedStyle(el);
                return {x:r.x,y:r.y,right:r.right,height:r.height,titleX:a.x,titleY:a.y,titleRight:a.right,countX:s.x,countBottom:s.bottom,bg:css.backgroundColor,border:parseFloat(css.borderTopWidth),overflow:el.scrollWidth>el.clientWidth+1};
            })''')
            for card in metrics:
                self.assertEqual(card['border'], 1, (width,metrics))
                self.assertFalse(card['overflow'], (width,metrics))
                self.assertAlmostEqual(card['titleX'],card['countX'],delta=1)
                self.assertGreaterEqual(card['titleY'],card['countBottom'])
                self.assertLessEqual(card['titleY']-card['countBottom'],16)
                self.assertLessEqual(card['titleRight'],card['right'])
            columns = 1 if width < 768 else 2 if width < 1380 else 3
            self.assertEqual(sum(abs(card['y']-metrics[0]['y'])<1 for card in metrics),columns,(width,metrics))
            overflow = await self.page.evaluate('''() => [...document.querySelectorAll('main h2,main h3,main .coverage-radar li')]
                .filter(el=>el.getBoundingClientRect().right>innerWidth+2)
                .map(el=>({tag:el.tagName,cls:el.className,right:el.getBoundingClientRect().right})).slice(0,8)''')
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth>innerWidth+2'), (width,overflow))
        await cards.first.locator('a').focus()
        self.assertTrue(await cards.first.locator('a').evaluate('el=>document.activeElement===el'))
        self.assertIsNone(await cards.first.locator('a').get_attribute('target'))

    async def test_header_is_compact_without_losing_controls(self):
        for width in (320, 390, 768, 1024, 1440, 1920, 2560):
            await self.page.set_viewport_size({"width": width, "height": 1000})
            header = await self.page.locator('.site-header').bounding_box()
            self.assertLessEqual(header['height'], 80 if width < 1024 else 68, (width, header))
            self.assertEqual(await self.page.locator('#menu-toggle').is_visible(), width < 1024, width)
            for selector in ('#theme-toggle','#search-toggle','#site-clock','#refresh-progress','#refresh-now','.edition-count'):
                self.assertTrue(await self.page.locator(selector).is_visible(), (width, selector))
            boxes = [await item.bounding_box() for item in await self.page.locator('.bar-inner .icon-btn:visible').all()]
            boxes.sort(key=lambda box: box['x'])
            self.assertTrue(all(a['x']+a['width'] <= b['x'] for a,b in zip(boxes, boxes[1:])), (width, boxes))
            self.assertFalse(await self.page.evaluate('document.documentElement.scrollWidth > innerWidth + 2'))

    async def test_search_keeps_sidebar_navigation_unobstructed(self):
        await self.page.locator('#search-toggle').click()
        link = self.page.locator('.site-nav a').first
        self.assertTrue(await link.evaluate("el => {const r=el.getBoundingClientRect(); return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));}"))
        await self.page.keyboard.press('Escape')
        self.assertFalse(await self.page.locator('#search-panel').is_visible())

    async def test_blocked_storage_does_not_disable_controls(self):
        await self.context.add_init_script("Object.defineProperty(window, 'localStorage', {get() {throw new Error('blocked')}})")
        await self.page.reload()
        await self.page.locator('#sidebar-edge').click()
        self.assertFalse(await self.page.locator('#site-nav').is_visible())
        await self.page.locator('#theme-toggle').click()
        self.assertIn(await self.page.locator('html').get_attribute('data-theme'), ('light', 'dark'))


if __name__ == '__main__': unittest.main()

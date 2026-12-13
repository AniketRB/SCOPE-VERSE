from pathlib import Path
from tempfile import TemporaryDirectory
from django.test import SimpleTestCase, override_settings


class FrontendServingTests(SimpleTestCase):
    def test_react_routes_share_the_backend_origin(self):
        with TemporaryDirectory() as directory:
            index = Path(directory) / 'index.html'
            index.write_text('<div id="root">SCOPE</div>', encoding='utf-8')
            with override_settings(FRONTEND_DIST=Path(directory)):
                for path in ('/', '/login', '/portal', '/reset/test/token'):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, 'SCOPE')

    def test_api_paths_do_not_fall_through_to_react(self):
        response = self.client.get('/api/not-a-route/')
        self.assertEqual(response.status_code, 404)

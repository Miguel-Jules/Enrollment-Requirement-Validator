"""Regression checks for the Windows JavaScript MIME white-screen defect."""
from functools import partial
from http.server import ThreadingHTTPServer
import mimetypes
from pathlib import Path
import sys
import tempfile
from threading import Thread
from types import SimpleNamespace
import unittest
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.server import Handler


class StaticHostingTests(unittest.TestCase):
    def test_assets_override_broken_windows_mime_associations(self):
        mimetypes.init()
        previous = mimetypes.types_map.get('.js')
        mimetypes.add_type('text/plain', '.js')
        try:
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder).resolve()
                expected = {'main.dart.js': 'application/javascript',
                            'flutter_bootstrap.js': 'application/javascript',
                            'canvaskit.wasm': 'application/wasm',
                            'index.html': 'text/html'}
                for name in expected:
                    (root / name).write_text('test', encoding='utf-8')
                server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=root))
                server.config = SimpleNamespace(web_root=root, dev_origin=None)
                worker = Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    for name, content_type in expected.items():
                        with self.subTest(asset=name), urlopen(f'http://127.0.0.1:{server.server_port}/{name}') as response:
                            self.assertEqual(response.headers.get_content_type(), content_type)
                            self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
                            self.assertEqual(response.headers['Cache-Control'], 'no-cache')
                finally:
                    server.shutdown()
                    server.server_close()
                    worker.join()
        finally:
            if previous is not None:
                mimetypes.add_type(previous, '.js')


if __name__ == '__main__':
    unittest.main()

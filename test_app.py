import unittest
from app import post_id, variants


class ClipTests(unittest.TestCase):
    def test_links(self):
        for url in ['https://x.com/test/status/123?s=20', 'https://mobile.twitter.com/i/web/status/123/video/1']:
            self.assertEqual(post_id(url), '123')

    def test_invalid(self):
        for url in ['https://x.com.example.org/a/status/1', 'https://x.com/user', 'file:///tmp']:
            with self.assertRaises(ValueError):
                post_id(url)

    def test_streams(self):
        items = [dict(content_type='video/mp4', bitrate=n,
                      url=f'https://video.twimg.com/{n}x100/file.mp4') for n in (100, 200)]
        items.extend([dict(content_type='video/mp4', url='https://other.com/file.mp4'),
                      dict(content_type='application/x-mpegURL', url='https://video.twimg.com/a.m3u8')])
        media = {'video_info': {'variants': items}}
        clips = variants({'mediaDetails': [{}, media, media]})
        self.assertEqual(len(clips), 2)
        self.assertEqual([c[0] for c in clips[0]], [200, 100])
        self.assertEqual(variants({}), [])


class RobustnessTests(unittest.TestCase):
    def test_missing_fields(self):
        for post in [None, [], {'mediaDetails': None},
                     {'mediaDetails': [None, {'video_info': None},
                                       {'video_info': {'variants': 5}}]}]:
            self.assertEqual(variants(post), [])

    def test_bad_entries_and_duplicate_rates(self):
        url = 'https://video.twimg.com/640x360/clip.mp4'
        good = dict(content_type='video/mp4', url=url)
        items = [None, dict(good, url=None), dict(good, bitrate='unknown'),
                 dict(good, bitrate=900), dict(good, bitrate=500)]
        post = {'mediaDetails': [{'video_info': {'variants': items}}]}
        self.assertEqual(variants(post), [[(900, '640 × 360', url)]])

    def test_local_page_and_download(self):
        import io
        import json
        import threading
        from email.message import Message
        from http.client import HTTPConnection
        from unittest.mock import patch
        from app import Handler, ThreadingHTTPServer, client, downloads

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def request(path):
            conn = HTTPConnection(*server.server_address, timeout=3)
            try:
                conn.request('GET', path, headers={'Host': 'localhost:8765'})
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                return response.read()
            finally:
                conn.close()

        self.assertIn(b'data-mode="local"', request('/'))
        self.assertIn(b'function lookup', request('/clipport.js'))
        item = dict(content_type='video/mp4', url='https://video.twimg.com/a.mp4')
        post = {'mediaDetails': [{'video_info': {'variants': [item]}}]}
        media = io.BytesIO(b'test video bytes')
        media.headers = Message()
        media.headers['Content-Type'] = 'video/mp4'
        with patch.dict(downloads), patch.object(client, 'open', side_effect=[
                io.BytesIO(json.dumps(post).encode()), media]):
            clips = json.loads(request('/lookup?url=https://x.com/test/status/123'))
            self.assertEqual(request(clips[0][0]['href']), b'test video bytes')

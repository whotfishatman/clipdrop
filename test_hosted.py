import io
import json
from email.message import Message
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit
from api.video import app


class HostedTests(TestCase):
    def fetch(self, query, **extra):
        headers = []
        body = app(dict(QUERY_STRING=query, REQUEST_METHOD='GET', **extra),
                   lambda code, values: headers.append((code, dict(values))))
        chunks = list(body)
        self.assertEqual(len(headers), 1)
        return (*headers[0], chunks)

    def test_invalid_and_cross_site(self):
        self.assertEqual(self.fetch('url=https://invalid.example')[0], '400 Bad Request')
        self.assertEqual(self.fetch('', HTTP_SEC_FETCH_SITE='cross-site')[0], '403 Forbidden')

    @patch('api.video.client.open')
    @patch('api.video.resolve')
    def test_stateless_large_stream(self, resolve, get):
        resolve.return_value = ('x-123', [[(900, 'HD', 'https://video.twimg.com/file.mp4')]])
        query = urlencode({'url': 'https://x.com/user/status/123?s=20'})
        status, _, response = self.fetch(query)
        self.assertEqual(status, '200 OK')
        href = json.loads(response[0])[0][0]['href']
        media = io.BytesIO(b'x' * (5 * 1024 * 1024))
        media.headers = Message()
        media.headers['Content-Type'] = 'video/mp4'
        get.return_value = media
        status, headers, chunks = self.fetch(urlsplit(href).query)
        self.assertEqual(status, '200 OK')
        self.assertEqual(headers['Content-Type'], 'video/mp4')
        self.assertEqual(len(chunks), 80)
        self.assertTrue(media.closed)

    @patch('api.video.resolve')
    def test_invalid_quality(self, resolve):
        resolve.return_value = ('x-123', [[(900, 'HD', 'https://video.twimg.com/file.mp4')]])
        self.assertEqual(self.fetch('url=x&clip=0&quality=bogus')[0], '400 Bad Request')

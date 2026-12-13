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

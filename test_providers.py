import json
import unittest
from unittest.mock import patch
from providers import identify, options, thread_media
from app import lookup, downloads


class ProviderTests(unittest.TestCase):
    def test_video_links(self):
        for link in ['youtu.be/abcDefG1234?si=track', 'youtube.com/watch?v=abcDefG1234&list=playlist',
                     'm.youtube.com/shorts/abcDefG1234', 'www.youtube.com/embed/abcDefG1234']:
            self.assertEqual(identify('https://' + link).url, 'https://www.youtube.com/watch?v=abcDefG1234')
        self.assertEqual(identify('https://redd.it/abc123').url,
                         identify('https://old.reddit.com/r/test/comments/abc123/title/').url)
        self.assertEqual(identify('https://threads.net/@hatman/post/ABC-1?x=track').url,
                         'https://www.threads.com/@hatman/post/ABC-1')

    def test_invalid(self):
        for link in ['https://youtube.com/playlist?list=abc', 'https://youtu.be.example.com/abcDefG1234',
                     'https://user@reddit.com/comments/abc', 'file:///etc', 'https://threads.com/@user',
                     'https://127.0.0.1:8765/', 'https://youtube.com/watch?v=bad']:
            with self.assertRaises(ValueError):
                identify(link)

    def test_threads_matches_carousel_only(self):
        url = 'https://media.cdninstagram.com/v.mp4'
        posts = [{'code': 'reply', 'video_versions': [{'url': url + '?reply'}]},
                 {'code': 'ABC', 'carousel_media': [
                     {'video_versions': [{'url': url, 'height': 720}, {'url': url}]},
                     {'video_versions': [{'url': url + '?2'}]}]}]
        html = '<script type="application/json">' + json.dumps(posts) + '</script>'
        clips = thread_media(html, 'ABC')
        self.assertEqual([clip[0][2] for clip in clips], [url, url + '?2'])
        self.assertEqual(len(clips[0]), 1)

    def test_threads_og_video(self):
        html = '<meta property="og:video" content="https://s.fbcdn.net/a.mp4?a=1&amp;b=2">'
        self.assertEqual(thread_media(html, 'ABC')[0][0][2], 'https://s.fbcdn.net/a.mp4?a=1&b=2')
        self.assertFalse(thread_media(html.replace('fbcdn.net', 'fbcdn.net.invalid'), 'ABC'))

    @patch('providers.run')
    def test_audio_and_quality(self, run):
        formats = [{'height': h, 'ext': 'mp4', 'vcodec': 'avc1', 'acodec': 'none'} for h in [360, 720, 720]]
        formats.append({'ext': 'm4a', 'acodec': 'aac', 'vcodec': 'none'})
        run.return_value = json.dumps({'formats': formats})
        with patch.dict(downloads):
            for url in ['https://youtu.be/abcDefG1234', 'https://redd.it/123']:
                choices = lookup(url)[0]
                self.assertEqual([c['label'] for c in choices], ['720p', '360p'])
                job, filename = downloads[choices[0]['href'].split('/')[-1]]
                self.assertIn('+ba[ext=m4a]', job.selector)
                self.assertTrue(filename.endswith('.mp4'))

    @patch('providers.run')
    def test_silent_and_restricted(self, run):
        source = identify('https://redd.it/123')
        item = {'height': 720, 'ext': 'mp4', 'acodec': 'none', 'vcodec': 'avc1'}
        run.return_value = json.dumps({'formats': [item]})
        self.assertIn('silent', options(source)[0][0][1])
        run.return_value = json.dumps({'formats': [dict(item, has_drm=True)]})
        self.assertFalse(options(source))
        run.return_value = '{"is_live":true}'
        with self.assertRaises(ValueError):
            options(source)

import json
import re
import shutil
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


client = build_opener(NoRedirect)
downloads = {}


def post_id(link):
    match = re.fullmatch(
        r'https?://(?:(?:www|mobile|m)\.)?(?:twitter|x)\.com/'
        r'(?:[\w]+|i/web)/status(?:es)?/([0-9]{1,20})(?:/[^?#]*)?(?:[?#].*)?',
        link.strip(), re.I | re.ASCII)
    if not match:
        raise ValueError('Paste a full x.com or twitter.com post link.')
    return match[1]


def variants(post):
    clips = []
    for media in post.get('mediaDetails', []):
        choices = []
        for item in media.get('video_info', {}).get('variants', []):
            url = item.get('url', '')
            if item.get('content_type') != 'video/mp4' or not url.startswith('https://video.twimg.com/'):
                continue
            size = re.search(r'/(\d+x\d+)/', url)
            label = size[1].replace('x', ' × ') if size else 'MP4'
            choices.append((item.get('bitrate', 0), label, url))
        if choices:
            clips.append(sorted(choices, reverse=True))
    return clips


def lookup(link):
    pid = post_id(link)
    with client.open(f'https://cdn.syndication.twimg.com/tweet-result?id={pid}&token=1', timeout=20) as response:
        clips = variants(json.load(response))
    if not clips:
        raise ValueError('No public MP4 found. Check that the post is public and contains a video.')
    result = []
    for number, clip in enumerate(clips, 1):
        options = []
        for rate, label, url in clip:
            key = uuid.uuid4().hex
            if len(downloads) >= 512:
                downloads.pop(next(iter(downloads)), None)
            downloads[key] = (url, f'x-{pid}-{number}-{rate}.mp4')
            options.append(dict(label=label, preview=url, href='/save/' + key))
        result.append(options)
    return result


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data, mime='application/json'):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host') not in ('127.0.0.1:8765', 'localhost:8765'):
            return self.send_error(403)
        path = urlsplit(self.path)
        if path.path == '/':
            return self.reply(200, Path(__file__).with_name('index.html').read_bytes(), 'text/html; charset=utf-8')
        if path.path == '/lookup':
            try:
                result = lookup(parse_qs(path.query).get('url', [''])[0])
            except (OSError, json.JSONDecodeError):
                return self.reply(502, {'error': 'X did not respond. Try again later.'})
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
            return self.reply(200, result)
        item = downloads.get(path.path.removeprefix('/save/'))
        if not item:
            return self.send_error(404, 'Link expired. Find the video again.')
        url, name = item
        try:
            source = client.open(url, timeout=30)
        except OSError:
            return self.send_error(502, 'Download failed. Refresh the post link.')
        with source:
            if source.headers.get_content_type() != 'video/mp4':
                return self.send_error(502, 'Unexpected media type')
            self.send_response(200)
            self.send_header('Content-Type', 'video/mp4')
            self.send_header('Content-Disposition', f'attachment; filename="{name}"')
            if source.headers.get('Content-Length'):
                self.send_header('Content-Length', source.headers['Content-Length'])
            self.end_headers()
            shutil.copyfileobj(source, self.wfile)

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 8765), Handler) as server:
        print('Open http://127.0.0.1:8765')
        server.serve_forever()

import json
import re
import shutil
import uuid
from threading import Lock
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


client = build_opener(NoRedirect)
downloads = {}
cache_lock = Lock()
assets = Path(__file__).with_name('docs')


def post_id(link):
    match = re.fullmatch(
        r'https?://(?:(?:www|mobile|m)\.)?(?:twitter|x)\.com/'
        r'(?:[\w]+|i/web)/status(?:es)?/([0-9]{1,20})(?:/[^?#]*)?(?:[?#].*)?',
        link.strip(), re.I | re.ASCII)
    if not match:
        raise ValueError('Paste a full x.com or twitter.com post link.')
    return match[1]


def objects(value):
    if isinstance(value, list):
        yield from (item for item in value if isinstance(item, dict))


def variants(post):
    clips = []
    if not isinstance(post, dict):
        return clips
    for media in objects(post.get('mediaDetails')):
        info = media.get('video_info')
        if not isinstance(info, dict):
            continue
        choices = {}
        for item in objects(info.get('variants')):
            url = item.get('url')
            if (item.get('content_type') != 'video/mp4' or not isinstance(url, str)
                    or not url.startswith('https://video.twimg.com/')):
                continue
            size = re.search(r'/(\d+x\d+)/', url)
            label = size[1].replace('x', ' × ') if size else 'MP4'
            rate = item.get('bitrate')
            if type(rate) is not int or not 0 <= rate <= 2**63 - 1:
                rate = 0
            if url not in choices or rate > choices[url][0]:
                choices[url] = (rate, label, url)
        if choices:
            clips.append(sorted(choices.values(), reverse=True))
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
            with cache_lock:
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
            page = (assets / 'index.html').read_bytes()
            page = page.replace(b'data-mode="pages"', b'data-mode="local"')
            page = page.replace(b'Post IDs are sent to FxTwitter.', b'Post IDs are sent directly to X.')
            return self.reply(200, page, 'text/html; charset=utf-8')
        if path.path == '/clipdrop.js':
            return self.reply(200, (assets / 'clipdrop.js').read_bytes(), 'text/javascript; charset=utf-8')
        if path.path == '/lookup':
            try:
                result = lookup(parse_qs(path.query).get('url', [''])[0])
            except (OSError, HTTPException, UnicodeError, json.JSONDecodeError):
                return self.reply(502, {'error': 'X did not respond. Try again later.'})
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
            return self.reply(200, result)
        with cache_lock:
            item = downloads.get(path.path[6:]) if path.path.startswith('/save/') else None
        if not item:
            return self.send_error(404, 'Link expired. Find the video again.')
        url, name = item
        try:
            source = client.open(url, timeout=30)
        except (OSError, HTTPException):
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
            try:
                shutil.copyfileobj(source, self.wfile)
            except (OSError, HTTPException):
                self.close_connection = True

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 8765), Handler) as server:
        print('Open http://127.0.0.1:8765')
        server.serve_forever()

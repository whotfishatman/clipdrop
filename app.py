import json
import re
import shutil
import uuid
import tempfile
from urllib.error import HTTPError
from urllib.parse import urljoin
import providers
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


def thread_clips(source):
    url = source.url
    for _ in range(4):
        try:
            with client.open(url, timeout=15) as response:
                html = response.read(10 * 1024 * 1024).decode('utf-8', 'replace')
                return providers.thread_media(html, source.key)
        except HTTPError as error:
            if error.code not in (301, 302, 303, 307, 308):
                raise
            target = providers.identify(urljoin(url, error.headers.get('Location', '')))
            if not target or target.site != 'Threads' or target.key != source.key:
                break
            url = target.url
    raise ValueError('Open Threads and copy the full public post link.')


def resolve(link):
    source = providers.identify(link)
    if source and source.site == 'RedditShare':
        try:
            with client.open(source.url, timeout=12):
                target = None
        except HTTPError as error:
            if error.code not in (301, 302, 303, 307, 308):
                raise
            target = providers.identify(urljoin(source.url, error.headers.get('Location', '')))
        if not target or target.site != 'Reddit':
            raise ValueError('Open Reddit and copy the full comments URL.')
        source = target
    if source is None:
        pid = post_id(link)
        with client.open(f'https://cdn.syndication.twimg.com/tweet-result?id={pid}&token=1', timeout=20) as response:
            clips = variants(json.load(response))
        prefix = 'x-' + pid
    else:
        clips = thread_clips(source) if source.site == 'Threads' else providers.options(source)
        prefix = source.site.lower() + '-' + source.key
    if not clips:
        raise ValueError('No public MP4 found. Private posts and login-only videos are unsupported.')
    return prefix, clips


def lookup(link):
    prefix, clips = resolve(link)
    result = []
    for number, clip in enumerate(clips, 1):
        options = []
        for rate, label, url in clip:
            key = uuid.uuid4().hex
            with cache_lock:
                if len(downloads) >= 512:
                    downloads.pop(next(iter(downloads)), None)
                downloads[key] = (url, f'{prefix}-{number}-{rate}.mp4')
            option = dict(label=label, href='/save/' + key)
            if isinstance(url, providers.Job):
                option.update(original=url.source.url, site=url.source.site)
            else:
                option.update(preview=url)
            options.append(option)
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
        if path.path != '/' and self.headers.get('Sec-Fetch-Site') == 'cross-site':
            return self.send_error(403)
        if path.path == '/':
            page = (assets / 'index.html').read_bytes()
            page = page.replace(b'data-mode="pages"', b'data-mode="local"')
            page = page.replace(b'X previews use FxTwitter. Other links are processed by Clipport.', b'Public links are resolved through their respective platforms.')
            return self.reply(200, page, 'text/html; charset=utf-8')
        if path.path == '/clipport.svg':
            return self.reply(200, (assets / 'clipport.svg').read_bytes(), 'image/svg+xml')
        if path.path == '/clipport.js':
            return self.reply(200, (assets / 'clipport.js').read_bytes(), 'text/javascript; charset=utf-8')
        if path.path == '/lookup':
            try:
                result = lookup(parse_qs(path.query).get('url', [''])[0])
            except (OSError, HTTPException, UnicodeError, json.JSONDecodeError):
                return self.reply(502, {'error': 'The platform did not respond. Try again later.'})
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
            return self.reply(200, result)
        with cache_lock:
            item = downloads.get(path.path[6:]) if path.path.startswith('/save/') else None
        if not item:
            return self.send_error(404, 'Link expired. Find the video again.')
        url, name = item
        if isinstance(url, providers.Job):
            with tempfile.TemporaryDirectory(prefix='clipport-') as directory:
                try:
                    path = providers.prepare(url, directory)
                except ValueError as error:
                    return self.send_error(502, str(error))
                except OSError:
                    return self.send_error(502, 'Check FFmpeg and available disk space.')
                with path.open('rb') as media:
                    return self.stream(media, name, path.stat().st_size)
        try:
            source = client.open(url, timeout=30)
        except (OSError, HTTPException):
            return self.send_error(502, 'Download failed. Refresh the post link.')
        with source:
            if source.headers.get_content_type() != 'video/mp4':
                return self.send_error(502, 'Unexpected media type')
            self.stream(source, name, source.headers.get('Content-Length'))

    def stream(self, source, name, size):
        self.send_response(200)
        self.send_header('Content-Type', 'video/mp4')
        self.send_header('Content-Disposition', f'attachment; filename="{name}"')
        self.send_header('Cache-Control', 'no-store')
        if size:
            self.send_header('Content-Length', str(size))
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

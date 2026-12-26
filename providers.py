"""Local public-video providers. Never pass an arbitrary input URL to a downloader."""
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import parse_qs, urlsplit


@dataclass(frozen=True)
class Source:
    site: str
    key: str
    url: str


def identify(link):
    parts = urlsplit(link.strip())
    host = re.sub(r'^(?:www|m|mobile|old)\.', '', parts.netloc.lower())
    path = parts.path.rstrip('/')
    if parts.scheme not in ('https', 'http'):
        raise ValueError('Paste a full public video URL.')
    if host in ('x.com', 'twitter.com'):
        return None  # Use the existing X parser and syndication client.
    if host in ('youtube.com', 'youtu.be'):
        key = path[1:]
        if host == 'youtube.com':
            match = re.fullmatch(r'/(?:shorts|embed|live)/([\w-]+)', path)
            key = match[1] if match else ''
            if path == '/watch':
                key = parse_qs(parts.query).get('v', [''])[0]
        if re.fullmatch(r'[\w-]{11}', key, re.ASCII):
            return Source('YouTube', key, 'https://www.youtube.com/watch?v=' + key)
    if host in ('reddit.com', 'redd.it'):
        pattern = r'/([A-Za-z0-9]+)' if host == 'redd.it' else (
            r'/(?:(?:r|user)/[\w-]+/)?comments/([A-Za-z0-9]+)(?:/.*)?')
        match = re.fullmatch(pattern, path)
        if host == 'reddit.com' and re.fullmatch(r'/r/[\w-]+/s/[a-zA-Z0-9]+', path, re.ASCII):
            return Source('RedditShare', path.rsplit('/', 1)[1], 'https://www.reddit.com' + path)
        if match:
            return Source('Reddit', match[1], 'https://www.reddit.com/comments/' + match[1])
    if host in ('threads.net', 'threads.com'):
        match = re.fullmatch(r'/(?:@[\w.]+/post|t)/([\w-]+)', path, re.ASCII)
        if match:
            return Source('Threads', match[1], 'https://www.threads.com' + path)
    raise ValueError('Use a YouTube video, Reddit comments link, X post or Threads post.')


class PublicPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = []
        self.scripts = []
        self.json_script = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta' and attrs.get('property') in ('og:video', 'og:video:url', 'og:video:secure_url'):
            self.meta.append({'url': attrs.get('content')})
        if tag == 'script':
            self.json_script = attrs.get('type') == 'application/json'

    def handle_endtag(self, tag):
        if tag == 'script':
            self.json_script = False

    def handle_data(self, data):
        if self.json_script:
            try:
                self.scripts.append(json.loads(data))
            except (ValueError, RecursionError):
                pass


def thread_media(html, key):
    page = PublicPage()
    page.feed(html)
    stack = page.scripts
    groups = []
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
        elif isinstance(node, dict):
            if node.get('code') == key:
                media = node.get('carousel_media') or [node]
                if isinstance(media, list):
                    groups.extend(m.get('video_versions') for m in media if isinstance(m, dict))
            stack.extend(node.values())
    clips = []
    seen = set()
    for group in groups + [page.meta]:
        if clips and group is page.meta:
            break
        choices = []
        for item in group if isinstance(group, list) else []:
            url = item.get('url') if isinstance(item, dict) else None
            if not isinstance(url, str) or url in seen or not re.match(
                    r'^https://(?:[a-zA-Z0-9-]+\.)+(?:cdninstagram\.com|fbcdn\.net|threads\.com)/', url):
                continue
            seen.add(url)
            height = item.get('height')
            height = height if type(height) is int and 0 < height <= 16384 else 0
            choices.append((height, f'{height}p' if height else 'MP4', url))
        if choices:
            clips.append(sorted(choices, reverse=True))
    return clips


@dataclass(frozen=True)
class Job:
    source: Source
    selector: str


slots = BoundedSemaphore(2)


def run(source, args, timeout):
    binaries = []
    if not shutil.which('ffmpeg'):
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            binaries.extend(['--ffmpeg-location', get_ffmpeg_exe()])
        except (ImportError, RuntimeError):
            raise ValueError('FFmpeg is unavailable on the server.') from None
    if source.site == 'YouTube':
        from importlib.util import find_spec
        package = find_spec('nodejs_wheel')
        if package and package.submodule_search_locations:
            root = Path(next(iter(package.submodule_search_locations)))
            node = root / ('node.exe' if os.name == 'nt' else 'bin/node')
            if node.is_file():
                binaries.extend(['--js-runtimes', f'node:{node}'])
    if not slots.acquire(blocking=False):
        raise ValueError('Two transfers are active. Try again in a moment.')
    try:
        command = [sys.executable, '-m', 'yt_dlp', '--ignore-config', '--no-plugin-dirs',
                   '--use-extractors', source.site.lower() + '$', '--no-playlist',
                   '--match-filter', '!is_live', '--socket-timeout', '12', '--retries', '1',
                   '--no-progress', '--no-cache-dir', *binaries, *args, '--', source.url]
        if os.getenv('SSL_CERT_FILE'):
            command[3:3] = ['--compat-options', 'no-certifi']
        env = os.environ.copy()
        if env.get('VERCEL'):
            env['PYTHONPATH'] = os.pathsep.join(sys.path)
        result = subprocess.run(command, capture_output=True, timeout=timeout, env=env)
        if result.returncode:
            if b'No module named yt_dlp' in result.stderr:
                raise ValueError('Install the packages in requirements.txt and restart Clipport.')
            if b'authentication is required' in result.stderr or b'Sign in' in result.stderr:
                raise ValueError(f'{source.site} requires sign-in for this request. Only public access is supported.')
            raise ValueError(f'{source.site} could not provide a public MP4. Check the link or update yt-dlp.')
        return result.stdout
    except subprocess.TimeoutExpired:
        raise ValueError(f'{source.site} timed out. Please try again.') from None
    finally:
        slots.release()


def options(source):
    raw = run(source, ['--dump-single-json', '--skip-download'], 60)
    if not raw.strip():
        raise ValueError('Live streams are unsupported.')
    info = json.loads(raw)
    if not isinstance(info, dict) or info.get('is_live') or info.get('_type') == 'playlist':
        raise ValueError('Choose a single recorded video.')
    formats = info.get('formats')
    if not isinstance(formats, list):
        raise ValueError('No downloadable video found.')
    formats = [f for f in formats if isinstance(f, dict) and not f.get('has_drm')]
    has_m4a = any(f.get('ext') == 'm4a' and f.get('vcodec') == 'none' for f in formats)
    audio = any(f.get('acodec') not in (None, 'none') for f in formats)
    heights = {f['height'] for f in formats if f.get('ext') == 'mp4'
               and f.get('vcodec') != 'none' and type(f.get('height')) is int and f['height'] > 0}
    choices = []
    for h in sorted(heights, reverse=True):
        video = f'[ext=mp4][height={h}]'
        selector = f'bv{video}+ba[ext=m4a]/b{video}'
        if not audio:
            selector = f'bv*{video}'
        elif not has_m4a and not any(
                f.get('height') == h and f.get('ext') == 'mp4' and
                f.get('acodec') not in (None, 'none') for f in formats):
            continue
        choices.append((h, f'{h}p' + ('' if audio else ' · silent'), Job(source, selector)))
    return [choices] if choices else []


def prepare(job, directory, hosted=False):
    template = str(Path(directory) / 'clip.%(ext)s')
    run(job.source, ['-f', job.selector, '--merge-output-format', 'mp4',
                     '--max-filesize', '96M' if hosted else '2G', '-o', template], 165 if hosted else 900)
    path = Path(directory) / 'clip.mp4'
    if not path.is_file() or not path.stat().st_size:
        raise ValueError('Could not prepare the MP4. Try a lower resolution.')
    return path

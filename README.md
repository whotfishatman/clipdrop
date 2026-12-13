# Clipdrop by Hatman

Download MP4 videos from public Twitter and X posts. Preview each clip, pick a resolution and save the original stream without re-encoding.

Run `python3 app.py` with Python 3.10+ and open http://127.0.0.1:8765 in your browser. No packages or API keys are needed. Stop with Ctrl+C.

This is a local app. It sends the numeric post ID to X's public syndication endpoint and fetches media from video.twimg.com. Download links are kept in memory until eviction or restart. X may change its endpoint or restrict access. Private posts and HLS-only streams are unsupported. Only download content you have permission to save.

Run offline tests with `python3 -m unittest`.

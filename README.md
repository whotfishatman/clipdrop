<div align="center">

<a href="https://clipport-pi.vercel.app/"><img src="art/cover.png" alt="Clipport by Hatman. One link. Four platforms. X, YouTube, Reddit and Threads." width="100%"></a>

<br><br>

**[Open Clipport ↗](https://clipport-pi.vercel.app/)** &nbsp; · &nbsp; [Supported links](#supported-links) &nbsp; · &nbsp; [Deploy your own](#deploy-your-own) &nbsp; · &nbsp; [Report an issue](https://github.com/whotfishatman/clipdrop/issues)

</div>

## Save a public video in three steps

Clipport turns a public post link into an MP4 you can save from your phone or computer. You don’t need an account, browser extension or local server.

| 01 &nbsp; Paste | 02 &nbsp; Choose | 03 &nbsp; Save |
| --- | --- | --- |
| Copy a video link and select **Find video**. | Pick a clip and resolution. The highest available quality appears first. | Select **Download MP4**. If the audio is separate, Clipport combines it with the video first. |

## Supported links

| Platform | Paste a link like this | What to expect |
| --- | --- | --- |
| **X / Twitter** | `x.com/user/status/…` | Preview and save individual clips from a multi-video post. |
| **YouTube** | `youtu.be/…` or `youtube.com/shorts/…` | Pick an available resolution for a single recorded video. Watch and embed links also work. |
| **Reddit** | `reddit.com/r/…/comments/…` or `redd.it/…` | Save native Reddit videos. A **silent** label means no audio track was detected. |
| **Threads** | `threads.com/@user/post/…` | Save videos exposed by the public post, including carousel items. Older threads.net links are accepted. |

> [!NOTE]
> A video that plays in your signed-in browser may be unavailable to Clipport. Sign-in requirements, regional restrictions and provider rate limits can block a download. Private, protected and live streams are unsupported. Only download media you have permission to save.

## How it works

The browser identifies the platform. X previews use FxTwitter with the post ID and load media from X. If that lookup fails, the hosted app can query X directly. Other links go to a Python function on Vercel.

| Component | Responsibility |
| --- | --- |
| [Web interface](docs/clipport.js) | Link detection, quality selection, preview and browser downloads |
| [Video API](api/video.py) | Resolves each request independently and streams MP4 chunks to the browser |
| [Providers](providers.py) | Validates links, reads Threads metadata and uses yt-dlp for YouTube and Reddit |
| [FFmpeg](https://ffmpeg.org/) | Combines compatible audio and video tracks in temporary storage |

<details>
<summary><strong>Privacy and download limits</strong></summary>

Clipport has no account database or download history. Request URLs can appear in hosting logs. Temporary media files are removed after the transfer. Avoid sharing private links or links containing credentials.

For hosted YouTube and Reddit downloads, yt-dlp applies a 96 MiB limit per source stream. Large transfers can also exceed the function time limit. Try a lower resolution if a download fails. For browser-only X downloads, use **Open video** if your browser cannot save the file directly.

</details>

<details>
<summary><strong>Why is my download unavailable?</strong></summary>

- **YouTube or Reddit asks for sign-in.** The platform restricted anonymous access from the server. Clipport does not accept passwords or session cookies.
- **A Reddit share link fails.** Open the post and copy its full comments URL.
- **A Threads post has no MP4.** Some public pages omit video metadata.
- **A quality option expired.** Select **Find video** again to refresh the list.

</details>

## Deploy your own

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fwhotfishatman%2Fclipdrop)

Import the repository root. [vercel.json](vercel.json) serves the static interface from `docs/` and the Python endpoint at `/api/video`. Keep the repository root as the project directory so Vercel can include both parts. Review function usage and configure rate limits before sharing a public deployment.

<details>
<summary><strong>Developer setup and offline tests</strong></summary>

Use Python 3.12 and Node.js 22 or newer. From the repository root, run the following commands on macOS or Linux.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
node --test test_pages.js
python app.py
```

Open [localhost:8765](http://127.0.0.1:8765) for the standalone development server. The tests simulate upstream responses. Run `vercel dev` to exercise the hosted API routes locally.

</details>

---

<div align="center">

Built by **[Hatman](https://github.com/whotfishatman)** &nbsp; · &nbsp; [X](https://x.com/WhoTFIsHatman) &nbsp; · &nbsp; [Medium](https://medium.com/@whotfishatman) &nbsp; · &nbsp; [Buy me a coffee](https://buymeacoffee.com/whotfishatman)

</div>

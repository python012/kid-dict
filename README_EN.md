# 📖 Kid Dict · Local Edition

[简体中文](README.md) | **English**

A minimalist English-Chinese dictionary that runs in your browser — ad-free, fully offline, and millisecond-fast. Data comes from the open-source [ECDICT](https://github.com/skywind3000/ECDICT) project (770,000+ entries, MIT license).

<p align="center">
  <img src="shots/word.png" width="760" alt="Kid Dict interface preview">
</p>

## For Parents: A Big-Screen Dictionary to Share with Kids

This is a great little dictionary for **parents to quickly look up words for their kids on a large local computer monitor**:

- **Big-screen friendly**: single centered column with large bold Chinese definitions, comfortable to read together on a living-room PC or at a desk; `A+` / `A−` let you zoom the text even larger for farther viewing.
- **Instant and always ready**: runs locally with millisecond lookups, so there is no waiting for ads or loading when a child asks "What does this word mean?" It works offline and never shows unrelated content or ads.
- **Authentic UK/US pronunciation**: British and American IPA phonetics are listed separately; one click on "英式发音" or "美式发音" plays offline neural TTS, so parents do not need to demonstrate the pronunciation themselves.
- **One-click verification**: jump to Cambridge Dictionary or Bing Dictionary to compare authoritative definitions and examples (each link carries its site icon for easy recognition).
- **Safe for kids**: history and favorites stay only in this computer's browser, with no network upload and no data collection; they can be cleared at any time.
- **Ready in one step**: open `http://127.0.0.1:8765/` in a browser and press `F11` (or `⌃⌘F` on macOS) for full screen — a clean big-screen dictionary.

Great for: looking up new words while reading picture books or doing English homework together, listening to pronunciation before bed, and reviewing the day's words from the lookup history.

## Features

- **1–2 ms lookups**: pure Python standard-library backend with zero third-party dependencies, fully offline, no ads, no network calls, no data collection
- **Authoritative UK / US IPA phonetics**: fixes 100,000+ corrupted upstream phonetic entries and uses modern IPA aligned with Oxford / Cambridge, clearly displayed for both accents
- **Offline neural TTS**: built on [Kokoro-82M](https://github.com/hexgrad/kokoro) (Apache-2.0, CPU inference), with one-click authentic American (`af_heart`) and British (`bf_emma`) pronunciation
- **Live autocomplete & typo tolerance**: instant suggestions while typing, plus smart spelling correction (`recieve` → did you mean `receive`)
- **Chinese reverse lookup**: type 「家」 and press Enter to see home / family / furniture… re-ranked by sense
- **Full entry view**: phonetics, large Chinese definitions, part-of-speech tags, English definitions, exam tags (Zhongkao / Gaokao / CET-4/6 / Postgraduate / IELTS, etc.), Collins stars, inflected forms (click dashed words to jump), and one-click links to verify the entry on Cambridge Dictionary / Bing Dictionary (with site icons)
- **History & favorites**: right-top drawer with full lookup history, bottom pagination, hover-to-delete single items, and clear-all confirmation; ⭐ favorites and history are stored locally in the browser
- **Learning-friendly UI**: `A+ / A−` font scaling with persistence, and 🌙 day/night themes

## Quick Start

Supports **macOS / Linux / Windows / Docker**. The core dictionary service is pure Python 3.7+ standard library and requires no database server.

### Option 1: Homebrew (recommended for macOS 🌟)

The package ships with a pre-built, fully indexed and cleaned database:

```bash
brew install python012/tap/kid-dict
kid-dict
```

### Option 2: Docker (recommended for cross-platform / NAS 🐳)

The image ships with the complete dictionary database and local neural TTS, so no local Python environment is needed:

```bash
docker run -d --name kid-dict \
  -p 8765:8765 \
  -v kid-dict-tts-cache:/app/data/tts-cache \
  --restart unless-stopped \
  ghcr.io/python012/kid-dict:latest
```

Or use the included Compose file: `docker compose up -d`.

Open <http://127.0.0.1:8765/> (for NAS deployment use `http://<NAS-IP>:8765/`) and start looking up words.

### Option 3: Run from source

```bash
# 1. Download the dictionary data (about 63 MB, not included in the repo)
mkdir -p data
curl -L -o data/ecdict.csv \
  https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv

# 2. Start the service (first run builds and cleans the database in ~6 seconds)
./run.sh
```

- **Linux**: just run `./run.sh`; systemd socket activation templates are also provided in `packaging/linux/`.
- **Windows**: double-click **`启动小小词典.bat`**; for offline neural TTS, also double-click **`安装发音包.bat`**.
- **macOS**: double-click **`安装自动启动.command`** to configure launchd on-demand startup; for neural TTS, double-click **`安装发音包.command`**.

Then open <http://127.0.0.1:8765/> in your browser.

### Offline Neural TTS:

On macOS double-click `安装发音包.command` (on Windows double-click `安装发音包.bat`), or simply use the Docker image — it already includes the offline [Kokoro-82M](https://github.com/hexgrad/kokoro) UK/US voice models. Click **英式发音** (British) or **美式发音** (American) for natural pronunciation.

## More

Options, LAN access for iPad/mobile, TTS voices, rebuilding the database, and troubleshooting → **[详细说明.md](详细说明.md)** (Chinese documentation)

## License & Credits

Code is open-sourced under the **MIT** license; see [LICENSE](LICENSE).

- Dictionary data: [ECDICT](https://github.com/skywind3000/ECDICT) (MIT) — data files are not committed to the repo
- TTS model: [Kokoro-82M](https://github.com/hexgrad/kokoro) (Apache-2.0) — model weights are not committed to the repo

**Design collaboration**: **reedx** × **DeepSeek V4.1 Flash 1017**

Architecture, interaction, visuals, and implementation were designed jointly by the author and DeepSeek V4.1 Flash 1017; all decisions were made by the author.

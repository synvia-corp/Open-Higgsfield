# Open Higgsfield

An open-source AI creative studio (image, video, audio, agent and production studios) that runs on your own computer. Your creations and files stay with you,
and models are called with your own API key — [VideoRouter](https://videorouter.sh) by default, with Seedance,
Kling, Veo, MiniMax, Wan, FLUX, Seedream and many more.

## Showcase

**Create images** with GPT Image, FLUX, Seedream and more:

![Creating an image from a prompt](docs/showcase-image.jpg)

**Create videos** with MiniMax, Seedance, Kling, Veo and more:

![Creating a video from a prompt](docs/showcase-video.jpg)

## Quick start

Requires Python 3.9 or newer. Faceless Studio and pet lip-sync songs also need [ffmpeg](https://ffmpeg.org) on your PATH
(`brew install ffmpeg`, or your system's package).

```bash
git clone https://github.com/synvia-corp/Open-Higgsfield.git
cd Open-Higgsfield
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:8787 and look around. There is no sign-in. The first time you generate with a cloud model, the app opens
**Settings** for your API key ([create one](https://videorouter.sh/api-keys)); generations are billed to it.

## What you can do

- **Video:** text, image and reference to video; edit, extend, upscale; motion control; remix (put the person or
  object from your photos into a clip); lip sync (a photo that talks or sings, for people and pets); face swap
  (only with faces you have the right to use)
- **Image:** text to image, edit with reference images, upscale
- **Audio:** text to speech, voice cloning, voice changer (a recording, or your microphone live), music
- **AI Agent:** describe what you want; it plans, asks you to confirm, then generates. Pick a Skill for a guided flow
- **Studios:** Ads (product and presenter ads), Marketing (ready-to-post content), Shorts (short videos from presets),
  Faceless (narrated, illustrated channel videos)
- **Assets:** every picture and video, searchable; **My Drive** for your own files and folders; your cloned **Voices**

## Local models

Pictures can also be made on your own computer: free, no API key, nothing is uploaded. Install the engine
([stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp)), which is compiled on your machine and takes about
10 minutes (you need a C++ compiler; on a Mac, `xcode-select --install`):

```bash
CMAKE_ARGS="-DSD_METAL=ON" pip install -r requirements-local.txt   # Mac with Apple silicon
CMAKE_ARGS="-DSD_CUDA=ON" pip install -r requirements-local.txt    # NVIDIA, with the CUDA toolkit installed (`nvcc --version` must work)
```

Restart the app, pick **Z-Image Turbo (local)** on the Image page and press **Download** (6.7 GB, once). The files go
to `./models`; set `MODELS_DIR` to keep them elsewhere. Local models make pictures from text only for now.

## Your data

Everything is in `./data`: a SQLite index and the files themselves. Results are downloaded as soon as they are
ready, so they do not expire. Unfinished videos are collected while the app is running. Back up or move your
library by copying that folder.

When you use a local file as a reference, or clone or change a voice, it is sent to your API provider for that
request. Deleting a cloned voice removes it from this app; the provider's API offers no way to delete the clone
itself. Live voice changer sessions are not saved to the library.

The AI Agent and the studios can spend several generations for one request (a prompt writer, narration, many
pictures). The Agent asks before it generates; the studios show an estimate where one is available.

## Adding an API provider

Add one module to `providers/` that defines `provider = YourProvider()`. `providers/base.py` lists what it has to
do, and `providers/videorouter.py` is a complete example. With more than one provider, the key screen shows a
picker.

## Configuration

Environment variables, all optional (see `.env.example`):

| Variable | Default | |
|---|---|---|
| `VIDEOROUTER_API_KEY` | | Use this key instead of asking in the browser |
| `VIDEOROUTER_BASE_URL` | `https://videorouter.sh` | API server |
| `PORT` | `8787` | |
| `HOST` | `127.0.0.1` | Address to listen on |
| `DATA_DIR` | `./data` | Where your library is kept |
| `MODELS_DIR` | `./models` | Where local model files are kept |

This app is made for one person on their own computer. It has no user accounts: **anyone who can reach it can
see the library**, and can spend your credits if `VIDEOROUTER_API_KEY` is set. Do not put it on a public address
without your own sign-in in front of it.

The model lists in `providers/videorouter_*.json` are snapshots; new models appear when they are updated.

## License

[MIT](LICENSE). This is an independent project. It is not affiliated with, endorsed by or connected to
Higgsfield.

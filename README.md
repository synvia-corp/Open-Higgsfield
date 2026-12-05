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

## Run models on your own GPU

| | Image: Z-Image Turbo | Video: MiniMax H3 |
|---|---|---|
| Runs in | Open Higgsfield itself | [ComfyUI](https://github.com/Comfy-Org/ComfyUI), a separate app. **Open Higgsfield cannot connect to it yet** |
| GPU we tested | RTX A4000 16 GB | L40S 48 GB; RTX 5090 32 GB with an older ComfyUI |
| Download | 6.7 GB | about 42 GB |
| License | Apache-2.0 | [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE), **with excluded countries** (see below) |

Running a model yourself needs no API key.

### Image: Z-Image Turbo on your own computer

You need Python 3.9 or newer and a C++ compiler (on a Mac, `xcode-select --install`; on Linux, `g++`).

1. Follow the [Quick start](#quick-start) up to `pip install -r requirements.txt`.
2. Install the engine ([stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp)). It is compiled on your
   machine, which takes about 10 minutes:

   ```bash
   CMAKE_ARGS="-DSD_METAL=ON" pip install -r requirements-local.txt   # Mac with Apple silicon
   CMAKE_ARGS="-DSD_CUDA=ON" pip install -r requirements-local.txt    # NVIDIA, with the CUDA toolkit installed
   ```

3. Start the app with `python app.py` and open http://localhost:8787.
4. On the Image page, open the model list and pick **z-image-turbo** (type `local` to find models that can run on your
   computer). **This computer** is one of its hosts, next to the cloud ones, and is chosen first once the engine is
   installed. Press **Download** (once). The files go to `./models`; set `MODELS_DIR` to keep them elsewhere. An
   interrupted download continues where it stopped. To use a cloud host instead, pick it in the same list.

   ![Choosing a host for z-image-turbo: this computer or a cloud provider](docs/local-model-hosts.jpg)

5. Write a prompt and generate.

### Image: Z-Image Turbo on a rented RunPod GPU

1. Add your SSH public key in your [RunPod](https://www.runpod.io) account settings.
2. Create a pod:
   - GPU: RTX A4000 16 GB (US$0.25 per hour on Secure Cloud in December 2026)
   - Image: `runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04` (it has the CUDA compiler)
   - Container disk: 40 GB
   - Expose TCP port 22. Do **not** expose port 8787
3. Connect with the "SSH over exposed TCP" command from the pod page, adding a tunnel for the app:

   ```bash
   ssh -L 8787:127.0.0.1:8787 root@<pod-ip> -p <ssh-port> -i ~/.ssh/id_ed25519
   ```

4. On the pod:

   ```bash
   git clone https://github.com/synvia-corp/Open-Higgsfield.git
   cd Open-Higgsfield
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   export PATH=/usr/local/cuda/bin:$PATH      # without this the build cannot find the CUDA compiler
   nvcc --version                             # must print a version
   CMAKE_ARGS="-DSD_CUDA=ON" pip install -r requirements-local.txt
   python app.py
   ```

5. Open http://localhost:8787 **on your own computer**, then download the model and generate as above.
6. When you are done, copy your results and **terminate** the pod. It is billed while it exists, and terminating
   deletes everything on it:

   ```bash
   scp -r -P <ssh-port> root@<pod-ip>:Open-Higgsfield/data ./runpod-results   # run on your own computer
   ```

What we measured on that pod: engine build 8.5 minutes, model download 70 seconds, one picture about 30 seconds
(including loading the model), peak graphics memory 4.6 GB for one 1024x1024 picture.

Good to know:

- Text to image only. No reference pictures, editing or upscaling.
- The studios and the AI Agent do not use local models.
- Lettering inside a picture can be misspelled.
- One request is generated at a time, and the model is loaded again for each request.
- Not tested yet: generating on a Mac, Windows, AMD, and cards with 8 GB or less.

### Video: MiniMax H3 with ComfyUI

**Read the license first.** The [MiniMax H3 Community License](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE)
is not an open-source license. As published on 2 August 2026:

- It **excludes the United States, the European Union, the United Kingdom and the Republic of Korea**. It does not
  permit using the model **or its outputs** there; MiniMax asks people in those places to contact them for a license.
- Products with more than US$20 million in yearly revenue need written authorization.
- Commercial products must prominently display "MiniMax H3".
- Outputs may not be used to improve other AI models.

Check the current text yourself. If it does not cover you, do not follow these steps; use a hosted API that offers
H3 instead.

**Hardware.** One RTX 5090 (32 GB). We suggest at least 64 GB of system memory and 120 GB of disk: in our test an
80 GB disk was nearly full, and the ComfyUI process died during a large job in a container limited to about 43 GB of
memory (probably the cause, not confirmed).

**Steps** (on your own Linux machine with an NVIDIA GPU, or on a RunPod pod with
`runpod/pytorch:2.8.0-py3.11-cuda12.8.1-cudnn-devel-ubuntu22.04`, TCP port 22 exposed). The NVIDIA driver must support
CUDA 13 (version 580 or newer; on RunPod, filter hosts by CUDA version 13.0):

1. Install ComfyUI in its own environment, with a PyTorch built for CUDA 13:

   ```bash
   git clone https://github.com/Comfy-Org/ComfyUI.git
   cd ComfyUI
   python3 -m venv .venv && . .venv/bin/activate
   pip install torch==2.14.1 torchvision==0.29.1 torchaudio==2.11.0 --index-url https://download.pytorch.org/whl/cu130
   pip install -r requirements.txt
   pip install -U huggingface_hub
   python -c "import torch; assert torch.cuda.is_available() and hasattr(torch, 'float4_e2m1fn_x2'); print('ok')"
   ```

2. Download the files for text-to-video and image-to-video (about 42 GB; do not clone the whole repository):

   ```bash
   hf download Comfy-Org/MiniMax-H3 \
     diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors \
     text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors \
     vae/minimax_h3_video_vae_int8_convrot.safetensors \
     vae/minimax_h3_audio_vae_fp32.safetensors \
     loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors \
     --local-dir models
   ```

3. Start ComfyUI, listening on this machine only:

   ```bash
   python main.py --listen 127.0.0.1 --port 8188
   ```

4. On a pod, open a tunnel from your computer:
   `ssh -L 8188:127.0.0.1:8188 root@<pod-ip> -p <ssh-port> -i ~/.ssh/id_ed25519`
5. Open one of these links (the first load can take a minute or two through a tunnel):
   - Text to video: http://localhost:8188/?template=video_minimax_h3_t2v&source=default
   - Image to video: http://localhost:8188/?template=video_minimax_h3_i2v&source=default (choose your picture in
     **Load Image**)

   You can also pick them in the template library. Do not pick the H3 templates marked **API**: they call a paid cloud
   service instead of your GPU.
6. Write your prompt and press **Run**. The settings that matter:
   - `duration`: length in seconds (default 5, which gives 124 frames at 24 fps; the trained range is about 5 to 15).
   - **Resolution Selector** → `megapixels`: the default 0.4 gives 864x480 at 16:9; 0.98 gives the model's native
     1344x768.
   - `turbo_mode`: 8 steps instead of 20, with some loss in motion and sound quality.
7. The video, with sound, is saved under `output/video/`. Copy it, then terminate the pod.

What we measured in December 2026 (ComfyUI 0.47.0, L40S, 5-second videos, text to video):

| Size | Steps | Time |
|---|---|---|
| 864x480 (template default) | 20 | 2 minutes, including loading the model |
| 1344x768 | 8 (`turbo_mode`) | 2 minutes 50 seconds, including loading the model |
| 1344x768 | 20 | 5 minutes 20 seconds |

The two 1344x768 runs used `python main.py ... --reserve-vram 14` to leave about the memory of a 32 GB card; graphics
memory peaked at about 32 GB. On a real RTX 5090 (September 2026, older ComfyUI), a 10-second 1344x768 video took
21.5 minutes at 20 steps.

Good to know:

- **Use PyTorch built for CUDA 13.** With a CUDA 12.8 build, current ComfyUI warns "Performance will be terrible" and
  turns off its fast kernels.
- **A job can report success and produce nothing.** With PyTorch older than 2.8, ComfyUI marked the request
  successful but wrote no video. Look at the server log and the `output/` folder.
- Long runs of large jobs may need ComfyUI restarted between them.
- RTX 5090 pods are often out of stock. Another card with 32 GB or more also works.
- ComfyUI has no sign-in. Never expose port 8188 to the internet.
- Reference-to-video uses different files and was not tested; see
  [ComfyUI's H3 guide](https://docs.comfy.org/tutorials/video/minimax/minimax-h3-native).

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

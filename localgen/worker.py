"""Makes the pictures for one request, then exits and gives the memory back.

`python -m localgen.worker` reads the job as JSON on stdin and writes PNG files into `job["out"]`.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from stable_diffusion_cpp import StableDiffusion


def main() -> None:
    job = json.load(sys.stdin)
    # Weights wait in main memory and the picture is decoded in tiles: a third of the graphics memory, a bit slower
    engine = StableDiffusion(**job["files"], diffusion_flash_attn=True, offload_params_to_cpu=True, verbose=False)
    pictures = engine.generate_image(
        prompt=job["prompt"], width=job["width"], height=job["height"], batch_count=job["count"],
        sample_steps=job["steps"], cfg_scale=job["cfg_scale"],
        sample_method=job["sample_method"], negative_prompt=job["negative"], seed=random.randrange(2**31), vae_tiling=True)
    for number, picture in enumerate(pictures):
        picture.save(Path(job["out"]) / f"{number}.png")


if __name__ == "__main__":
    main()

# Local Video Generator

Makes short, silent video clips on your own PC from a sentence, a picture or a frame of a video. It is a simple screen in front of [ComfyUI](https://github.com/Comfy-Org/ComfyUI), which does the actual work, using the Wan video models.

**Built on ComfyUI.** This project is not made, affiliated with or endorsed by Comfy Org or the ComfyUI project. See [CREDITS.md](CREDITS.md).

You may copy and change this project's code under the GNU GPL version 3 ([LICENSE](LICENSE)). To give your copy your own name, logo and colors, see [REBRANDING.md](REBRANDING.md).

## Status

- Working: the video generator screen, the clip script and the ComfyUI workflow, tested on one PC (Windows 11, Radeon RX 9060 XT 16 GB, 32 GB RAM).
- Not built: an automatic installer, and support for NVIDIA cards. The steps below are manual, for the same Radeon card, and have not been tried on a second PC.

## Set up

The scripts expect the folder `C:\AI-Video`, so clone this repository there. You need Git, Python 3.14 (the version tested) and about 40 GB of free space.

```powershell
cd C:\AI-Video
git clone --depth 1 --branch v0.49.0 https://github.com/Comfy-Org/ComfyUI.git ComfyUI
mkdir tmp
python -m venv venv
venv\Scripts\python.exe -m pip install --index-url https://stable.repo.amd.com/rocm/whl-next/ "torch[device-gfx1200]==2.13.0+rocm10.0.0" "torchvision[device-gfx1200]==0.28.0+rocm10.0.0" "torchaudio==2.11.0.2+rocm10.0.0"
venv\Scripts\python.exe -m pip install -r ComfyUI\requirements.txt
venv\Scripts\python.exe gpu_check.py
```

`gpu_check.py` looks for an RX 9060 XT. The launcher uses the first graphics card (`--cuda-device 0`).

Download these into `ComfyUI\models`. The two Wan 2.2 files are only needed for clips from a picture.

| Folder | File | Size |
|---|---|---|
| `diffusion_models` | [wan2.1_t2v_1.3B_fp16.safetensors](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors) | 2.8 GB |
| `diffusion_models` | [wan2.2_ti2v_5B_fp16.safetensors](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors) | 10.0 GB |
| `text_encoders` | [umt5_xxl_fp8_e4m3fn_scaled.safetensors](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors) | 6.7 GB |
| `vae` | [wan_2.1_vae.safetensors](https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/vae/wan_2.1_vae.safetensors) | 0.25 GB |
| `vae` | [wan2.2_vae.safetensors](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/main/split_files/vae/wan2.2_vae.safetensors) | 1.4 GB |

Copy `workflows\Wan 5-second video.json` into `ComfyUI\user\default\workflows`.

## Make a clip

Run `Start Video Generator.bat`. It starts ComfyUI, opens the screen in your browser at http://127.0.0.1:8190, and only this PC can reach it. Keep its window open while you use it, and close it to shut everything down.

To start from a video, choose or drop the video file, slide to the frame you want and press "Use this frame". Only that frame is used; the video itself is not uploaded anywhere. "Continue from this clip" does the same with one of your clips, starting at its last frame.

"Delete" asks first and moves the clip to the Recycle Bin. Clips from other folders are only removed from the list.

Draft is for trying ideas. When you like a draft, choose "Set up the final version" to make it again with more detail. The two will look alike, not identical.

Clips are saved in `ComfyUI\output\video`. Names, settings and small pictures of your clips are kept in `app-data`. "Advanced editor" opens the normal ComfyUI page.

If clips suddenly take much longer, other programs or Windows itself may be holding graphics memory. Restarting the PC frees it.

The same recipes also work from a command line:

```powershell
venv\Scripts\python.exe make_clip.py --name beach_dog --quality draft "A golden retriever running on a beach"
venv\Scripts\python.exe make_clip.py --name shot1 --quality final --image C:\path\still.png "Smoke drifts across the stage"
```

## Files

| Path | What it is |
|---|---|
| `app/server.py` | The local program behind the screen |
| `app/web/index.html` | The screen and the About page |
| `make_clip.py` | The render recipes, also usable on their own |
| `app/brand/` | The default name, logo and colors, see REBRANDING.md |
| `Start Video Generator.bat` | Starts everything and opens the screen |
| `start-comfyui.bat`, `open-comfyui.bat` | Start ComfyUI on its own, without this screen |

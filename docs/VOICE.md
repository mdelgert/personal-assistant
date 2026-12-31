# Who listens

Three engines can turn speech into text. This compares them, so that the choice can be made again later.
Kokoro speaks in every case.

| Engine | Models | Runs on | Here |
|---|---|---|---|
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper), on [CTranslate2](https://opennmt.net/CTranslate2/) | Whisper base, small, large-v3-turbo | NVIDIA GPU | **Whisper large-v3-turbo is the default with a GPU** |
| [onnx-asr](https://istupakov.github.io/onnx-asr/), on [ONNX Runtime](https://onnxruntime.ai/docs/) | The same Whisper models | CPU | Whisper without a GPU |
| The same | [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | CPU | **The default without a GPU** |

**Settings**, **Voice** has two menus: **Listens with** and **Runs on**. A model that is missing is downloaded
first. A change counts from the next voice chat, without a restart.

- **One model at a time.** It is loaded when a voice chat starts, and the one from before is unloaded first.
- **The CPU takes over** if there is no GPU, or if the model doesn't start on it or it runs out of memory. The CPU
  runs the same model, slower. Settings shows what is loaded and why, and the log says so too.
- **No other model takes over.** Whisper never becomes Parakeet, or the other way around.

## Turn on the GPU

It needs an NVIDIA GPU and the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).

```sh
curl -fsSL https://raw.githubusercontent.com/mdelgert/personal-assistant/main/scripts/get-docker.sh | bash -s -- --gpu
```

This adds faster-whisper and NVIDIA's libraries to the app's image on your computer, about 1.5 GB to download
once, and also downloads Whisper large-v3-turbo, 1.6 GB. The installer remembers it, and `--no-gpu` goes back.
[By hand](DOCKER.md#an-nvidia-gpu) works too.

`docker info` should list `nvidia.com/gpu`. If it doesn't, run
`sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml`.

**Why it isn't in the published image:** NVIDIA's libraries and Intel MKL, which is inside CTranslate2, are not
free software, and this app is under the GPL. So only free software is published, and `make smoke` refuses an
image with such a library. [`docker/gpu.Dockerfile`](../docker/gpu.Dockerfile) adds them on your computer from
PyPI, in the exact versions of the group `gpu` in `backend/uv.lock`. Don't publish the result.

| Image | Download | On the disk |
|---|---|---|
| The published one | 0.2 GB | 0.6 GB |
| With the GPU part, only on your computer | 1.5 GB more | 3.0 GB |

`scripts/deploy.sh` does the same if Docker offers an NVIDIA GPU.

## Background noise

In this order, each step passes on less than it got:

1. **The browser** suppresses noise and echo, and evens out the level.
2. **Voice detection**, Silero, on the server's processor. A sound counts if it is loud enough (**Sensitivity**), long
   enough (**Shortest speech**) and sounds like speech. Only that reaches the model that listens.
3. **Smart Turn** decides if you are done, after the **Pause that ends speech**.

Settings, Voice, has all of these except how sure Silero must be. A distant voice is speech too, so only its loudness
tells it from yours: a headset, or a microphone close by, helps more than any setting. Nothing here knows whose voice it is.

**Test your microphone**, in the same section, tries the choices on the screen before you save them. It shows the level,
the line it must pass, and every sound that counted as speech, also one without words. **Record a clip** records the
same moment raw and as the browser cleans it up. The clip stays in the page. What counts as speech goes to the model on
the server, as in a voice chat, and isn't kept.

Measured on 2026-12-30 with 100 LibriSpeech clips and 240 ESC-50 noises, mixed on a computer and not with a real room:

| Change from Pipecat's own values | Effect |
|---|---|
| Loudness 0.6 to 0.7 | Ignores 88% of voices 20 dB quieter than yours, such as a distant TV |
| Shortest 0.2 to 0.4 s | Noises taken for speech fall from 3.8% to 0.8%. It may miss a quick "yes" |
| Pause 0.2 to 0.6 s | Parakeet's wrong words in noise fall from 9.5% to 6.0%. Each answer comes 0.4 s later |
| RNNoise before Parakeet | Worse: wrong words rise from 4.2% to 8.5%. So it isn't used |

The defaults are 0.7, 0.3 s and 0.5 s. The last two lie between the measured values and weren't measured themselves.

## Measured

On 2026-12-30, on `o1`: RTX 5080 with 16 GB, Ryzen 9 9900X. The time is from the end of a recording to its text,
for 2.4 and 10.6 seconds of speech. All of them understood both recordings.

| Engine and model | 2.4 s | 10.6 s | GPU memory |
|---|---|---|---|
| **faster-whisper, large-v3-turbo, GPU** (int8_float16) | 0.07 s | 0.2 to 0.3 s | 1.1 to 1.4 GB |
| faster-whisper, large-v3-turbo, GPU (float16) | 0.08 s | | 2.2 GB |
| faster-whisper, small, GPU | 0.04 s | | 0.6 GB |
| faster-whisper, base, GPU | 0.02 s | | |
| faster-whisper, large-v3-turbo, CPU (int8) | 2.1 s | 3.2 s | none |
| **Parakeet, CPU** (int8) | 0.07 s | 0.18 s | none |
| ONNX Runtime, Whisper large-v3-turbo, CPU (int8) | 1.7 s | 1.7 s | none |
| ONNX Runtime, Whisper large-v3-turbo, GPU (fp16), not built in | 0.05 s | 0.05 s | about 4 GB |
| ONNX Runtime, Parakeet, GPU (fp16), not built in | 0.01 to 0.25 s | | about 3.3 GB |

- ONNX Runtime was a little faster on the GPU, but needed about three times the memory, and failed with 3.5 GB
  free. Ollama's model needs that room.
- Switching from the GPU to the CPU frees the model. About 260 MB stays for NVIDIA's driver until the app restarts.
- The very first start on a GPU takes about 10 seconds longer, while the driver prepares its programs. They are kept
  in the data volume.

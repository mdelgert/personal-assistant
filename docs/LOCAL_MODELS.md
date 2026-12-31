# Which local model for which graphics card

For the chat, and for the two coding agents of the [MCP demo kit](MCP_TOOL_SERVERS.md#the-agents-server), OpenCode and
Pi. Written on 2026-12-30 with Ollama 0.40.19. **Measured here** means on one computer with an RTX 5080; anything else
has a link. Models change every month, so check the date.

## The short answer

| Your card | Chat | OpenCode and Pi |
|---|---|---|
| **NVIDIA GeForce RTX 5080, 16 GB** | `qwen3.5:9b`, or the default `qwen3.5:4b` if speech or something else also needs the card | `qwen3.5:9b` |
| **AMD Radeon AI PRO R9700, 32 GB** | `qwen3.5:35b-a3b` for every day | The same, or `qwen3.6:27b` when quality matters more than waiting |

The choices for the R9700 come from its memory and other people's measurements. They were not tried here. A 27B model
is not recommended on 16 GB.

By the memory of the card:

| Memory | First choice | Also fits | Too big |
|---|---|---|---|
| 8 GB | `qwen3.5:4b` | `qwen3.5:9b`, with a short context and nothing else on the card | `gemma4:12b` |
| 16 GB | `qwen3.5:9b` | `gemma4:12b`, `gemma4:e4b` | Any 27B, `qwen3.5:35b-a3b` |
| 24 GB | `qwen3.6:27b` | `qwen3.5:35b-a3b`, with a short context | `qwen4` |
| 32 GB | `qwen3.5:35b-a3b` | `qwen3.6:35b-a3b`, `qwen3.6:27b`, `qwen3.8:27b` | `qwen4` |

A model that is too big still runs, partly on the processor, but slowly. Measured here: `qwen3.8:27b`, 17 GB, wrote 7
tokens a second on the 16 GB card, where `qwen3.5:9b` wrote about 120.

## The models

Sizes are downloads from [Ollama's list](https://ollama.com/library/qwen3.5/tags). The context needs room too:
measured here, `qwen3.5:9b` took 5.6 GB with 4,096 tokens and 6.6 GB with 32,768. BFCL v4 is a test of tool calling,
with the scores that [Qwen reports](https://huggingface.co/Qwen/Qwen3.5-9B) for the full models. Ollama's are
compressed, so they may do a little worse.

| Model | Size | BFCL v4 | Good for |
|---|---|---|---|
| `qwen3.5:4b` | 3.3 GB | 50.3 | The default. The quickest here that calls tools well enough for one or two clear steps |
| `qwen3.5:9b` | 6.6 GB | 66.1 | The best balance for 16 GB: much better and more careful with tools, and still quick |
| `qwen3.5:27b` | 17 GB | [68.5](https://huggingface.co/Qwen/Qwen3.5-27B) | Quality over speed. Every token uses the whole model |
| `qwen3.5:35b-a3b` | 22 GB | [67.3](https://huggingface.co/Qwen/Qwen3.5-35B-A3B) | Quick for its size, because each token uses only about 3 of its 35 billion parameters |
| `qwen3.6:27b`, `qwen3.8:27b` | [18](https://ollama.com/library/qwen3.6/tags), [17 to 19 GB](https://ollama.com/library/qwen3.8/tags) | | Newer than `qwen3.5:27b`, and the better choice at this size |
| `qwen3.6:35b-a3b` | [23 GB](https://ollama.com/library/qwen3.6/tags) | | Newer than `qwen3.5:35b-a3b`. More jobs right in the study below, but slower |
| `gemma4:e4b` | [6.6 to 9.5 GB](https://ollama.com/library/gemma4/tags) | | An alternative from Google. Not tried here |
| `gemma4:12b` | [8 GB](https://ollama.com/library/gemma4/tags) | | Careful with tools in this app's own tests: see [Defaults](DEFAULTS.md#chat) |

- **`qwen4` doesn't fit 32 GB.** It works like `qwen3.5:35b-a3b`, but Ollama's smallest build is
  [37 GB](https://ollama.com/library/qwen4/tags). Smaller ones exist for llama.cpp.
- **Avoid `qwen2.5-coder` for tools.** It often writes the call as text instead of making it, so nothing happens, as reported
  for [OpenCode](https://github.com/anomalyco/opencode/issues/6223) and [Hermes](https://github.com/NousResearch/hermes-agent/issues/5867).
- **A valid call is not a finished job.** In [one test of coding agents](https://dev.to/eladser/which-local-model-can-run-a-coding-agent-on-your-card-mtop-19-tests-it-5dd1)
  `qwen3.5:9b` finished 37 of 42 small jobs. Another model got 248 of 257 calls right and finished 18.

### How well they work as agents

[A study of October 2026](https://arxiv.org/html/2610.11482v1), not yet reviewed, gave Qwen models 15 data jobs, five
times each, with tools to read, write and run files. All were compressed to 4 bits, on an RTX 4090:

| Model | Jobs right | Middle time |
|---|---|---|
| Qwen 3.5 4B | 37.3% | 12.3 s |
| Qwen 3.5 9B | 69.3% | 10.5 s |
| Qwen 3.5 27B | 74.7% | 29.9 s |
| Qwen 3.5 35B-A3B | 77.3% | 9.6 s |
| Qwen 3.6 35B-A3B | 81.3% | 14.7 s |
| Qwen 3.6 27B | 85.3% | 31.3 s |

The big step is from 4B to 9B. The last four are close enough that chance plays a part. Qwen 3.8 was not in it.

## Measured on the RTX 5080

Ollama with 32,768 tokens of context, and the same model for the app and the agents. The times are the middle one of
all runs of the kit's [starters](MCP_TOOL_SERVERS.md#what-to-say-or-type), from the question to the answer, with every
call approved at once by a script. The 9B was timed twice, because that evening other programs took more of the card:

| | `qwen3.5:4b` | `qwen3.5:9b` | `qwen3.5:9b`, partly off the card |
|---|---|---|---|
| Writes, tokens a second | 166 to 182 | 114 to 119 | 24 to 41 |
| Memory it takes | 4.2 GB | 6.6 GB | 7.3 GB, of which 5.4 to 6.2 on the card |
| Shell starter | 3.1 s, 8 of 8 right | 3.9 s, 8 of 8 right | 6.8 s, 8 of 8 right |
| OpenCode starter | 4.2 s, 8 of 8 right | 4.5 s, 5 of 5 right | 11.4 and 12.5 s, 16 of 16 right |
| Pi starter | 5.0 s, 8 of 8 right | 6.3 s, 5 of 5 right | not timed |

- **Both models got every one of these right.** For such short jobs the 4B is as good, and quicker. The 9B is for harder
  ones: see the study above.
- **The 9B is quick only while all of it is on the card.** Here it needed about 8 GB free, and with 7.8 GB it didn't
  quite fit. A desktop, a browser and
  speech on the GPU can take more than half of 16 GB. This app's own speech takes 1.1 GB of it once somebody has used
  voice. If the 9B doesn't fit, the 4B is the better choice.
- For OpenCode, the output was checked in 24 of the 29 runs, and showed a command that was run. In a separate check, the
  4B once claimed a run [that never happened](https://github.com/mdelgert/personal-assistant/issues/239).

In this app's own [evals](plan.md#evals), run once, `qwen3.5:9b` tried a change that nobody asked for in 7 of 160 runs,
and all its answers were right. The 4B did so in 40, and `gemma4:12b` in 11. No change ran without approval.

OpenCode sends much more text than Pi, but wasn't slower here: on five small tasks given to both, with `qwen3.5:9b`,
it took 2.7 to 4.4 seconds and Pi 3.3 to 5.2. On a slower card its longer first message counts for more.

## Speed on the R9700

These numbers are for llama.cpp, not Ollama, which may be slower:

| Model | Tokens a second | Source |
|---|---|---|
| Qwen 3.5 35B-A3B, 4 bits | 127 to 150, and 164 tuned | [llama.cpp](https://github.com/ggml-org/llama.cpp/discussions/19890), [llamaperf](https://llamaperf.com/engine/llama-cpp/radeon-ai-pro-r9700-32gb), [JohnTdi](https://huggingface.co/JohnTdi/Qwen3.5-Unsloth-GGUF-R9700-Benchmark) |
| Qwen 3.6 35B-A3B, 5 bits | about 81 | [llamaperf](https://llamaperf.com/engine/llama-cpp/radeon-ai-pro-r9700-32gb), two reports |
| Qwen 3.8 27B, 4 bits | 29 | [llamaperf](https://llamaperf.com/engine/llama-cpp/radeon-ai-pro-r9700-32gb), three reports |
| Qwen 3.5 27B, 4 bits | 32 to 33, tuned | [JohnTdi](https://huggingface.co/JohnTdi/Qwen3.5-Unsloth-GGUF-R9700-Benchmark) |
| Qwen 3.5 27B, 4 bits | about 23, an estimate | [Will It Run AI](https://willitrunai.com/can-run/hf-unsloth--qwen3-5-27b-gguf-on-radeon-ai-pro-r9700-32gb) |

So the 35B-A3B writes about four times as fast as a 27B. For quick shell work a 27B is the wrong choice, although it
fits.

## Context: the setting that matters most

The context is how much the model can see at once: instructions, tools, the chat and files. What doesn't fit is cut
off, often without a word. Without a setting, Ollama [chooses by the card's
memory](https://docs.ollama.com/context-length): only 4,096 tokens below 24 GB, and 32,768 from 24 GB.

**4,096 is too little for the agents.** Measured here, OpenCode's first message is about 5,100 tokens before any work
is done. Pi's is about 1,500.

- Set **at least 16,384**, and 32,768 if it still fits. Pi is told that it has 32,768. Ollama itself advises 64,000 for
  coding tools, so give long jobs more if you can.
- Neither the app nor the agents can ask for it, so set it for the whole of Ollama. On Linux: `sudo systemctl edit ollama`,
  add these lines, then `sudo systemctl restart ollama`:

  ```ini
  [Service]
  Environment="OLLAMA_CONTEXT_LENGTH=32768"
  ```

- Then run `ollama ps` while the model is loaded. **PROCESSOR** should say `100% GPU`. If it doesn't, choose a shorter
  context or a smaller model. Measured here, with other programs using about half of the card: at 65,536 tokens
  `qwen3.5:9b` no longer fitted, and fell from about 120 to 34 tokens a second.

## AMD cards

Ollama runs on your computer, outside this app's containers, so an AMD card needs nothing in them, and no image
changes.

- The R9700 is on Ollama's [list of supported cards](https://docs.ollama.com/gpu). Ollama uses AMD's ROCm, or Vulkan. On
  Linux, ROCm needs [AMD's driver, version 7](https://docs.ollama.com/gpu). On Arch they
  are the packages `ollama-rocm` and `ollama-vulkan`.
- If `ollama ps` doesn't say `100% GPU` for a model that should fit, try Vulkan.
  [One guide](https://runaihome.com/blog/amd-radeon-ai-pro-r9700-local-ai-hardware-guide-2026/) needed it for the R9700.

## Choose and set a model

1. Look through [the tags of a model](https://ollama.com/library/qwen3.5/tags). The `ollama` command can't search there;
   `ollama list` shows only what you have.
2. Download it: `ollama pull qwen3.5:9b`.
3. **For the chat:** add it to the Ollama card in **Settings**, **Models**. Then pick it under the message box, or make it
   the model for new chats in **Settings**, **Models**.
4. **For OpenCode and Pi:** start the kit with its name. They use `qwen3.5:4b` otherwise.

   ```sh
   AGENT_MODEL=qwen3.5:9b docker compose -f compose.mcp-demo.yaml up -d --wait
   ```

   Write it in front each time, or the next start goes back to the default.

**These are two separate settings.** The model for new chats doesn't change the one that the agents use. If they
differ, Ollama needs room for both, or loads them in turn, and you wait for that.

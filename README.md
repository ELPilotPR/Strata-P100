# Strata P100 for Windows

**An experimental Strata fork for NVIDIA Tesla P100 (Pascal, SM 6.0).** It runs Strata’s local API and tokenizer on top of [Scream-P100](https://github.com/Megla123/Scream-P100), rebuilt for native Windows. For setup in Spanish, see [la guía en español](pascal/README.es.md).

**Fork contact:** [@ELPilotAI on X](https://x.com/ELPilotAI).

## What works

- **Verified:** Windows CLI and loopback API for **Qwen4-35B-A3B UD-Q4_K_XL** on two 16 GiB Tesla P100 PCIe cards. The CLI uses existing GGUF shards and the Strata tokenizer. It does not replace the official Strata installation or ship model weights.
- **Optional:** DFlash 2 alongside MTP. It is off by default. In the benchmark below, it helped code but not prose overall.
- **In development:** a separate Windows desktop build. The numbers below are from the CLI/API, not a validated GUI. There is no installer release for this fork.

## Tesla P100 benchmark

Windows 10, CUDA 12.9, two P100 PCIe cards at **PCIe 3.0 ×16 and ×8**, one request at a time, 32,768-token configured context, temperature 0. A third P100 at ×4 stayed idle. No changes to clocks or power limits. Same binary, weights and prompts in four alternating runs (off/on/on/off); all six 384-token responses matched byte for byte. These rates measure generation, not prefill or end-to-end latency.

| Workload | MTP alone | MTP + DFlash 2 | Change |
| --- | ---: | ---: | ---: |
| Code, median of three cases | 130.1 tok/s | 142.2 tok/s | **+9.3%** |
| Python | 130.10 tok/s | 147.05 tok/s | +13.03% |
| Rust | 129.85 tok/s | 141.75 tok/s | +9.16% |
| TypeScript | 131.60 tok/s | 142.20 tok/s | +8.05% |
| Prose, median of three cases | 112.85 tok/s | 112.45 tok/s | −0.35% |

The fastest individual run was **147.1 tok/s** in Python; it did not reach 150 tok/s. DFlash 2 added 356 MiB of peak sampled VRAM per active card. Results are specific to these prompts and this hardware. [Method and results](pascal/README.md).

## Build and run

Start with the [Windows build guide](pascal/README.es.md#compilación). It pins the Scream source and llama.cpp headers and explains where to apply the Windows patch. You need Visual Studio C++ Build Tools with CMake/Ninja, CUDA 12.x, the Strata Python runtime (from an existing installation or under `runtime\python`), and the local GGUFs and tokenizer. This Scream build uses **exactly two cards**; the third card is not part of the tensor split.

Once the engine is built, run from the repository root in CMD:

```bat
strata-p100.cmd serve --backend scream --mtp --gpu 0,1
```

To enable DFlash 2 with the [compatible local Q8_0 drafter](pascal/README.es.md#prueba-de-dflash-2):

```bat
strata-p100.cmd serve --backend scream --mtp --gpu 0,1 --dflash2 runtime\dflash2-Qwen4-35B-A3B-Q8_0.gguf
```

The CLI serves `http://127.0.0.1:18777/v1`; `Ctrl+C` stops it. Run the two commands separately, not at the same time. For other hardware or the official desktop installer, see [upstream Strata](https://github.com/Niko1221/Strata).

## Credits and licenses

- **[Megla123 and the Scream-P100 contributors](https://github.com/Megla123/Scream-P100):** P100-optimized engine. **[Keoian](https://github.com/Megla123/Scream-P100/pull/28)** integrated DFlash 2 into Scream.
- **[Niko1221 and the Strata contributors](https://github.com/Niko1221/Strata):** Strata server, interface and engine foundations. The tensor-split implementation descends from **[John Fink’s sFNX](https://github.com/johnfink8/sfnx)**, with code from **ggml/llama.cpp** credited in the upstream notices.
- **[RadixArk](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2):** DFlash 2 drafter for Qwen4. **[foobarbif](https://huggingface.co/foobarbif/Qwen4-35B-A3B-DFlash2-GGUF):** tested Q8_0 GGUF. **Unsloth:** target model quantization used in the benchmark.

This fork contributes the Windows port, Strata integration and local validation, not the upstream engine optimizations. See the [MIT license](LICENSE) and [original Scream and third-party notices](pascal/licenses/NOTICE.md). Model files and the compiled engine are not distributed in this repository.

# Strata + Scream-P100 on Windows (experimental)

This branch connects the Strata v0.2.28 API server and tokenizer to a separately built Scream-P100 backend for Qwen4-35B-A3B. It does not replace the official Strata engine or desktop installation. The Windows port and measurements are a proof of concept, not a request to change Strata's defaults.

**Windows fork contact:** [@ELPilotAI](https://x.com/ELPilotAI).

**Credit:** [Megla123 and the Scream-P100 contributors](https://github.com/Megla123/Scream-P100) developed the P100 engine optimizations. Keoian's DFlash 2 integration was published in [Scream-P100 #28](https://github.com/Megla123/Scream-P100/pull/28), commit `d7411d7fff6f81a71e881beb6b840a25a0eaba80`. The original Strata server and GUI are by [Niko1221 and the Strata contributors](https://github.com/Niko1221/Strata); Strata's tensor split descends from [John Fink's sFNX](https://github.com/johnfink8/sfnx). The tested drafter is RadixArk's DFlash 2, using foobarbif's Q8_0 GGUF. See [the original license and notices](licenses/). No binary or model weights are bundled here.

## Local evidence

Windows 10, two 16 GiB Tesla P100 PCIe (Gen3 ×16 and ×8), Qwen4-35B-A3B UD-Q4_K_XL, context configured to 32,768, one request at a time, greedy decoding. No clock or power settings were changed. A third P100 (×4) remained idle. Four clean loads of the same executable in A–B–B–A order: MTP alone vs MTP with DFlash 2. Three code and three prose prompts, all with 384 generated tokens. All six responses matched byte for byte across the four runs. Rates exclude prefill and HTTP latency.

| Generation | MTP | MTP + DFlash 2 | Change |
|---|---:|---:|---:|
| Python | 130.10 tok/s | 147.05 tok/s | +13.03% |
| Rust | 129.85 tok/s | 141.75 tok/s | +9.16% |
| TypeScript | 131.60 tok/s | 142.20 tok/s | +8.05% |
| Prose, median of three prompts | 112.85 tok/s | 112.45 tok/s | −0.35% |

The best single 384-token response was 147.1 tok/s. DFlash 2 raised sampled peak VRAM by 356 MiB per active card. These are measurements on this machine, not a general throughput claim; no vision or concurrency results are claimed. Reproduction: [build, run, and A/B instructions](README.es.md).

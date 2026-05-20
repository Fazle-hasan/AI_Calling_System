# Cost Analysis — VERIFIED

> **Last verified:** April 2026, directly from each provider's official pricing page.
> **USD → INR rate used:** ₹85/USD.
> Re-verify before any major roll-out.

## Quick reference

| Metric | Value |
|---|---:|
| **Per second of call** | ₹0.033 |
| **Per minute of call** | **₹1.99** |
| **Per 3-minute call** | **₹5.97** |
| **Per day** (50 calls × 3 min) | ₹326 (incl. fixed) |
| **Per month** (1,500 calls / 4,500 min) | **₹9,805** |
| **Per year** | ₹1,17,660 |
| **Budget** | ₹15,000/month → buffer ~₹5,200/mo |

## Per-call breakdown (3-min call, lowest-cost stack)

| Layer | Provider | Rate | 3-min cost |
|---|---|---:|---:|
| Telephony | Plivo IN local mobile (outbound) | ₹0.74/min | **₹2.22** |
| STT | Deepgram Nova-3 (PAYG) | $0.0077/min × ₹85 = ₹0.65/min | **₹1.95** |
| LLM | Gemini 2.5 Flash Lite | ~₹0.018/call effective | **₹0.02** |
| TTS | Smallest.ai Lightning V2 | $0.020/1k chars × ₹85 = ₹1.70/1k chars; 1,050 chars per 3-min call (350/min agent) | **₹1.78** |
| **Total** | | | **₹5.97** |
| **Per minute** | | | **₹1.99** |

## Monthly breakdown

| Item | Cost |
|---|---:|
| Variable: 4,500 min × ₹1.99 | ₹8,955 |
| Plivo DID rental | ₹250 |
| VPS (Hetzner CX22 / DO BLR1) | ₹600 |
| Supabase (free tier) | ₹0 |
| **Total** | **₹9,805** |

## Where every rupee goes

```
Telephony  ████████████████████████████████  ₹3,330  (34%)
STT        ████████████████████████████      ₹2,925  (30%)
TTS        █████████████████████████         ₹2,700  (28%)
DID rental ██                                ₹250   ( 3%)
VPS        ██████                            ₹600   ( 6%)
LLM        ▎                                 ₹27    (<1%)
                                          ────────
                                          ₹9,805
```

## Verified provider pricing (sources)

### Plivo — `https://www.plivo.com/voice/pricing/in/`

| Item | Price |
|---|---:|
| Outbound to IN local mobile | ₹0.74/min |
| Inbound (DID receives call) | ₹0.34/min |
| Local DID number rental | ₹250/month |
| Audio streaming, recording, AMD | ₹0 (included) |

### Deepgram — `https://deepgram.com/pricing`

| Service | PAYG | Growth (~$4k/yr commit) |
|---|---:|---:|
| Nova-3 STT (Monolingual) | $0.0077/min | $0.0065/min |
| Nova-3 STT (Multilingual) | $0.0092/min | $0.0078/min |
| Aura-2 TTS | $0.030/1k chars | $0.027/1k chars |
| Aura-1 TTS (older) | $0.0150/1k chars | $0.0135/1k chars |

In ₹ (PAYG): Nova-3 = ₹0.65/min · Aura-2 = ₹2.55/1k chars.

### Google Gemini — `https://ai.google.dev/gemini-api/docs/pricing`

`gemini-2.5-flash-lite` (current default, replaces deprecated `gemini-2.0-flash`):

| Token type | Free tier | Paid tier |
|---|:---:|---:|
| Input — text/image/video | Free | $0.10/M tokens |
| Input — audio | Free | $0.30/M tokens |
| Output (incl. thinking) | Free | $0.40/M tokens |

In ₹: text in = ₹8.50/M · audio in = ₹25.50/M · output = ₹34/M.

`gemini-2.5-flash-native-audio` (Live API, more expensive — only used as STT fallback if Deepgram absent):

| Token type | Paid tier |
|---|---:|
| Input text | $0.50/M |
| Input audio/video | $3.00/M |
| Output text | $2.00/M |
| Output audio | $12.00/M |

### Smallest.ai — `https://smallest.ai/pricing`

| Service | Price |
|---|---:|
| Lightning V2 TTS | $0.020/10k chars |
| Lightning V3.1 TTS | $0.025/10k chars |
| Pulse STT (batch) | $0.005/min |
| Pulse Realtime STT | $0.008/min |

In ₹: Lightning V2 = ₹1.70/1k chars · Pulse Batch STT = ₹0.43/min · Pulse Realtime STT = ₹0.68/min.

## TTS comparison (all three)

Assuming 350 chars/min agent speech (40-50% talk time in BPO call):

| Provider | $/1k chars | ₹/1k chars | ₹/min effective | ₹/3-min call | Mo. (4,500 min) |
|---|---:|---:|---:|---:|---:|
| **Smallest.ai Lightning V2** | $0.020 | ₹1.70 | **₹0.60** | ₹1.78 | ₹2,700 |
| Smallest.ai Lightning V3.1 | $0.025 | ₹2.13 | ₹0.74 | ₹2.23 | ₹3,375 |
| Deepgram Aura-2 (PAYG) | $0.030 | ₹2.55 | ₹0.89 | ₹2.68 | ₹4,015 |
| ElevenLabs Flash v2.5 | $0.050 | ₹4.25 | ₹1.49 | ₹4.46 | ₹6,690 |
| ElevenLabs Multilingual v2 | $0.100 | ₹8.50 | ₹2.98 | ₹8.93 | ₹13,380 |

## STT comparison (real-time options)

| Provider | $/min | ₹/min |
|---|---:|---:|
| Smallest.ai Pulse Realtime | $0.008 | ₹0.68 |
| **Deepgram Nova-3 (chosen)** | $0.0077 | **₹0.65** |
| Gemini 2.5 Flash Lite (audio in only, batch) | ~$0.0006 | ₹0.05 (batch only, not realtime) |
| Gemini 2.5 Flash Native Audio (Live API) | ~$0.006 audio + $0.0004 text out | ~₹0.55 |
| Deepgram Voice Agent API (full bundle) | $0.075 | ₹6.40 |

## What I was wrong about earlier (correction log)

| What I said earlier | Actual | Note |
|---|---|---|
| Plivo DID ₹400/mo | **₹250/mo** | Off by ₹150/mo |
| Gemini LLM ~₹0.06/min | **~₹0.007/min** | Off by 10× — LLM is essentially free at this volume |
| Earlier total ~₹10,670/mo | **~₹9,805/mo** | ~₹865/mo cheaper than first estimate |

## What I was right about

| Item | Estimate | Verified |
|---|---|---|
| Per-minute total | ~₹2.00/min | ₹1.99/min |
| Deepgram Nova-3 | ₹0.65/min | ₹0.65/min |
| Smallest Lightning V2 | ₹1.68/1k chars | ₹1.70/1k chars |
| Aura-2 | ₹2.52/1k chars | ₹2.55/1k chars |
| Quality / latency rankings | correct | correct |

## Volume scaling

| Volume | Per month | Per-call avg | Notes |
|---|---:|---:|---|
| 1,500 calls (today) | ₹9,805 | ₹6.54 | PAYG everywhere |
| 7,500 calls (5×) | ~₹46,000 | ₹6.13 | Switch Deepgram to Growth (-15%) |
| 30,000 calls (20×) | ~₹1,80,000 | ₹6.00 | 3 DIDs (₹750), commit pricing |
| 1,50,000 calls (100×) | ~₹6,30,000 | ₹4.20 | Enterprise contracts; ~30% off |

## Optional savings

| Lever | Savings | Catch |
|---|---:|---|
| Use Smallest.ai Pulse Batch instead of Deepgram for **post-call** STT | ~₹990/mo | Doesn't help live calls |
| Use Gemini batch audio for re-transcribing recordings (QA) | ~₹1,800/mo if you do QA passes | Not real-time |
| Switch to Lightning V2 → V3.1 | -₹675/mo | V3.1 is more natural-sounding (inverse — costs *more*) |
| Use Deepgram Aura instead of Smallest.ai TTS | -₹1,315/mo (costs *more*) | Doesn't save |

## Cost-control rules implemented

| Rule | Where | Why |
|---|---|---|
| `MAX_CALL_DURATION_SECONDS=420` (7 min hard cap) | `config.py` + `pipeline.py` | Caps runaway calls |
| `do_not_call` status auto-skipped | `api/calls.py` | Avoid re-calling refusals |
| Plivo machine detection enabled | `telephony/plivo_client.py` | Hangup on voicemail (no agent burn) |
| Lazy imports for pipecat | `agent/pipeline.py` | Don't pay venv costs at startup |

## Reality check

If real-world calls average 2 min instead of 3 min, monthly drops to **~₹6,800/mo**.
If they average 4 min, monthly rises to **~₹13,000/mo** — still under budget.
The hard cap prevents anything beyond 7 min.

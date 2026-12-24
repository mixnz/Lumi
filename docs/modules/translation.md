# Translation

Status: `openai_compat` client, provider presets and failover are implemented
(`src/lumi/translate/translator.py`, `translate/providers.py`, `translate/glossary.py`); translation on this PC runs downloaded models in `llama-server` (`src/lumi/translate/local_llm.py`).
Tests: `tests/test_translator.py`, `tests/test_providers.py`, `tests/test_engine_config.py`,
`tests/test_api_engines.py`, `tests/test_glossary.py`.

## Interface
`Translator.translate(text, recent_lines) -> str` (Vietnamese); fixed words are already in `text` (below). Raises on failure;
the pipeline falls back to showing English (see `architecture/system.md`).

## M0 baseline (offline MT, `opus-mt-en-vi` on GPU)
~144 ms per line (60-300 ms), ~284 MiB VRAM. Quality is not enough for story text: proper
nouns are mangled or dropped, and some idioms and terms come out wrong. This is why the LLM
backend with fixed words is used.

## Model evaluation (same 13 clean + 6 OCR-noisy lines, glossary + 3 lines of context)
Local models run in llama.cpp `llama-server` (Vulkan build, all layers on GPU). VRAM is the
model plus a 4k-token KV cache, not counting what other programs already use.

| Model | VRAM | Latency / line | Result |
|---|---|---|---|
| Qwen2.5-3B bf16 (transformers) | 5.9 GiB | 0.4-1.2 s | Leaks Chinese characters; needs the glossary |
| Hy-MT3 1.8B Q8 | ~2.3 GiB | ~150 ms | Follows glossary, correct but stiff; does not repair OCR noise |
| TranslateGemma 4B Q4 | ~2.5 GiB | ~150 ms | Fluent, but ignores the system prompt (echoes it) and has no glossary: proper nouns come out wrong |
| Hy-MT3 7B Q4 | ~5.5 GiB | 0.25-0.6 s | Best local quality: glossary followed, natural; partly repairs noise |
| Gemma 4 E4B Q4_0 | ~3.7 GiB | 0.2-8 s (mean 3-5 s) | Natural, repairs noise best, but latency is erratic (thinking suspected) |
| Cloud `deepseek-flash` | none | 0.5-2 s | Excellent, repairs noise, glossary followed |
| Cloud `gemini-3.5-flash-lite` | none | 0.4-9 s, a 429 seen | Good, but slow and rate limited on a free key |
| Cloud `gemma-4-26b-a4b-it` | none | 9-15 s | Puts `<thought>` in the answer: unusable as is |
| `opus-mt-en-vi` (offline MT) | 0.3 GiB | ~144 ms | Mangles proper nouns |

Takeaways:
- Local: Hy-MT3 1.8B when VRAM is tight, Hy-MT3 7B (about 5.5 GiB) when there is room.
  Cloud `deepseek-flash` has the best quality at no VRAM cost, but text leaves the PC.
- A glossary is what makes any model usable for names and terms. A translation-only model
  that cannot take instructions (TranslateGemma) cannot use it.
- No model reliably repairs OCR noise; keep OCR accuracy high (`modules/ocr.md`).

## Backends
- `openai_compat`: one HTTP client for any OpenAI-compatible chat endpoint (local server,
  another machine, cloud). `<think>`/`<thought>` blocks are removed from the answer;
  timeouts, 408, 429 and 5xx are retried (2 retries, 0.5 s doubling, `Retry-After`
  honoured up to 5 s; a longer one fails at once so the next translator can take the line); other 4xx fail at once; `extra_body` carries provider-specific parameters.
- Translation on this PC (`src/lumi/translate/local_llm.py`): components `llama-server` (the llama.cpp Vulkan build,
  `files/server/`) and `translate-hymt3-1.8b` / `translate-hymt3-7b` (`files/model.gguf`). Every model has
  its own `llama-server -ngl 99 -c 4096 --alias <component id>` on its own fixed port (18780 + the model's
  position in the sorted list), started hidden and waited for on `/health`, so several models can run at
  once. The servers are tied to Lumi with a Windows job object, so they end even when the console window
  is closed. The models that were running are saved in `data/local_llm.json` and started again at the
  next start. Each installed model is a translator entry (`local:<component id>`, base URL = its port,
  model = its component id) with its own "translate" and "cache" ticks, stored in `data/engines.json`
  (`local_flags`). Routes: `GET /api/local-llm`, `POST/DELETE /api/local-llm/{id}`. Verified: 1.8B Q8 answers
  a short line in ~100-145 ms. The Hy-MT3 licence is the model owner's; it is shown by the model host when
  the file is downloaded.

## Providers (`src/lumi/translate/providers.py`)
`LUMI_TRANSLATOR_PROVIDER` names a preset: `deepseek`, `gemini`, `openai`, `openrouter`,
`groq`, `mistral`, `together`, `ollama`, `lmstudio`, `llamacpp`. A preset gives the base URL
and, only where it was tried (`deepseek`, `gemini`), a default model; for the others set the
model. Without a provider, `LUMI_TRANSLATOR_BASE_URL` / `_MODEL` describe one custom endpoint.
- Settings per provider: `LUMI_<NAME>_API_KEY`, `_MODEL`, `_BASE_URL` (the first provider also
  accepts `LUMI_TRANSLATOR_API_KEY` / `_MODEL` / `_BASE_URL`). They come from the process
  environment and from `data/engines.json` (`src/lumi/translate/engine_config.py`), which is written by
  the Engines section of the page and wins over the environment. Keys are never returned by
  the API and never stored in a profile or the repo.
- `custom` is any other OpenAI-compatible server: set its address.
- A provider is "configured" when it has a model (preset default or set), an address and,
  for cloud providers, a key. Only configured providers can be chosen in a profile or as the
  application default (`LUMI_TRANSLATOR_PROVIDER` / the page); a profile that names an
  unconfigured one is rejected.
- Translation cache (`translate/translation_cache.py`): every entry's translator is wrapped by `CachedTranslator`,
  so a line that comes back is answered from `data/translations.db` (SQLite, 20000 lines, oldest used go
  first). The key is provider + model + the exact text (which already holds the fixed words), and it ignores
  the earlier lines (that is the trade-off of a cache). Failures and empty answers are never stored.
  A line is read from and written to the cache only when the entry's own `cache` tick is on (default on);
  a change applies at once.
  A translator passed straight to `create_app` is not cached.
- With nothing configured the application still starts: each line reports that no translator
  is configured. Changing the engine settings rebuilds the translators at once.
- A comma list (`deepseek,llamacpp`) is a failover chain: providers are tried in order; one
  that failed is skipped for 30 s; all failing raises `TranslationError`.
- Entries (`translate/engine_config.py`, `translate/providers.py`): every saved API key or server address is one entry with
  its own label, provider, model, address and two ticks, `enabled` (translates) and `cache`; saving a key
  never turns it on. A model of this PC is an entry too (see above). The enabled entries, in list order,
  take turns (`FailoverTranslator(rotate=True)`: every line starts at the next entry, after the last the
  first again; an entry that fails is skipped for 30 s). Entries reach the translator as
  `LUMI_TRANSLATOR_ENTRIES` (a JSON list, built by the API from the file and the installed models).
  A provider name (a profile's choice, `LUMI_TRANSLATOR_PROVIDER`) uses all entries of that provider,
  on or not, as a primary followed by fallbacks, with the profile's model if it names one; a provider
  without entries still reads `LUMI_<NAME>_API_KEY` etc. from the environment. With no entry on and no
  name, nothing is configured.

## Prompt
System prompt: translate game dialogue from English to natural Vietnamese; keep the tone
(archaic/fantasy when the text is); output only the translation. The last few English/Vietnamese
pairs are added as context (profile setting, default 3). When the text contains `<keep>` tags
(below) the prompt also tells the model to copy their content unchanged.

## Fixed words (`src/lumi/translate/protect.py`)
Two lists per profile, both guaranteed, not hints:
- Never-translate words: stay exactly as written in the source (casing of the source kept).
- Glossary terms `English term -> Vietnamese`: always come out as that one wording.

Mechanism, for every line (whole-word, case-insensitive matches, longest first; a
never-translate word beats a glossary term):
1. Each match is put into the sentence as `<keep>result</keep>` (the Vietnamese target for a
   glossary term, the word itself otherwise), so the model only translates around it.
2. The answer is checked: every result must be back unchanged (tags are removed; a result
   that is present without its tags also counts).
3. If a result is missing or reworded, the line is translated piece by piece around the
   matches and joined with the fixed results, so they survive by construction (more calls,
   less fluent; rare with a good model).
4. A line that is only fixed words and punctuation needs no translator call.
Checked with a real cloud model: one call per line, all fixed results present. Limits: matching
is exact, so an OCR misread of a term is not recognized.

## Glossary
Stored in the profile (`modules/profiles.md`), edited in the UI as `English = Vietnamese` lines.
Real terms are the owner's data and are never committed.

## Latency and GPU
A local LLM competes with the game for VRAM and must fit alongside the TTS engine. Remote/cloud avoids it.
There is no default translator: the user ticks the keys and local models they have.

## Tests
Fake HTTP server for the client (success, timeout, retries, bad JSON). `tests/test_protect.py`:
matching, tag removal, reworded/missing terms (piecewise fallback), glossary wording, no call
for term-only text. Quality is checked manually on a saved line set.

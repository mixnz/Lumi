# Profiles

Status: implemented (`src/lumi/profiles.py`, routes in `architecture/api.md`, UI in
`architecture/ui.md`). Tests: `tests/test_profiles.py`, `tests/test_api_profiles.py`.

A profile is one saved setup. Several can exist; exactly one is active. Switching applies it at
once: translator, glossary, never-translate words, regions and OCR timing; the context of
earlier lines is dropped.

## Fields
- `name` (1-40 chars, unique ignoring case)
- `source` (`monitor:<n>` or `window:<title>`; where to capture), `regions` (`modules/capture.md`), `glossary` (`{English: Vietnamese}`),
  `never_translate` (list, at most 200 words of at most 60 chars, de-duplicated ignoring case)
  (`modules/translation.md`)
- `translator_provider` (a configured preset name or comma list, empty = application default) and
  `translator_model` (empty = default); API keys are never in a profile (environment only)
- `source_language` `en` (default) or `vi`: what is on the screen (`modules/ocr-text.md`, Languages)
- `context_lines` 0-10 (3), `poll_ms` 100-2000 (200), `stable_ms` 100-3000 (350),
  `fast_poll_ms` 50-1000 (75)
- `input` `screen` (default) or `audio` (the sound of the picked window), `skip_backlog` (off)
  (`modules/audio-input.md`)

## Storage
`data/profiles/<id>.json` (id = 8 hex chars) and `data/active_profile.txt`; git-ignored. A
default profile named `Default` is created when none exists. The last profile cannot be
deleted; deleting the active one activates another. A damaged file is skipped in the list.

## Apply and reject
Saving or activating the active profile first builds its translator (a provider without a key
is an error); on any error nothing is saved or switched and the API answers 400.
When another profile becomes active, the lines still waiting to be translated or spoken and the lines on the
overlay are dropped. Saving the active profile keeps them.

## Not yet
Choosing the profile from the running app or window; a voice and speech speed per profile.

# Development history

DeckMacro started as a Steam Deck Desktop Mode visual macro recorder and builder. Bravo directed the requirements, reproduced issues on hardware and tested fixes, with AI assistance for implementation and documentation.

The shared runtime grew to support recording and playback, saved reusable JSON modules, keyboard/mouse input, circuit logic, Vision and a native plugin registry. A separate Python scripting environment, DeckMacro Studio, was added on top of that runtime rather than replacing the simple visual app.

Studio added a searchable 61-method API inspector, Preview/Live execution, an initial debugger, autocomplete, timers, passive input callbacks and grouped API commands. The interface adopted the Deep Aero theme, Bravo's beginner-friendly explanations and the shuffled toolbar ticker with 53 regular quotes and one rare RGB Easter egg.

## 0.1.0-beta.1 — first public-release candidate

- Consolidated current visual frontend, Studio, runtime, plugins, examples and test suite into a single source distribution.
- Added separate launch commands and per-user application/desktop shortcut installer.
- Added dependency and device-permission report, setup/troubleshooting guide and release checklist.
- Excluded private material, game-specific scripts, old development bundles, generated caches and local configuration.

The earlier preview version labels were private development iterations. The public beta has a new explicit version and remains subject to hardware testing. See [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).

## 0.1.0-beta.2 — Studio emergency exit

- Added the passive physical emergency listener to the Studio frontend, including idle and Preview.
- Added the focused Ctrl+Shift+F11 fallback and footer readiness indicator.
- Emergency exit stops the owned script process first, then closes Studio, protecting unsaved edits.

## 0.1.0-beta.3 — Experimental OCR and API category help

- Added five Studio Vision methods: `ocr`, `ocr_find`, `ocr_wait`,
  `ocr_number` and `ocr_train` (66 public Studio methods in total).
- Added a bundled pure-Python neural classifier, reusable labelled font
  profiles and opt-in adaptive micro-text segmentation. No new runtime
  dependencies; the existing Vision stack is still required for live capture.
- Added technical overviews and Bravo's beginner-friendly explanations
  for all nine API folders. Searching an exact category name displays its overview.
- Added passive OCR example, documentation and regression coverage.
- Verified OCR and category selection on the development Steam Deck; limited
  testing does not guarantee recognition of every font/background or compatibility
  with other hardware. Existing exact-image detection and safety controls are unchanged.

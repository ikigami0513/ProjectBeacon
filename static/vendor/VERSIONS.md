# Vendored front-end files

No CDN: every third-party front-end file is copied here and committed (CLAUDE.md, D-003, D-011).

## Policy

- Source: the official npm tarball (`https://registry.npmjs.org/<package>/-/<package>-<version>.tgz`),
  checked against the `dist.integrity` (sha512) published by the registry before copying.
- Layout: `static/vendor/<library>/<version>/…` so that a version bump changes every URL.
- Every file is listed below with its SHA-256; `tests/test_frontend.py` fails if a file is missing,
  modified, or not listed.
- Updating a library is an interactive task: download, verify, replace the folder, regenerate this
  table, and run the full test suite.

## Licenses

- htmx 2.0.11: Zero-Clause BSD (`htmx/2.0.11/LICENSE`).
- Leaflet 1.9.4: BSD 2-Clause (`leaflet/1.9.4/LICENSE`).

## Files

| File | npm package | Version | SHA-256 |
|---|---|---|---|
| `htmx/2.0.11/LICENSE` | htmx.org | 2.0.11 | `d3d2456f76414f2456104660ebd65aff1c04cd7966b942bdabd63f3cdb316a38` |
| `htmx/2.0.11/htmx.min.js` | htmx.org | 2.0.11 | `d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717` |
| `leaflet/1.9.4/LICENSE` | leaflet | 1.9.4 | `53e8dc25862014e4324741ca18fbe3611e11d42ef69f59f86ea8c5389647d4cb` |
| `leaflet/1.9.4/images/layers-2x.png` | leaflet | 1.9.4 | `066daca850d8ffbef007af00b06eac0015728dee279c51f3cb6c716df7c42edf` |
| `leaflet/1.9.4/images/layers.png` | leaflet | 1.9.4 | `1dbbe9d028e292f36fcba8f8b3a28d5e8932754fc2215b9ac69e4cdecf5107c6` |
| `leaflet/1.9.4/images/marker-icon-2x.png` | leaflet | 1.9.4 | `00179c4c1ee830d3a108412ae0d294f55776cfeb085c60129a39aa6fc4ae2528` |
| `leaflet/1.9.4/images/marker-icon.png` | leaflet | 1.9.4 | `574c3a5cca85f4114085b6841596d62f00d7c892c7b03f28cbfa301deb1dc437` |
| `leaflet/1.9.4/images/marker-shadow.png` | leaflet | 1.9.4 | `264f5c640339f042dd729062cfc04c17f8ea0f29882b538e3848ed8f10edb4da` |
| `leaflet/1.9.4/leaflet.css` | leaflet | 1.9.4 | `a7837102824184820dfa198d1ebcd109ff6d0ff9a2672a074b9a1b4d147d04c6` |
| `leaflet/1.9.4/leaflet.js` | leaflet | 1.9.4 | `db49d009c841f5ca34a888c96511ae936fd9f5533e90d8b2c4d57596f4e5641a` |
| `leaflet/1.9.4/leaflet.js.map` | leaflet | 1.9.4 | `600a10dc5cd110de0699510d322afcbe01c7ca90b4c5f48adc20314c70aac753` |

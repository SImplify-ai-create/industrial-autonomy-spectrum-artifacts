# Industrial Autonomy Spectrum — Artifacts

Manuscript-version code, experiment tables, and reproduction ledger for the autonomy-spectrum study (evidence-disciplined LLM-agent-driven online retraining under a gated autonomy spectrum).

## Contents

```
├── harness/             # Final-version harness code (SDK 1.0.5 stack, frozen copy)
│   ├── harness/         # Core loop: detectors, gates, registry, integrations
│   ├── prompts/         # Versioned prompt registry (A/B/C submission + decision)
│   ├── benchmarks/      # Decision & submission benchmarks (jsonl + manifests)
│   ├── knowledge_base/  # Offline retrieval corpus (crawled, frozen)
│   └── tools/           # Local platform runner, evolution & gate tooling
├── experiment_drivers/  # E1–E7 experiment run/analyze drivers
│   └── e3_drivers/
├── loaders/            # Dataset loaders (gas sensor / XJTU-SY bearing / C-MAPSS)
├── outputs/            # All experiment CSV/JSON/summary tables
│   ├── e1_outputs/  ├── e2_outputs/  ├── e2a_outputs/
│   ├── e3_outputs/  ├── e6_outputs/  └── e7_outputs/
├── DRIVER-NOTES.md      # Reproduction entry point (offline runs, API key, protocol)
└── MANIFEST.md          # Full file inventory with sha256 checksums
```

## Reproduction

Start from [DRIVER-NOTES.md](DRIVER-NOTES.md): it covers offline single-round / ten-round runs, `PYTRIO_API_KEY` configuration, and the ten-round local-platform protocol (one artifact per round, a single public scalar returned per round, hidden-proxy evaluation after round 10).

Experiment summaries are under `outputs/e*_outputs/summary.md`; the manuscript-table-to-artifact mapping is in [MANIFEST.md](MANIFEST.md) §1.

## License

MIT — see [LICENSE](LICENSE).

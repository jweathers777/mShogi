# Bundled Chess evaluators

| Selection | SHA-256 |
| --- | --- |
| Qualified 64M model, default for new games | `0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49` |
| F1, first qualified generation | `b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc` |

Each filename is the complete SHA-256 followed by `.nnue`. The Rust engine embeds the 64M export for standalone use. The desktop supplies both files. Enter a digest in the Chess evaluator field or clear it for classical evaluation. F1 uses the exact format-2 re-encoding of its historical format-1 export with identical integer scores.

[Model selection and retrieval](../../../docs/m5/model-training.md#use-a-model-in-the-engine)

# ECC-01 research

Upstream: 01fe372dc0f809b3eb13e4c89575879faeb0d623

Hypothesis: indexing literal leading discipline/category/number predicates reduces lookup work without changing original scoring, fallback, or rule order.

Prototype: single-process CLI-only, environment-gated. No production patch; context resets, custom definitions, threading, memory and lifetime are not yet validated. The same binary is used with the switch off/on. Official regression fixtures and templates are differential workloads, not representative production profiling or a global performance claim.

Stop if outputs differ, build fails, or end-to-end timing does not show repeatable material improvement. This workflow is manual only, no inherited upstream automation. No staging or upstream publication.

# ECC-01 conservative candidate (D)

No production timing switch, no thread-local cache, no per-rule pointer. The new optional index cache is owned by the existing context and is only used by file-backed parameter matching. It is destroyed before the original rule lists. Inline concepts use the original matcher. No changes to definitions, scoring or public API.

Index only an exact leading triple of integer literal expressions, using actual expression types. All other rules remain in original order. Begin with the original matcher and only switch to candidate filtering once all three keys have already been memoized by that matcher. This preserves the original order of reads, even for unusual user-defined accessors. Candidate selection uses original ordinal order and merges fallback entries. No additional mutex. Index construction runs under the existing Concept mutex.

Compare independently compiled pristine upstream and D, including a custom definitions overlay, GRIB1 control, official templates and threaded C API harness. The context harness tests normal teardown, not reinitialization. Full suite and non-Linux validation are not complete; do not treat this as PR-ready.

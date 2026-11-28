# Staging CI parity

Reference: upstream successful run https://github.com/ecmwf/eccodes/actions/runs/46089992102
(upstream commit 04b75c3c). This matrix reproduces active compiler/build/lint/Rust lanes,
the exact public compiler container digests, upstream CMakePresets.json, official download
and CTest commands, and pre-commit configuration. No upstream workflow is modified.

Limitations: ECMWF's internal CI app credentials, private dependency artifacts and S3 cache
are unavailable. Public ecbuild/eckit are pinned to the upstream recorded SHAs; NetCDF is
4.10.1 (upstream configure log); libaec 1.1.4 meets the minimum but the private artifact's
exact version is unverified; HDF5 and other transitive dependencies use system packages.
The CI approval/result hooks require an actual upstream PR, so only those remote state
hooks are omitted, not any local source hooks. Actual upstream CI is the final authority.
Windows/macOS are supplemental, not present in the active official matrix.

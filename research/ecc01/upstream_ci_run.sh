#!/usr/bin/env bash
set -euo pipefail
src="$RUNNER_TEMP/staging"
build="$RUNNER_TEMP/ecc01-build"
install="$RUNNER_TEMP/ecc01-install"
jobs=4
export CC="$CI_CC" CXX="$CI_CXX"
cd "$src"
"$CC" --version | head -1
"$CXX" --version | head -1
type=RelWithDebInfo
if [ "$CI_LANE" = strict ] || [ "$CI_LANE" = clang-tidy ] || [ "$CI_LANE" = cppcheck ]; then
    type=Debug
fi
extra=()
# The upstream Cppcheck job has HAVE_LIBOPENJPEG=0 (confirmed in run
# 46089992102). The additional codec-enabled baseline comparison is separate.
if [ "$CI_LANE" = cppcheck ]; then
    extra+=(-DCMAKE_DISABLE_FIND_PACKAGE_OpenJPEG=TRUE)
fi
if [ "$CI_FORTRAN" = ON ]; then
    extra+=("-DCMAKE_Fortran_COMPILER=$(command -v gfortran-13)")
fi
cmake --preset "$CI_PRESET" -S "$src" -B "$build" -G Ninja \
    -DCMAKE_BUILD_TYPE="$type" \
    -DCMAKE_C_COMPILER="$(command -v "$CI_CC")" \
    -DCMAKE_CXX_COMPILER="$(command -v "$CI_CXX")" \
    -DENABLE_FORTRAN="$CI_FORTRAN" \
    -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON \
    -DCMAKE_PREFIX_PATH="$CMAKE_PREFIX_PATH" \
    -DCMAKE_INSTALL_PREFIX="$install" "${extra[@]}" 2>&1 | tee "$RUNNER_TEMP/ecc01-configure.log"
# ecbuild may enable default features without an ENABLE_* cache entry.
# Check the actual resolved features, not just explicit user cache overrides.
for feature in AEC NETCDF ECCODES_THREADS EXTRA_TESTS; do
    grep -F "Feature $feature enabled" "$RUNNER_TEMP/ecc01-configure.log"
done
if [ "$CI_PRESET" = eckit-geo ]; then
    grep -F "Feature ECKIT_GEO enabled" "$RUNNER_TEMP/ecc01-configure.log"
fi
if [ "$CI_LANE" = cppcheck ]; then
    grep -F "HAVE_LIBOPENJPEG=0" "$RUNNER_TEMP/ecc01-configure.log"
    todo="duplInheritedMember nullPointerRedundantCheck incorrectStringBooleanError arrayIndexOutOfBoundsCond uselessAssignmentPtrArg useInitializationList nullPointer memsetClassFloat signConversionCond preprocessorErrorDirective nullPointerArithmeticRedundantCheck legacyUninitvar invalidFunctionArg identicalConditionAfterEarlyExit"
    suppress=()
    for id in $todo; do suppress+=("--suppress=$id"); done
    cppcheck --project="$build/compile_commands.json" --file-filter="$src/src/*" \
      --enable=warning,performance,portability --inline-suppr --suppress=missingIncludeSystem "${suppress[@]}" \
      -j "$jobs" --template=gcc --error-exitcode=1 --output-file="$build/cppcheck.txt"
    cat "$build/cppcheck.txt"
    exit 0
fi
if [ "$CI_LANE" = strict ] || [ "$CI_LANE" = clang-tidy ]; then
    status=0
    cmake --build "$build" --parallel "$jobs" -- -k 0 2>&1 | tee "$build/build.log" || status=$?
    echo "Warnings by flag:"
    grep -o '\[-W[^]]*\]' "$build/build.log" | sort | uniq -c | sort -rn || true
    [ "$status" -eq 0 ]
    if [ "$CI_LANE" = clang-tidy ]; then
        run-clang-tidy-18 -p "$build" -clang-tidy-binary "$(command -v clang-tidy-18)" -quiet -j "$jobs" \
            -header-filter="^$src/src/" "^$src/src/" 2>&1 | tee "$build/clang-tidy.log"
    fi
    exit 0
fi
cmake --build "$build" --parallel "$jobs"
if [ "$CI_LANE" = rust ]; then
    cmake --install "$build"
    export CMAKE_PREFIX_PATH="$install:$CMAKE_PREFIX_PATH"
    export LD_LIBRARY_PATH="$install/lib:$install/lib64:$LD_LIBRARY_PATH"
    export PKG_CONFIG_PATH="$install/lib/pkgconfig:$install/lib64/pkgconfig:$PKG_CONFIG_PATH"
    export ECCODES_DEFINITION_PATH="$install/share/eccodes/definitions"
    export ECCODES_SAMPLES_PATH="$install/share/eccodes/samples"
    cd "$src/rust"
    rustc --version | grep '^rustc 1\.90\.'
    patches=(--config 'patch.crates-io.eckit-sys.git="https://github.com/ecmwf/eckit.git"' --config 'patch.crates-io.eckit-sys.rev="83b5f9b2fa7c330f0192ec710361519a81277a88"')
    cargo fmt --all --check
    cargo clippy "${patches[@]}" --workspace --all-targets --no-default-features --features system -- -D warnings
    cargo test "${patches[@]}" --workspace --no-default-features --features system
    exit 0
fi
ctest --test-dir "$build" --output-on-failure -L download_data -j 6 --repeat until-pass:5
mkdir -p "$build/Testing/Temporary"
cp "$src/.ci/ctest-cost-data.txt" "$build/Testing/Temporary/CTestCostData.txt"
ECCODES_ECKIT_GEO="$CI_GEO_ENV" ctest --test-dir "$build" --output-on-failure -LE download_data -j "$jobs" --output-junit "$build/ctest.xml"
cmake --install "$build"

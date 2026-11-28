#!/usr/bin/env bash
# Public-source substitute for ECMWF's private dependency artifacts.
set -euo pipefail
prefix="$RUNNER_TEMP/ecc01-deps"
src="$RUNNER_TEMP/ecc01-dep-src"
mkdir -p "$src" "$prefix"
export CC="$CI_CC" CXX="$CI_CXX"
export CMAKE_PREFIX_PATH="$prefix"
export LD_LIBRARY_PATH="$prefix/lib:$prefix/lib64:$prefix/lib/x86_64-linux-gnu:$(printenv LD_LIBRARY_PATH || true)"
export PKG_CONFIG_PATH="$prefix/lib/pkgconfig:$prefix/lib64/pkgconfig:$(printenv PKG_CONFIG_PATH || true)"
asroot=()
if [ "$(id -u)" != 0 ]; then asroot=(sudo); fi
"${asroot[@]}" apt-get update -qq
"${asroot[@]}" apt-get install -y --no-install-recommends ninja-build pkg-config libhdf5-dev zlib1g-dev libcurl4-openssl-dev libopenjp2-7-dev libpng-dev libssl-dev liblz4-dev libeigen3-dev libxxhash-dev uuid-dev libbz2-dev libzip-dev zipcmp zipmerge ziptool libproj-dev libshp-dev libsnappy-dev libncurses-dev liblapack-dev libxml2-dev
if [ "$CI_LANE" = cppcheck ]; then
    "${asroot[@]}" apt-get install -y --no-install-recommends cppcheck
fi
fetch()
{
    git init -q "$src/$1"
    git -C "$src/$1" fetch --depth 1 "https://github.com/$2.git" "$3"
    git -C "$src/$1" checkout -q --detach FETCH_HEAD
    test "$(git -C "$src/$1" rev-parse HEAD)" = "$3"
}
build_dep()
{
    name="$1"; shift
    cmake -S "$src/$name" -B "$src/$name-build" -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON "$@"
    cmake --build "$src/$name-build" --parallel 4
    cmake --install "$src/$name-build"
}
# Exact public ecbuild/eckit revisions recorded in upstream run 46089992102.
fetch ecbuild ecmwf/ecbuild 2364f39bfe9ea91816e50a02047b245ffdf4d5f3
build_dep ecbuild -DENABLE_TESTS=OFF
# libaec 1.1.4 satisfies the current upstream minimum; private artifact version not visible.
fetch libaec Deutsches-Klimarechenzentrum/libaec 7204505af7d6635734fc12a38d6bd0a6253c9c6d
build_dep libaec -DBUILD_TESTING=OFF
# Exact public NetCDF release version visible in the upstream configure log.
# HDF5 and other transitive libraries come from the container's package repository.
fetch netcdf Unidata/netcdf-c ad3d53827ab4c70f65a63eae7aad660da58e6cb5
build_dep netcdf -DNETCDF_ENABLE_TESTS=OFF -DNETCDF_ENABLE_EXAMPLES=OFF -DNETCDF_ENABLE_DAP=OFF -DNETCDF_ENABLE_NCZARR=OFF -DNETCDF_ENABLE_REMOTE_FUNCTIONALITY=OFF -DNETCDF_ENABLE_FILTER_SZIP=OFF
if [ "$CI_PRESET" = eckit-geo ] || [ "$CI_LANE" = rust ]; then
    fetch eckit ecmwf/eckit 83b5f9b2fa7c330f0192ec710361519a81277a88
    build_dep eckit -DENABLE_ECKIT_GEO=ON -DENABLE_MPI=OFF -DENABLE_TESTS=OFF -DENABLE_EXTRA_TESTS=OFF -DENABLE_BUILD_TOOLS=OFF
fi
{
    echo "CMAKE_PREFIX_PATH=$prefix"
    echo "LD_LIBRARY_PATH=$LD_LIBRARY_PATH"
    echo "PKG_CONFIG_PATH=$PKG_CONFIG_PATH"
} >> "$GITHUB_ENV"

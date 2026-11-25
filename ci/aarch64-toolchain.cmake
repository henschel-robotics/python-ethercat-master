# CMake toolchain file: cross-compile for Linux/aarch64 (e.g. Raspberry Pi)
# with the distro gcc-aarch64-linux-gnu toolchain.
# Used by .github/workflows/release.yml; also works locally:
#   sudo apt install gcc-aarch64-linux-gnu
#   cmake -B build-arm64 -DCMAKE_TOOLCHAIN_FILE=ci/aarch64-toolchain.cmake

set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)
set(CMAKE_C_COMPILER aarch64-linux-gnu-gcc)
set(CMAKE_CXX_COMPILER aarch64-linux-gnu-g++)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)

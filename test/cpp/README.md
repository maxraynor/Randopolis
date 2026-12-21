# C++ tests

This folder contains C and C++ tests for Randopolis, a fork of Archipelago. The current CMake files add the `intset` tests to the `test_default` GoogleTest target.

## Adding a Test

### GoogleTest

To add GoogleTests, create a directory with:

 * one or more `test_*.cpp` files that define tests using the [GoogleTest API](https://google.github.io/googletest/)
 * a `CMakeLists.txt` that adds those files to the `test_default` target with [`target_sources`](https://cmake.org/cmake/help/latest/command/target_sources.html)

### CTest

If GoogleTest is not suitable for a test, or its build flags, sources, or libraries are incompatible, define a separate executable and register it with `add_test`, following the CMake files in this directory.

## Running Tests

Install [CMake](https://cmake.org/) and GoogleTest, and make sure CMake can find GoogleTest with [`FindGTest`](https://cmake.org/cmake/help/latest/module/FindGTest.html). From the repository root, configure, build, and run the C++ tests:

```sh
cmake -S test/cpp -B test/cpp/build -DCMAKE_BUILD_TYPE=Release
cmake --build test/cpp/build --config Release
ctest --test-dir test/cpp/build -C Release --output-on-failure
```

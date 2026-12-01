cmake_minimum_required(VERSION 3.24)
project(VentBenchController LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(ventbench_pid SHARED src/pid.cpp src/pid_c.cpp)
target_include_directories(ventbench_pid PUBLIC include)

include(CTest)
if(BUILD_TESTING)
  include(FetchContent)
  FetchContent_Declare(
    googletest
    URL https://github.com/google/googletest/archive/refs/tags/v1.15.2.tar.gz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
  )
  FetchContent_MakeAvailable(googletest)
  add_executable(test_pid tests/test_pid.cpp)
  target_link_libraries(test_pid PRIVATE ventbench_pid GTest::gtest_main)
  include(GoogleTest)
  gtest_discover_tests(test_pid)
endif()

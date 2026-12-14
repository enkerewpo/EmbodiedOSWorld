cmake_minimum_required(VERSION 3.18)
project(eow_vulkan_rt LANGUAGES CXX)

find_package(Vulkan 1.2 REQUIRED)
find_program(GLSLANG_VALIDATOR NAMES glslangValidator glslang HINTS "$ENV{VULKAN_SDK}/Bin" REQUIRED)

set(SHADER_BINARY "${CMAKE_CURRENT_BINARY_DIR}/ray_query.spv")
add_custom_command(
    OUTPUT "${SHADER_BINARY}"
    COMMAND "${GLSLANG_VALIDATOR}" --target-env vulkan1.2 -V -S comp
            "${CMAKE_CURRENT_SOURCE_DIR}/ray_query.comp" -o "${SHADER_BINARY}"
    DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/ray_query.comp"
    VERBATIM)
add_custom_target(eow_vulkan_spirv DEPENDS "${SHADER_BINARY}")
add_library(eow_vulkan_rt SHARED backend.cpp)
add_dependencies(eow_vulkan_rt eow_vulkan_spirv)
target_compile_features(eow_vulkan_rt PRIVATE cxx_std_17)
target_link_libraries(eow_vulkan_rt PRIVATE Vulkan::Vulkan)
set_target_properties(eow_vulkan_rt PROPERTIES
    CXX_VISIBILITY_PRESET hidden
    LIBRARY_OUTPUT_DIRECTORY "$<1:${CMAKE_CURRENT_BINARY_DIR}>"
    RUNTIME_OUTPUT_DIRECTORY "$<1:${CMAKE_CURRENT_BINARY_DIR}>")

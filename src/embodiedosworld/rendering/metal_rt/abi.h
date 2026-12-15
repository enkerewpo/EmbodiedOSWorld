#pragma once

#include <cstddef>
#include <cstdint>

// This C ABI is mirrored by metal_rt_backend.py; no Python or NumPy headers
// are necessary to build the native library.
struct EowMesh {
    const float *positions;
    uint32_t vertex_count;
    const uint32_t *triangles;
    uint32_t triangle_count;
    float rgb[3], roughness, metallic;
    const float *normals;
    const float *uvs;
    const uint8_t *texture;
    uint32_t texture_width, texture_height;
};
struct MeshInfo {
    uint32_t offsets[4];
    float base_roughness[4];
    float metal_pad[4];
    uint32_t texture_info[4];
};
struct ImageSize { uint32_t width, height, cameras, light_count; };
static_assert(sizeof(EowMesh)==80 && sizeof(MeshInfo)==64 && sizeof(ImageSize)==16);
static_assert(offsetof(EowMesh, triangles)==16 && offsetof(EowMesh, rgb)==28);
static_assert(offsetof(EowMesh, normals)==48);
static_assert(offsetof(EowMesh, uvs)==56 && offsetof(EowMesh, texture)==64);
static_assert(offsetof(EowMesh, texture_width)==72 && offsetof(MeshInfo, texture_info)==48);
static_assert(sizeof(float)==4 && sizeof(uint32_t)==4);
constexpr size_t camera_bytes = 6*4*sizeof(float);
constexpr size_t pose_bytes = 16*sizeof(float);
constexpr size_t tuple_bytes = 3*sizeof(uint32_t);
constexpr size_t light_bytes = 16*sizeof(float);

inline void pack_instance_transform(const float *matrix, float *columns) {
    // Top three rows of a column-vector transform, by column as required by
    // Metal's MTLPackedFloat4x3. The fourth column contains the translation.
    for (size_t column=0; column<4; ++column)
        for (size_t row=0; row<3; ++row)
            columns[column*3+row] = matrix[row*4+column];
}

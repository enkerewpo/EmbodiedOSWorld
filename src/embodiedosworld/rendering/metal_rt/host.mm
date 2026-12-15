#import <Foundation/Foundation.h>
#import <Metal/Metal.h>

#include "abi.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <unordered_map>
#include <vector>

static_assert(sizeof(MTLPackedFloat4x3)==12*sizeof(float));

@interface EOWMetalState : NSObject
@property(nonatomic,strong) id<MTLDevice> device;
@property(nonatomic,strong) id<MTLCommandQueue> queue;
@property(nonatomic,strong) id<MTLComputePipelineState> pipeline;
@property(nonatomic,strong) id<MTLComputePipelineState> filterPipeline;
@property(nonatomic,strong) NSArray<id<MTLAccelerationStructure>> *blas;
@property(nonatomic,strong) MTLInstanceAccelerationStructureDescriptor *instanceDescriptor;
@property(nonatomic,strong) id<MTLAccelerationStructure> tlas;
@property(nonatomic,strong) id<MTLBuffer> vertexBuffer, triangleBuffer, materials, normals;
@property(nonatomic,strong) id<MTLBuffer> uvs, texels;
@property(nonatomic,strong) id<MTLBuffer> instanceBuffer, poses, scratch;
@property(nonatomic,strong) id<MTLBuffer> cameras, rgba, depth, lights;
@property(nonatomic,strong) id<MTLBuffer> rawColor, guide;
@property(nonatomic,assign) uint32_t width, height, nmesh;
@property(nonatomic,assign) size_t cameraCapacity;
@property(nonatomic,assign) BOOL built;
@end
@implementation EOWMetalState
@end

static void copy_message(char *dst, size_t size, const char *src) {
    if (dst && size) std::snprintf(dst, size, "%s", src ?: "Unknown Metal failure");
}

static const char *describe(NSError *error) {
    return error ? error.localizedDescription.UTF8String : "Metal returned no error details";
}

static void require(bool success, const char *message) {
    if (!success) throw std::runtime_error(message);
}

static id<MTLBuffer> buffer(id<MTLDevice> device, size_t bytes, MTLResourceOptions options) {
    bytes = std::max(size_t(1), bytes);
    require(bytes <= device.maxBufferLength, "Metal buffer exceeds the device maximum length");
    id<MTLBuffer> result = [device newBufferWithLength:bytes options:options];
    require(result != nil, "Metal buffer allocation failed");
    return result;
}

static void submit(id<MTLCommandBuffer> command) {
    [command commit];
    [command waitUntilCompleted];
    require(command.status == MTLCommandBufferStatusCompleted, describe(command.error));
}

static id<MTLDevice> hardware_device() {
    if (@available(macOS 14.0, *)) {
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        require(device != nil, "No Metal device");
        // supportsRaytracing alone also accepts GPUs that emulate traversal
        // with general compute. Apple documents dedicated traversal in Apple9.
        bool family = [device supportsFamily:MTLGPUFamilyApple9];
#if __MAC_OS_X_VERSION_MAX_ALLOWED >= 260000
        if (@available(macOS 26.0, *)) family = family || [device supportsFamily:MTLGPUFamilyApple10];
#endif
        require(family && device.supportsRaytracing,
                "Apple hardware ray tracing requires a supported Apple Family 9+ GPU (M3 or newer)");
        return device;
    }
    throw std::runtime_error("Metal hardware ray tracing requires macOS 14 or newer");
}

static void create_scene(EOWMetalState *state, const EowMesh *meshes, uint32_t count) {
    require(count > 0 && meshes, "Metal ray tracing requires at least one triangle mesh");
    std::vector<MeshInfo> material(count);
    size_t vertices = 0, triangles = 0, texels = 256;
    std::unordered_map<const uint8_t *, uint32_t> texture_mesh, roughness_mesh;
    for (uint32_t i=0; i<count; ++i) {
        const EowMesh &mesh = meshes[i];
        require(mesh.positions && mesh.triangles && mesh.normals && mesh.uvs && mesh.vertex_count && mesh.triangle_count,
                "An empty mesh reached the Metal acceleration structure builder");
        material[i].offsets[0] = uint32_t(vertices);
        material[i].offsets[1] = uint32_t(triangles);
        std::copy(mesh.rgb, mesh.rgb+3, material[i].base_roughness);
        material[i].base_roughness[3] = mesh.roughness;
        material[i].metal_pad[0] = mesh.metallic;
        material[i].metal_pad[1] = mesh.casts_shadow ? 1.f : 0.f;
        material[i].metal_pad[2] = mesh.emission;
        require(mesh.texture ? mesh.texture_width && mesh.texture_height :
                !mesh.texture_width && !mesh.texture_height, "Invalid Metal texture dimensions");
        if (mesh.texture) {
            auto [entry, added] = texture_mesh.emplace(mesh.texture, i);
            if (added) {
                const uint64_t pixels = uint64_t(mesh.texture_width)*mesh.texture_height;
                require(pixels <= UINT32_MAX-texels, "Too many Metal texture texels");
                material[i].texture_info[0] = uint32_t(texels);
                texels += pixels;
            } else {
                const EowMesh &first = meshes[entry->second];
                require(first.texture_width == mesh.texture_width && first.texture_height == mesh.texture_height,
                        "Inconsistent shared Metal texture dimensions");
                material[i].texture_info[0] = material[entry->second].texture_info[0];
            }
            material[i].texture_info[1] = mesh.texture_width;
            material[i].texture_info[2] = mesh.texture_height;
        }
        require(mesh.roughness_texture ? mesh.roughness_width && mesh.roughness_height :
                !mesh.roughness_width && !mesh.roughness_height, "Invalid Metal roughness dimensions");
        if (mesh.roughness_texture) {
            auto [entry, added] = roughness_mesh.emplace(mesh.roughness_texture, i);
            if (added) {
                const uint64_t pixels = uint64_t(mesh.roughness_width)*mesh.roughness_height;
                require(pixels <= UINT32_MAX-texels, "Too many Metal roughness texels");
                material[i].roughness_info[0] = uint32_t(texels);
                texels += pixels;
            } else {
                const EowMesh &first = meshes[entry->second];
                require(first.roughness_width == mesh.roughness_width && first.roughness_height == mesh.roughness_height,
                        "Inconsistent shared Metal roughness dimensions");
                material[i].roughness_info[0] = material[entry->second].roughness_info[0];
            }
            material[i].roughness_info[1] = mesh.roughness_width;
            material[i].roughness_info[2] = mesh.roughness_height;
        }
        vertices += mesh.vertex_count;
        triangles += mesh.triangle_count;
        require(vertices <= UINT32_MAX && triangles <= UINT32_MAX, "Too many Metal vertices or triangles");
    }

    id<MTLDevice> device = state.device;
    state.vertexBuffer = buffer(device, vertices*tuple_bytes, MTLResourceStorageModeShared);
    state.normals = buffer(device, vertices*tuple_bytes, MTLResourceStorageModeShared);
    state.uvs = buffer(device, vertices*2*sizeof(float), MTLResourceStorageModeShared);
    state.texels = buffer(device, std::max(size_t(1), texels)*sizeof(uint32_t), MTLResourceStorageModeShared);
    for (uint32_t i=0; i<256; ++i) {
        const float c = float(i)/255.f;
        static_cast<float *>(state.texels.contents)[i] = c <= .04045f ? c/12.92f : std::pow((c+.055f)/1.055f,2.4f);
    }
    state.triangleBuffer = buffer(device, triangles*tuple_bytes, MTLResourceStorageModeShared);
    state.materials = buffer(device, count*sizeof(MeshInfo), MTLResourceStorageModeShared);
    std::memcpy(state.materials.contents, material.data(), count*sizeof(MeshInfo));
    auto *vertex_ptr = static_cast<uint8_t *>(state.vertexBuffer.contents);
    auto *normal_ptr = static_cast<uint8_t *>(state.normals.contents);
    auto *triangle_ptr = static_cast<uint8_t *>(state.triangleBuffer.contents);
    for (const auto &[pixels, index] : texture_mesh) {
        const EowMesh &mesh = meshes[index];
        std::memcpy(static_cast<uint32_t *>(state.texels.contents)+material[index].texture_info[0],
                    pixels, size_t(mesh.texture_width)*mesh.texture_height*sizeof(uint32_t));
    }
    for (const auto &[pixels, index] : roughness_mesh) {
        const EowMesh &mesh = meshes[index];
        std::memcpy(static_cast<uint32_t *>(state.texels.contents)+material[index].roughness_info[0],
                    pixels, size_t(mesh.roughness_width)*mesh.roughness_height*sizeof(uint32_t));
    }

    auto *descriptors = [NSMutableArray<MTLPrimitiveAccelerationStructureDescriptor *> array];
    auto *structures = [NSMutableArray<id<MTLAccelerationStructure>> array];
    size_t scratch_size = 0;
    for (uint32_t i=0; i<count; ++i) {
        const EowMesh &mesh = meshes[i];
        const size_t vertex_offset = size_t(material[i].offsets[0])*tuple_bytes;
        const size_t triangle_offset = size_t(material[i].offsets[1])*tuple_bytes;
        std::memcpy(vertex_ptr+vertex_offset, mesh.positions, mesh.vertex_count*tuple_bytes);
        std::memcpy(normal_ptr+vertex_offset, mesh.normals, mesh.vertex_count*tuple_bytes);
        std::memcpy(static_cast<float *>(state.uvs.contents)+size_t(material[i].offsets[0])*2,
                    mesh.uvs, size_t(mesh.vertex_count)*2*sizeof(float));
        std::memcpy(triangle_ptr+triangle_offset, mesh.triangles, mesh.triangle_count*tuple_bytes);
        auto *geometry = [MTLAccelerationStructureTriangleGeometryDescriptor descriptor];
        geometry.vertexBuffer = state.vertexBuffer;
        geometry.vertexBufferOffset = vertex_offset;
        geometry.vertexStride = tuple_bytes;
        geometry.vertexFormat = MTLAttributeFormatFloat3;
        geometry.indexBuffer = state.triangleBuffer;
        geometry.indexBufferOffset = triangle_offset;
        geometry.indexType = MTLIndexTypeUInt32;
        geometry.triangleCount = mesh.triangle_count;
        geometry.opaque = YES;
        auto *primitive = [MTLPrimitiveAccelerationStructureDescriptor descriptor];
        primitive.geometryDescriptors = @[geometry];
        const MTLAccelerationStructureSizes sizes = [device accelerationStructureSizesWithDescriptor:primitive];
        id<MTLAccelerationStructure> structure = [device newAccelerationStructureWithSize:sizes.accelerationStructureSize];
        require(structure != nil, "Metal triangle acceleration structure allocation failed");
        [structures addObject:structure];
        [descriptors addObject:primitive];
        scratch_size = std::max(scratch_size, size_t(sizes.buildScratchBufferSize));
    }
    // Build once. Separate encoders on the same tracked queue permit reuse
    // of one scratch allocation across primitive builds instead of one per mesh.
    id<MTLBuffer> scratch = buffer(device, scratch_size, MTLResourceStorageModePrivate);
    id<MTLCommandBuffer> command = [state.queue commandBuffer];
    require(command != nil, "Could not start Metal geometry build");
    for (uint32_t i=0; i<count; ++i) {
        id<MTLAccelerationStructureCommandEncoder> encoder = [command accelerationStructureCommandEncoder];
        require(encoder != nil, "Could not start Metal geometry encoder");
        [encoder buildAccelerationStructure:structures[i] descriptor:descriptors[i]
                              scratchBuffer:scratch scratchBufferOffset:0];
        [encoder endEncoding];
    }
    submit(command);
    state.blas = structures;
    state.nmesh = count;

    state.instanceBuffer = buffer(device, count*sizeof(MTLAccelerationStructureInstanceDescriptor),
                                  MTLResourceStorageModeShared);
    state.poses = buffer(device, count*pose_bytes, MTLResourceStorageModeShared);
    state.instanceDescriptor = [MTLInstanceAccelerationStructureDescriptor descriptor];
    state.instanceDescriptor.instancedAccelerationStructures = state.blas;
    state.instanceDescriptor.instanceDescriptorBuffer = state.instanceBuffer;
    state.instanceDescriptor.instanceCount = count;
    state.instanceDescriptor.instanceDescriptorStride = sizeof(MTLAccelerationStructureInstanceDescriptor);
    state.instanceDescriptor.usage = MTLAccelerationStructureUsageRefit;
    const MTLAccelerationStructureSizes sizes = [device accelerationStructureSizesWithDescriptor:state.instanceDescriptor];
    state.tlas = [device newAccelerationStructureWithSize:sizes.accelerationStructureSize];
    require(state.tlas != nil, "Metal instance acceleration structure allocation failed");
    state.scratch = buffer(device, std::max(sizes.buildScratchBufferSize, sizes.refitScratchBufferSize),
                           MTLResourceStorageModePrivate);
}

static void update_instances(EOWMetalState *state, id<MTLCommandBuffer> command, const float *transforms) {
    // Python and the shader use rows of a standard column-vector matrix.
    // Metal's packed 4x3 scene instance transform stores the 3 rows by column.
    auto *instances = static_cast<MTLAccelerationStructureInstanceDescriptor *>(state.instanceBuffer.contents);
    std::memcpy(state.poses.contents, transforms, state.nmesh*pose_bytes);
    for (uint32_t i=0; i<state.nmesh; ++i) {
        const float *matrix = transforms+i*16;
        float columns[12];
        pack_instance_transform(matrix, columns);
        MTLAccelerationStructureInstanceDescriptor &instance = instances[i];
        std::memcpy(&instance.transformationMatrix, columns, sizeof(columns));
        instance.options = MTLAccelerationStructureInstanceOptionOpaque;
        // Bit 0 is camera/ordinary rays; bit 1 is physical shadow visibility.
        instance.mask = 1u | (static_cast<const MeshInfo *>(state.materials.contents)[i].metal_pad[1] > .5f ? 2u : 0u);
        instance.accelerationStructureIndex = i;
        instance.intersectionFunctionTableOffset = 0;
    }
    id<MTLAccelerationStructureCommandEncoder> encoder = [command accelerationStructureCommandEncoder];
    require(encoder != nil, "Could not start Metal instance encoder");
    if (state.built) {
        [encoder refitAccelerationStructure:state.tlas descriptor:state.instanceDescriptor
                                 destination:nil scratchBuffer:state.scratch scratchBufferOffset:0];
    } else {
        [encoder buildAccelerationStructure:state.tlas descriptor:state.instanceDescriptor
                              scratchBuffer:state.scratch scratchBufferOffset:0];
    }
    [encoder endEncoding];
}

extern "C" void *eow_metal_create(const char *shader_path, uint32_t width, uint32_t height,
                                   const EowMesh *meshes, uint32_t count,
                                   char *device_name, size_t device_name_size,
                                   char *error, size_t error_size) {
    @autoreleasepool {
        @try {
            try {
                require(width > 0 && height > 0 && shader_path, "Invalid Metal image dimensions or shader path");
                require(uint64_t(width)*height <= UINT32_MAX/(4*SCALE*SCALE), "Metal image is too large");
                EOWMetalState *state = [EOWMetalState new];
                state.device = hardware_device();
                state.queue = [state.device newCommandQueue];
                require(state.queue != nil, "Could not create a Metal command queue");
                state.width = width;
                state.height = height;

                NSError *native_error = nil;
                NSURL *source_url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:shader_path]];
                NSString *source = [NSString stringWithContentsOfURL:source_url encoding:NSUTF8StringEncoding
                                                              error:&native_error];
                require(source != nil, describe(native_error));
                auto *options = [MTLCompileOptions new];
                options.languageVersion = MTLLanguageVersion3_1;
                options.fastMathEnabled = NO;
                id<MTLLibrary> library = [state.device newLibraryWithSource:source options:options error:&native_error];
                require(library != nil, describe(native_error));
                id<MTLFunction> shader = [library newFunctionWithName:@"eow_trace_rgbd"];
                require(shader != nil, "Missing eow_trace_rgbd Metal shader");
                state.pipeline = [state.device newComputePipelineStateWithFunction:shader error:&native_error];
                require(state.pipeline != nil, describe(native_error));
                id<MTLFunction> filter = [library newFunctionWithName:@"eow_filter_rgb"];
                require(filter != nil, "Missing eow_filter_rgb Metal shader");
                state.filterPipeline = [state.device newComputePipelineStateWithFunction:filter error:&native_error];
                require(state.filterPipeline != nil, describe(native_error));
                create_scene(state, meshes, count);
                copy_message(device_name, device_name_size, state.device.name.UTF8String);
                return (__bridge_retained void *)state;
            } catch (const std::exception &failure) {
                copy_message(error, error_size, failure.what());
            }
        } @catch (NSException *failure) {
            copy_message(error, error_size, failure.reason.UTF8String);
        }
        return nullptr;
    }
}

extern "C" uint32_t eow_metal_abi() { return 8; }

extern "C" int eow_metal_render(void *handle, const float *transforms, int update,
                                 const float *cameras, uint32_t nview,
                                 const float *lights, uint32_t light_count, uint8_t *rgba,
                                 float *depth, char *error, size_t error_size) {
    @autoreleasepool {
        @try {
            try {
                require(handle && transforms && cameras && rgba && depth && nview>0 && (!light_count || lights),
                        "Missing Metal RGB-D input or output buffer");
                EOWMetalState *state = (__bridge EOWMetalState *)handle;
                const uint64_t frame_pixels = uint64_t(state.width)*state.height;
                require(frame_pixels <= UINT32_MAX/(4*SCALE*SCALE)/nview, "Metal RGB-D batch is too large");
                const size_t pixels = frame_pixels*nview;
                require(pixels <= state.device.maxBufferLength/(SCALE*SCALE*16*sizeof(float)),
                        "Metal supersampled RGB buffer exceeds the device maximum length");
                if (state.cameraCapacity < nview) {
                    state.cameras = buffer(state.device, nview*camera_bytes, MTLResourceStorageModeShared);
                    state.rgba = buffer(state.device, pixels*4, MTLResourceStorageModeShared);
                    state.depth = buffer(state.device, pixels*sizeof(float), MTLResourceStorageModeShared);
                    state.rawColor = buffer(state.device, pixels*SCALE*SCALE*16*sizeof(float), MTLResourceStorageModePrivate);
                    state.guide = buffer(state.device, pixels*SCALE*SCALE*8*sizeof(float), MTLResourceStorageModePrivate);
                    state.cameraCapacity = nview;
                }
                std::memcpy(state.cameras.contents, cameras, nview*camera_bytes);
                const size_t light_size = std::max(size_t(1), size_t(light_count))*light_bytes;
                if (!state.lights || state.lights.length < light_size)
                    state.lights = buffer(state.device, light_size, MTLResourceStorageModeShared);
                if (light_count) std::memcpy(state.lights.contents, lights, light_count*light_bytes);
                id<MTLCommandBuffer> command = [state.queue commandBuffer];
                require(command != nil, "Could not start Metal RGB-D command buffer");
                if (update || !state.built) update_instances(state,command,transforms);
                id<MTLComputeCommandEncoder> encoder = [command computeCommandEncoder];
                require(encoder != nil, "Could not start Metal RGB-D compute encoder");
                [encoder setComputePipelineState:state.pipeline];
                [encoder setAccelerationStructure:state.tlas atBufferIndex:0];
                // The TLAS references these resources indirectly. Explicitly
                // declare them resident for this dispatch.
                for (id<MTLAccelerationStructure> primitive in state.blas)
                    [encoder useResource:primitive usage:MTLResourceUsageRead];
                [encoder setBuffer:state.vertexBuffer offset:0 atIndex:1];
                [encoder setBuffer:state.triangleBuffer offset:0 atIndex:2];
                [encoder setBuffer:state.materials offset:0 atIndex:3];
                [encoder setBuffer:state.poses offset:0 atIndex:4];
                [encoder setBuffer:state.cameras offset:0 atIndex:5];
                [encoder setBuffer:state.rgba offset:0 atIndex:6];
                [encoder setBuffer:state.depth offset:0 atIndex:7];
                const ImageSize size{SCALE*state.width,SCALE*state.height,nview,light_count};
                [encoder setBytes:&size length:sizeof(size) atIndex:8];
                [encoder setBuffer:state.lights offset:0 atIndex:9];
                [encoder setBuffer:state.normals offset:0 atIndex:10];
                [encoder setBuffer:state.uvs offset:0 atIndex:11];
                [encoder setBuffer:state.texels offset:0 atIndex:12];
                [encoder setBuffer:state.rawColor offset:0 atIndex:13];
                [encoder setBuffer:state.guide offset:0 atIndex:14];
                const NSUInteger w = state.pipeline.threadExecutionWidth;
                const NSUInteger h = std::max(NSUInteger(1), std::min(NSUInteger(4),
                    state.pipeline.maxTotalThreadsPerThreadgroup/w));
                [encoder dispatchThreads:MTLSizeMake(size.width,size.height,nview)
                     threadsPerThreadgroup:MTLSizeMake(w,h,1)];
                [encoder endEncoding];
                // Each encoder completes its writes before the next reads the
                // tracked ping-pong buffers. No CPU waits between filter passes.
                for (uint32_t stage=0; stage<9; ++stage) {
                    encoder = [command computeCommandEncoder];
                    require(encoder != nil, "Could not start Metal RGB filter encoder");
                    [encoder setComputePipelineState:state.filterPipeline];
                    [encoder setBuffer:state.rawColor offset:0 atIndex:0];
                    [encoder setBuffer:state.guide offset:0 atIndex:1];
                    [encoder setBuffer:state.rgba offset:0 atIndex:2];
                    [encoder setBytes:&size length:sizeof(size) atIndex:3];
                    [encoder setBytes:&stage length:sizeof(stage) atIndex:4];
                    [encoder setBuffer:state.cameras offset:0 atIndex:5];
                    const NSUInteger fw = state.filterPipeline.threadExecutionWidth;
                    const NSUInteger fh = std::max(NSUInteger(1), std::min(NSUInteger(4),
                        state.filterPipeline.maxTotalThreadsPerThreadgroup/fw));
                    [encoder dispatchThreads:MTLSizeMake(size.width/(stage == 8 ? SCALE : 1),size.height/(stage == 8 ? SCALE : 1),nview)
                         threadsPerThreadgroup:MTLSizeMake(fw,fh,1)];
                    [encoder endEncoding];
                }
                submit(command);
                state.built = YES;
                std::memcpy(rgba, state.rgba.contents, pixels*4);
                std::memcpy(depth, state.depth.contents, pixels*sizeof(float));
                return 0;
            } catch (const std::exception &failure) {
                copy_message(error, error_size, failure.what());
            }
        } @catch (NSException *failure) {
            copy_message(error, error_size, failure.reason.UTF8String);
        }
        return -1;
    }
}

extern "C" void eow_metal_destroy(void *handle) {
    @autoreleasepool {
        if (handle) {
            EOWMetalState *state = (__bridge_transfer EOWMetalState *)handle;
            (void)state;
        }
    }
}


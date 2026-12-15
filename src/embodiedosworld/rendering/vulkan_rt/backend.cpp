// Optional Vulkan 1.2 triangle ray-query backend. No software/raster path.
#include <vulkan/vulkan.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

#ifdef _WIN32
#define EOW_EXPORT extern "C" __declspec(dllexport)
#else
#define EOW_EXPORT extern "C" __attribute__((visibility("default")))
#endif

namespace {
struct Mesh {
    const float* positions;
    uint32_t vertex_count;
    const uint32_t* triangles;
    uint32_t triangle_count;
    float color[3];
    float roughness, metallic;
    const float* normals;
    const float* uvs;
    const uint8_t* texture;
    uint32_t texture_width, texture_height;
    uint32_t casts_shadow;
    float emission;
    const uint8_t* roughness_texture;
    uint32_t roughness_width, roughness_height;
};
static_assert(sizeof(Mesh) == 104 && offsetof(Mesh, normals) == 48 && offsetof(Mesh, uvs) == 56 &&
              offsetof(Mesh, texture) == 64 && offsetof(Mesh, texture_width) == 72 && offsetof(Mesh, casts_shadow) == 80 && offsetof(Mesh, emission) == 84, "Python mesh ABI");

static_assert(offsetof(Mesh, roughness_texture)==88 && offsetof(Mesh, roughness_width)==96);

struct Info {
    char device[VK_MAX_PHYSICAL_DEVICE_NAME_SIZE];
    char driver[VK_MAX_DRIVER_NAME_SIZE];
    uint32_t vendor_id, device_id, api_version, driver_version, physical_index;
    uint8_t uuid[VK_UUID_SIZE];
};

struct alignas(16) Camera {
    float eye[4], right[4], up[4], forward[4], k[4], clip[4];
    uint32_t image[4];
};
static_assert(sizeof(Camera) == 112, "GLSL push constant layout");

struct alignas(16) Surface {
    float color[4];
    float pbr[4];
    uint32_t geometry[4];
    uint32_t texture_info[4], roughness_info[4];
};
static_assert(offsetof(Surface, roughness_info)==64);
static_assert(sizeof(Surface) == 80 && offsetof(Surface, texture_info) == 48, "GLSL std430 material layout");

void checked(VkResult result, const char* operation) {
    if (result != VK_SUCCESS)
        throw std::runtime_error(std::string(operation) + " (VkResult " + std::to_string(result) + ")");
}

void message(char* out, size_t capacity, const char* str) {
    if (out && capacity) std::snprintf(out, capacity, "%s", str);
}

VkDeviceAddress aligned(VkDeviceAddress x, VkDeviceSize alignment) {
    return (x + alignment - 1) & ~(alignment - 1);
}

template <typename T> T vkstruct(VkStructureType type) {
    T value{};
    value.sType = type;
    return value;
}

struct Buffer {
    VkBuffer handle{};
    VkDeviceMemory memory{};
    VkDeviceAddress address{};
    void* mapped{};
    VkDeviceSize size{};
};
struct Accel {
    VkAccelerationStructureKHR handle{};
    VkDeviceAddress address{};
};

class Context {
public:
    VkInstance instance{};
    VkPhysicalDevice physical{};
    VkDevice device{};
    VkQueue queue{};
    VkCommandPool commands{};
    VkCommandBuffer command{};
    VkFence fence{};
    VkDescriptorSetLayout descriptor_layout{};
    VkDescriptorPool descriptors{};
    VkDescriptorSet descriptor{};
    VkPipelineLayout layout{};
    VkPipeline pipeline{};
    VkShaderModule shader{};
    VkPhysicalDeviceMemoryProperties memory{};
    VkPhysicalDeviceProperties properties{};
    VkPhysicalDeviceAccelerationStructurePropertiesKHR as_properties =
        vkstruct<VkPhysicalDeviceAccelerationStructurePropertiesKHR>(
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_PROPERTIES_KHR);
    PFN_vkCreateAccelerationStructureKHR create_as{};
    PFN_vkDestroyAccelerationStructureKHR destroy_as{};
    PFN_vkGetAccelerationStructureBuildSizesKHR size_as{};
    PFN_vkCmdBuildAccelerationStructuresKHR build_as{};
    PFN_vkGetAccelerationStructureDeviceAddressKHR address_as{};
    std::vector<Buffer> buffers;
    std::vector<VkAccelerationStructureKHR> structures;
    std::vector<Accel> blas;
    Buffer vertices, indices, surfaces, instances, output, scratch, lights, normals, uvs, texels, radiance, guide;
    Accel tlas;
    VkAccelerationStructureGeometryKHR instance_geometry{};
    VkAccelerationStructureBuildGeometryInfoKHR tlas_build{};
    uint32_t width{}, height{}, max_views{};
    bool tlas_ready = false;

    ~Context() {
        if (device) {
            vkDeviceWaitIdle(device);
            if (pipeline) vkDestroyPipeline(device, pipeline, nullptr);
            if (shader) vkDestroyShaderModule(device, shader, nullptr);
            if (layout) vkDestroyPipelineLayout(device, layout, nullptr);
            if (descriptors) vkDestroyDescriptorPool(device, descriptors, nullptr);
            if (descriptor_layout) vkDestroyDescriptorSetLayout(device, descriptor_layout, nullptr);
            for (auto handle : structures) destroy_as(device, handle, nullptr);
            for (const auto& buffer : buffers) {
                if (buffer.mapped) vkUnmapMemory(device, buffer.memory);
                if (buffer.handle) vkDestroyBuffer(device, buffer.handle, nullptr);
                if (buffer.memory) vkFreeMemory(device, buffer.memory, nullptr);
            }
            if (fence) vkDestroyFence(device, fence, nullptr);
            if (commands) vkDestroyCommandPool(device, commands, nullptr);
            vkDestroyDevice(device, nullptr);
        }
        if (instance) vkDestroyInstance(instance, nullptr);
    }

    void init_device(int wanted_device, Info& info) {
        auto app = vkstruct<VkApplicationInfo>(VK_STRUCTURE_TYPE_APPLICATION_INFO);
        app.pApplicationName = "EmbodiedOSWorld";
        app.apiVersion = VK_API_VERSION_1_2;
        auto ii = vkstruct<VkInstanceCreateInfo>(VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO);
        ii.pApplicationInfo = &app;
        checked(vkCreateInstance(&ii, nullptr, &instance), "Cannot create a Vulkan 1.2 instance");
        uint32_t count = 0;
        checked(vkEnumeratePhysicalDevices(instance, &count, nullptr), "Cannot enumerate Vulkan physical devices");
        std::vector<VkPhysicalDevice> devices(count);
        if (count) checked(vkEnumeratePhysicalDevices(instance, &count, devices.data()), "Cannot enumerate devices");
        uint32_t queue_family = 0;
        const std::array<const char*, 3> required{
            VK_KHR_ACCELERATION_STRUCTURE_EXTENSION_NAME, VK_KHR_RAY_QUERY_EXTENSION_NAME,
            VK_KHR_DEFERRED_HOST_OPERATIONS_EXTENSION_NAME};
        std::string seen;
        for (uint32_t index = 0; index < count; ++index) {
            if (wanted_device >= 0 && index != static_cast<uint32_t>(wanted_device)) continue;
            VkPhysicalDevice candidate = devices[index];
            auto props = vkstruct<VkPhysicalDeviceProperties2>(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2);
            auto ids = vkstruct<VkPhysicalDeviceIDProperties>(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES);
            auto driver = vkstruct<VkPhysicalDeviceDriverProperties>(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES);
            props.pNext = &ids; ids.pNext = &driver;
            vkGetPhysicalDeviceProperties2(candidate, &props);
            const auto& p = props.properties;
            seen += (seen.empty() ? "" : ", ") + std::string(p.deviceName);
            if (p.apiVersion < VK_API_VERSION_1_2) continue;
            // A software ICD (including lavapipe/SwiftShader) must never qualify.
            if (p.deviceType != VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU &&
                p.deviceType != VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU &&
                p.deviceType != VK_PHYSICAL_DEVICE_TYPE_VIRTUAL_GPU) continue;
            if (driver.driverID == VK_DRIVER_ID_MESA_LLVMPIPE ||
                driver.driverID == VK_DRIVER_ID_GOOGLE_SWIFTSHADER) continue;
            if (p.vendorID != 0x1002 && p.vendorID != 0x8086 && p.vendorID != 0x10de) continue;
            uint32_t n = 0;
            checked(vkEnumerateDeviceExtensionProperties(candidate, nullptr, &n, nullptr), "Cannot list Vulkan extensions");
            std::vector<VkExtensionProperties> available(n);
            if (n) checked(vkEnumerateDeviceExtensionProperties(candidate, nullptr, &n, available.data()),
                           "Cannot list Vulkan extensions");
            bool ok = true;
            for (auto ext : required)
                ok &= std::any_of(available.begin(), available.end(), [&](const auto& e) {
                    return std::strcmp(ext, e.extensionName) == 0;
                });
            if (!ok) continue;
            auto a = vkstruct<VkPhysicalDeviceAccelerationStructureFeaturesKHR>(
                VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR);
            auto r = vkstruct<VkPhysicalDeviceRayQueryFeaturesKHR>(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR);
            auto b = vkstruct<VkPhysicalDeviceBufferDeviceAddressFeatures>(
                VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES);
            auto f = vkstruct<VkPhysicalDeviceFeatures2>(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2);
            f.pNext = &a; a.pNext = &r; r.pNext = &b;
            vkGetPhysicalDeviceFeatures2(candidate, &f);
            if (!a.accelerationStructure || !r.rayQuery || !b.bufferDeviceAddress) continue;
            uint32_t nf = 0;
            vkGetPhysicalDeviceQueueFamilyProperties(candidate, &nf, nullptr);
            std::vector<VkQueueFamilyProperties> family(nf);
            vkGetPhysicalDeviceQueueFamilyProperties(candidate, &nf, family.data());
            auto it = std::find_if(family.begin(), family.end(), [](const auto& q) {
                return q.queueCount && (q.queueFlags & VK_QUEUE_COMPUTE_BIT);
            });
            if (it == family.end()) continue;
            physical = candidate; properties = p;
            queue_family = static_cast<uint32_t>(it - family.begin());
            std::snprintf(info.device, sizeof(info.device), "%s", p.deviceName);
            std::snprintf(info.driver, sizeof(info.driver), "%s", driver.driverName);
            std::memcpy(info.uuid, ids.deviceUUID, VK_UUID_SIZE);
            info.vendor_id = p.vendorID; info.device_id = p.deviceID; info.api_version = p.apiVersion;
            info.driver_version = p.driverVersion; info.physical_index = index;
            break;
        }
        if (!physical)
            throw std::runtime_error("No compatible hardware Vulkan device: need AMD/Intel/NVIDIA Vulkan 1.2, "
                "accelerationStructure, rayQuery and bufferDeviceAddress. Devices considered: " +
                (seen.empty() ? "none" : seen));

        auto a = vkstruct<VkPhysicalDeviceAccelerationStructureFeaturesKHR>(
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ACCELERATION_STRUCTURE_FEATURES_KHR);
        auto r = vkstruct<VkPhysicalDeviceRayQueryFeaturesKHR>(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_RAY_QUERY_FEATURES_KHR);
        auto b = vkstruct<VkPhysicalDeviceBufferDeviceAddressFeatures>(
            VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_BUFFER_DEVICE_ADDRESS_FEATURES);
        a.pNext = &r; r.pNext = &b;
        a.accelerationStructure = r.rayQuery = b.bufferDeviceAddress = VK_TRUE;
        float priority = 1.f;
        auto qi = vkstruct<VkDeviceQueueCreateInfo>(VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO);
        qi.queueFamilyIndex = queue_family; qi.queueCount = 1; qi.pQueuePriorities = &priority;
        auto di = vkstruct<VkDeviceCreateInfo>(VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO);
        di.pNext = &a; di.queueCreateInfoCount = 1; di.pQueueCreateInfos = &qi;
        di.enabledExtensionCount = static_cast<uint32_t>(required.size()); di.ppEnabledExtensionNames = required.data();
        checked(vkCreateDevice(physical, &di, nullptr, &device), "Cannot create Vulkan ray-query device");
        vkGetDeviceQueue(device, queue_family, 0, &queue);
        vkGetPhysicalDeviceMemoryProperties(physical, &memory);
        auto props = vkstruct<VkPhysicalDeviceProperties2>(VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2);
        props.pNext = &as_properties;
        vkGetPhysicalDeviceProperties2(physical, &props);
#define LOAD(var, symbol)         var = reinterpret_cast<PFN_##symbol>(vkGetDeviceProcAddr(device, #symbol));         if (!var) throw std::runtime_error("Missing Vulkan function: " #symbol)
        LOAD(create_as, vkCreateAccelerationStructureKHR);
        LOAD(destroy_as, vkDestroyAccelerationStructureKHR);
        LOAD(size_as, vkGetAccelerationStructureBuildSizesKHR);
        LOAD(build_as, vkCmdBuildAccelerationStructuresKHR);
        LOAD(address_as, vkGetAccelerationStructureDeviceAddressKHR);
#undef LOAD
        auto cp = vkstruct<VkCommandPoolCreateInfo>(VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO);
        cp.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT; cp.queueFamilyIndex = queue_family;
        checked(vkCreateCommandPool(device, &cp, nullptr, &commands), "Cannot create Vulkan command pool");
        auto ci = vkstruct<VkCommandBufferAllocateInfo>(VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO);
        ci.commandPool = commands; ci.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY; ci.commandBufferCount = 1;
        checked(vkAllocateCommandBuffers(device, &ci, &command), "Cannot allocate command buffer");
        auto fi = vkstruct<VkFenceCreateInfo>(VK_STRUCTURE_TYPE_FENCE_CREATE_INFO);
        checked(vkCreateFence(device, &fi, nullptr, &fence), "Cannot create GPU fence");
    }

    Buffer buffer(VkDeviceSize bytes, VkBufferUsageFlags usage, bool host) {
        if (!bytes) throw std::runtime_error("Zero sized buffer");
        buffers.emplace_back();
        Buffer& buf = buffers.back();
        buf.size = bytes;
        auto bi = vkstruct<VkBufferCreateInfo>(VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO);
        bi.size = bytes; bi.usage = usage; bi.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
        checked(vkCreateBuffer(device, &bi, nullptr, &buf.handle), "Cannot create Vulkan buffer");
        VkMemoryRequirements req{};
        vkGetBufferMemoryRequirements(device, buf.handle, &req);
        VkMemoryPropertyFlags wanted = host ? VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
            VK_MEMORY_PROPERTY_HOST_COHERENT_BIT : VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT;
        uint32_t type = 0;
        for (; type < memory.memoryTypeCount; ++type)
            if ((req.memoryTypeBits & (1u << type)) &&
                (memory.memoryTypes[type].propertyFlags & wanted) == wanted) break;
        if (type == memory.memoryTypeCount) throw std::runtime_error("No suitable Vulkan memory heap");
        auto flag = vkstruct<VkMemoryAllocateFlagsInfo>(VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_FLAGS_INFO);
        flag.flags = VK_MEMORY_ALLOCATE_DEVICE_ADDRESS_BIT;
        auto mi = vkstruct<VkMemoryAllocateInfo>(VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO);
        mi.allocationSize = req.size; mi.memoryTypeIndex = type;
        if (usage & VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT) mi.pNext = &flag;
        checked(vkAllocateMemory(device, &mi, nullptr, &buf.memory), "Cannot allocate Vulkan buffer memory");
        checked(vkBindBufferMemory(device, buf.handle, buf.memory, 0), "Cannot bind Vulkan buffer memory");
        if (host) checked(vkMapMemory(device, buf.memory, 0, bytes, 0, &buf.mapped), "Cannot map Vulkan buffer");
        if (mi.pNext) {
            auto ai = vkstruct<VkBufferDeviceAddressInfo>(VK_STRUCTURE_TYPE_BUFFER_DEVICE_ADDRESS_INFO);
            ai.buffer = buf.handle;
            buf.address = vkGetBufferDeviceAddress(device, &ai);
            if (!buf.address) throw std::runtime_error("Vulkan buffer device address is zero");
        }
        return buf;
    }

    Accel allocate_as(VkAccelerationStructureTypeKHR type, VkDeviceSize size) {
        const auto store = buffer(size, VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_STORAGE_BIT_KHR |
                                  VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT, false);
        auto ai = vkstruct<VkAccelerationStructureCreateInfoKHR>(VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_CREATE_INFO_KHR);
        ai.buffer = store.handle; ai.size = size; ai.type = type;
        structures.emplace_back();
        checked(create_as(device, &ai, nullptr, &structures.back()), "Cannot create Vulkan acceleration structure");
        auto addr = vkstruct<VkAccelerationStructureDeviceAddressInfoKHR>(
            VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_DEVICE_ADDRESS_INFO_KHR);
        addr.accelerationStructure = structures.back();
        Accel result{structures.back(), address_as(device, &addr)};
        if (!result.address) throw std::runtime_error("Vulkan acceleration structure device address is zero");
        return result;
    }

    void begin() {
        checked(vkResetCommandBuffer(command, 0), "Cannot reset Vulkan command");
        auto bi = vkstruct<VkCommandBufferBeginInfo>(VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO);
        bi.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
        checked(vkBeginCommandBuffer(command, &bi), "Cannot begin Vulkan command");
    }
    void submit() {
        checked(vkEndCommandBuffer(command), "Cannot end Vulkan command");
        auto si = vkstruct<VkSubmitInfo>(VK_STRUCTURE_TYPE_SUBMIT_INFO);
        si.commandBufferCount = 1; si.pCommandBuffers = &command;
        checked(vkResetFences(device, 1, &fence), "Cannot reset GPU fence");
        checked(vkQueueSubmit(queue, 1, &si, fence), "Cannot submit Vulkan command");
        checked(vkWaitForFences(device, 1, &fence, VK_TRUE, UINT64_MAX), "Cannot complete Vulkan command");
    }
    void barrier(VkPipelineStageFlags src, VkPipelineStageFlags dst, VkAccessFlags a, VkAccessFlags b) {
        auto m = vkstruct<VkMemoryBarrier>(VK_STRUCTURE_TYPE_MEMORY_BARRIER);
        m.srcAccessMask = a; m.dstAccessMask = b;
        vkCmdPipelineBarrier(command, src, dst, 0, 1, &m, 0, nullptr, 0, nullptr);
    }
    void build_geometry(const Mesh* mesh, uint32_t n) {
        if (!mesh || !n || n >= (1u << 24) || n > as_properties.maxInstanceCount)
            throw std::runtime_error("Unsupported Vulkan scene mesh/instance count");
        uint64_t nv = 0, ni = 0, nt = 256;
        std::vector<std::array<uint32_t, 4>> texture_info(n), roughness_info(n);
        std::unordered_map<const uint8_t*, uint32_t> texture_mesh, roughness_mesh;
        for (uint32_t i = 0; i < n; ++i) {
            if (!mesh[i].positions || !mesh[i].triangles || !mesh[i].normals || !mesh[i].uvs || !mesh[i].vertex_count ||
                !mesh[i].triangle_count || mesh[i].triangle_count > as_properties.maxPrimitiveCount)
                throw std::runtime_error("Vulkan RT requires non-empty indexed triangle geometry");
            nv += mesh[i].vertex_count; ni += uint64_t(mesh[i].triangle_count) * 3;
            const auto& m = mesh[i];
            if (m.texture ? !m.texture_width || !m.texture_height : m.texture_width || m.texture_height)
                throw std::runtime_error("Invalid Vulkan texture dimensions");
            if (m.texture) {
                auto [entry, added] = texture_mesh.emplace(m.texture, i);
                if (added) {
                    const uint64_t pixels = uint64_t(m.texture_width)*m.texture_height;
                    if (pixels > UINT32_MAX-nt) throw std::runtime_error("Too many Vulkan texture texels");
                    texture_info[i] = {uint32_t(nt), m.texture_width, m.texture_height, 0};
                    nt += pixels;
                } else {
                    texture_info[i] = texture_info[entry->second];
                    if (texture_info[i][1] != m.texture_width || texture_info[i][2] != m.texture_height)
                        throw std::runtime_error("Inconsistent shared Vulkan texture dimensions");
                }
            }
            if (m.roughness_texture ? !m.roughness_width || !m.roughness_height : m.roughness_width || m.roughness_height)
                throw std::runtime_error("Invalid Vulkan roughness dimensions");
            if (m.roughness_texture) {
                auto [entry, added] = roughness_mesh.emplace(m.roughness_texture, i);
                if (added) {
                    const uint64_t pixels = uint64_t(m.roughness_width)*m.roughness_height;
                    if (pixels > UINT32_MAX-nt) throw std::runtime_error("Too many Vulkan roughness texels");
                    roughness_info[i] = {uint32_t(nt), m.roughness_width, m.roughness_height, 0};
                    nt += pixels;
                } else {
                    roughness_info[i] = roughness_info[entry->second];
                    if (roughness_info[i][1] != m.roughness_width || roughness_info[i][2] != m.roughness_height)
                        throw std::runtime_error("Inconsistent shared Vulkan roughness dimensions");
                }
            }
        }
        const auto range = properties.limits.maxStorageBufferRange;
        if (nv * 16 > range || ni * 4 > range || uint64_t(n) * sizeof(Surface) > range || nt * 4 > range)
            throw std::runtime_error("Scene exceeds Vulkan storage buffer limits");
        constexpr auto input = VK_BUFFER_USAGE_ACCELERATION_STRUCTURE_BUILD_INPUT_READ_ONLY_BIT_KHR |
                               VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT;
        constexpr auto storage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
        vertices = buffer(nv * 16, input | storage, true);
        normals = buffer(nv * 16, storage, true);
        uvs = buffer(nv * 2 * sizeof(float), storage, true);
        texels = buffer(std::max(uint64_t(1), nt) * sizeof(uint32_t), storage, true);
        for (uint32_t i = 0; i < 256; ++i) {
            const float c = float(i)/255.f;
            static_cast<float*>(texels.mapped)[i] = c <= .04045f ? c/12.92f : std::pow((c+.055f)/1.055f,2.4f);
        }
        for (const auto& [pixels, index] : texture_mesh)
            std::memcpy(static_cast<uint32_t*>(texels.mapped)+texture_info[index][0], pixels,
                        uint64_t(mesh[index].texture_width)*mesh[index].texture_height*sizeof(uint32_t));
        for (const auto& [pixels, index] : roughness_mesh)
            std::memcpy(static_cast<uint32_t*>(texels.mapped)+roughness_info[index][0], pixels,
                        uint64_t(mesh[index].roughness_width)*mesh[index].roughness_height*sizeof(uint32_t));
        indices = buffer(ni * 4, input | storage, true);
        surfaces = buffer(uint64_t(n) * sizeof(Surface), storage, true);
        instances = buffer(uint64_t(n) * sizeof(VkAccelerationStructureInstanceKHR), input, true);
        std::vector<VkAccelerationStructureGeometryKHR> geometries(n);
        std::vector<VkAccelerationStructureBuildGeometryInfoKHR> builds(n);
        std::vector<VkAccelerationStructureBuildRangeInfoKHR> ranges(n);
        VkDeviceSize scratch_bytes = 0;
        uint32_t voff = 0, ioff = 0;
        for (uint32_t i = 0; i < n; ++i) {
            const auto& m = mesh[i];
            auto vp = static_cast<float*>(vertices.mapped) + size_t(voff) * 4;
            auto np = static_cast<float*>(normals.mapped) + size_t(voff) * 4;
            std::memcpy(static_cast<float*>(uvs.mapped)+size_t(voff)*2, m.uvs,
                        size_t(m.vertex_count)*2*sizeof(float));
            for (uint32_t v = 0; v < m.vertex_count; ++v) {
                std::memcpy(vp + 4*v, m.positions + 3*v, 3*sizeof(float)); vp[4*v+3] = 1.f;
                std::memcpy(np + 4*v, m.normals + 3*v, 3*sizeof(float)); np[4*v+3] = 0.f;
            }
            auto ip = static_cast<uint32_t*>(indices.mapped) + ioff;
            for (uint32_t j = 0; j < m.triangle_count * 3; ++j) {
                if (m.triangles[j] >= m.vertex_count) throw std::runtime_error("Vulkan RT index out of range");
                ip[j] = m.triangles[j] + voff;
            }
            static_cast<Surface*>(surfaces.mapped)[i] = Surface{
                {m.color[0], m.color[1], m.color[2], 1.f}, {m.roughness, m.metallic, float(m.casts_shadow != 0), m.emission}, {ioff, 0, 0, 0}};
            std::copy(texture_info[i].begin(), texture_info[i].end(),
                      static_cast<Surface*>(surfaces.mapped)[i].texture_info);
            std::copy(roughness_info[i].begin(), roughness_info[i].end(),
                      static_cast<Surface*>(surfaces.mapped)[i].roughness_info);
            auto& g = geometries[i];
            g = vkstruct<VkAccelerationStructureGeometryKHR>(VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR);
            g.geometryType = VK_GEOMETRY_TYPE_TRIANGLES_KHR; g.flags = VK_GEOMETRY_OPAQUE_BIT_KHR;
            auto& tri = g.geometry.triangles;
            tri = vkstruct<VkAccelerationStructureGeometryTrianglesDataKHR>(
                VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_TRIANGLES_DATA_KHR);
            tri.vertexFormat = VK_FORMAT_R32G32B32_SFLOAT; tri.vertexData.deviceAddress = vertices.address;
            tri.vertexStride = 16; tri.maxVertex = static_cast<uint32_t>(nv - 1);
            tri.indexType = VK_INDEX_TYPE_UINT32; tri.indexData.deviceAddress = indices.address + uint64_t(ioff)*4;
            auto& build = builds[i];
            build = vkstruct<VkAccelerationStructureBuildGeometryInfoKHR>(
                VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR);
            build.type = VK_ACCELERATION_STRUCTURE_TYPE_BOTTOM_LEVEL_KHR;
            build.flags = VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR;
            build.geometryCount = 1; build.pGeometries = &g;
            auto sizes = vkstruct<VkAccelerationStructureBuildSizesInfoKHR>(
                VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR);
            size_as(device, VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR, &build, &m.triangle_count, &sizes);
            blas.push_back(allocate_as(build.type, sizes.accelerationStructureSize));
            build.dstAccelerationStructure = blas.back().handle;
            ranges[i].primitiveCount = m.triangle_count;
            scratch_bytes = std::max(scratch_bytes, sizes.buildScratchSize);
            voff += m.vertex_count; ioff += m.triangle_count * 3;
        }
        instance_geometry = vkstruct<VkAccelerationStructureGeometryKHR>(
            VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_KHR);
        instance_geometry.geometryType = VK_GEOMETRY_TYPE_INSTANCES_KHR;
        instance_geometry.geometry.instances = vkstruct<VkAccelerationStructureGeometryInstancesDataKHR>(
            VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_GEOMETRY_INSTANCES_DATA_KHR);
        instance_geometry.geometry.instances.data.deviceAddress = instances.address;
        tlas_build = vkstruct<VkAccelerationStructureBuildGeometryInfoKHR>(
            VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_GEOMETRY_INFO_KHR);
        tlas_build.type = VK_ACCELERATION_STRUCTURE_TYPE_TOP_LEVEL_KHR;
        tlas_build.flags = VK_BUILD_ACCELERATION_STRUCTURE_PREFER_FAST_TRACE_BIT_KHR |
                           VK_BUILD_ACCELERATION_STRUCTURE_ALLOW_UPDATE_BIT_KHR;
        tlas_build.geometryCount = 1; tlas_build.pGeometries = &instance_geometry;
        auto sizes = vkstruct<VkAccelerationStructureBuildSizesInfoKHR>(
            VK_STRUCTURE_TYPE_ACCELERATION_STRUCTURE_BUILD_SIZES_INFO_KHR);
        size_as(device, VK_ACCELERATION_STRUCTURE_BUILD_TYPE_DEVICE_KHR, &tlas_build, &n, &sizes);
        tlas = allocate_as(tlas_build.type, sizes.accelerationStructureSize);
        tlas_build.dstAccelerationStructure = tlas.handle;
        auto alignment = as_properties.minAccelerationStructureScratchOffsetAlignment;
        scratch_bytes = std::max({scratch_bytes, sizes.buildScratchSize, sizes.updateScratchSize});
        scratch = buffer(scratch_bytes + alignment, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT |
                         VK_BUFFER_USAGE_SHADER_DEVICE_ADDRESS_BIT, false);
        tlas_build.scratchData.deviceAddress = aligned(scratch.address, alignment);
        begin();
        for (uint32_t i = 0; i < n; ++i) {
            builds[i].scratchData.deviceAddress = tlas_build.scratchData.deviceAddress;
            const VkAccelerationStructureBuildRangeInfoKHR* build_range = &ranges[i];
            build_as(command, 1, &builds[i], &build_range);
            barrier(VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR,
                    VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR,
                    VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR,
                    VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR | VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR);
        }
        submit();
    }

    static constexpr uint32_t SCALE = 2;

    void configure(const char* spv) {
        if (properties.limits.maxPerStageDescriptorStorageBuffers < 10 ||
            properties.limits.maxDescriptorSetStorageBuffers < 10)
            throw std::runtime_error("Vulkan RT requires 10 compute storage buffers");
        if (!width || !height || !max_views || uint64_t(width)*SCALE > properties.limits.maxComputeWorkGroupCount[0]*uint64_t(8) ||
            uint64_t(height)*SCALE > properties.limits.maxComputeWorkGroupCount[1]*uint64_t(8))
            throw std::runtime_error("Unsupported Vulkan compute image size");
        const uint64_t frame_pixels = uint64_t(width)*height;
        if (frame_pixels > UINT32_MAX/(4*SCALE*SCALE)/max_views)
            throw std::runtime_error("Vulkan RGB-D batch exceeds shader index limit");
        const auto bytes = frame_pixels * max_views * 8;
        if (bytes * 8 * SCALE * SCALE > properties.limits.maxStorageBufferRange)
            throw std::runtime_error("Vulkan RGB-D output exceeds storage buffer limit");
        output = buffer(bytes, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, true);
        radiance = buffer(bytes * 8 * SCALE * SCALE, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, false);
        guide = buffer(bytes * 4 * SCALE * SCALE, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, false);
        lights = buffer(16*sizeof(float), VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, true);
        std::array<VkDescriptorSetLayoutBinding, 11> bindings{};
        for (uint32_t i = 0; i < bindings.size(); ++i) {
            bindings[i].binding = i;
            bindings[i].descriptorType = i ? VK_DESCRIPTOR_TYPE_STORAGE_BUFFER : VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR;
            bindings[i].descriptorCount = 1; bindings[i].stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
        }
        auto li = vkstruct<VkDescriptorSetLayoutCreateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO);
        li.bindingCount = static_cast<uint32_t>(bindings.size()); li.pBindings = bindings.data();
        checked(vkCreateDescriptorSetLayout(device, &li, nullptr, &descriptor_layout), "Cannot create shader layout");
        const std::array<VkDescriptorPoolSize, 2> slots{{
            {VK_DESCRIPTOR_TYPE_ACCELERATION_STRUCTURE_KHR, 1}, {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 10}}};
        auto pool = vkstruct<VkDescriptorPoolCreateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO);
        pool.maxSets = 1; pool.poolSizeCount = static_cast<uint32_t>(slots.size()); pool.pPoolSizes = slots.data();
        checked(vkCreateDescriptorPool(device, &pool, nullptr, &descriptors), "Cannot create Vulkan descriptor pool");
        auto di = vkstruct<VkDescriptorSetAllocateInfo>(VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO);
        di.descriptorPool = descriptors; di.descriptorSetCount = 1; di.pSetLayouts = &descriptor_layout;
        checked(vkAllocateDescriptorSets(device, &di, &descriptor), "Cannot allocate Vulkan descriptors");
        std::array<VkWriteDescriptorSet, 11> writes{};
        const std::array<VkDescriptorBufferInfo, 10> data{{
            {vertices.handle, 0, vertices.size}, {indices.handle, 0, indices.size},
            {surfaces.handle, 0, surfaces.size}, {output.handle, 0, output.size},
            {lights.handle, 0, lights.size}, {normals.handle, 0, normals.size},
            {uvs.handle, 0, uvs.size}, {texels.handle, 0, texels.size},
            {radiance.handle, 0, radiance.size}, {guide.handle, 0, guide.size}}};
        auto as_write = vkstruct<VkWriteDescriptorSetAccelerationStructureKHR>(
            VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET_ACCELERATION_STRUCTURE_KHR);
        as_write.accelerationStructureCount = 1; as_write.pAccelerationStructures = &tlas.handle;
        for (uint32_t i = 0; i < writes.size(); ++i) {
            writes[i] = vkstruct<VkWriteDescriptorSet>(VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET);
            writes[i].dstSet = descriptor; writes[i].dstBinding = i;
            writes[i].descriptorCount = 1; writes[i].descriptorType = bindings[i].descriptorType;
            if (i) writes[i].pBufferInfo = &data[i-1]; else writes[i].pNext = &as_write;
        }
        vkUpdateDescriptorSets(device, static_cast<uint32_t>(writes.size()), writes.data(), 0, nullptr);
        const VkPushConstantRange range{VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(Camera)};
        auto pi = vkstruct<VkPipelineLayoutCreateInfo>(VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO);
        pi.setLayoutCount = 1; pi.pSetLayouts = &descriptor_layout;
        pi.pushConstantRangeCount = 1; pi.pPushConstantRanges = &range;
        checked(vkCreatePipelineLayout(device, &pi, nullptr, &layout), "Cannot create Vulkan pipeline layout");
        std::ifstream f(std::filesystem::u8path(spv), std::ios::binary | std::ios::ate);
        if (!f) throw std::runtime_error("Cannot open Vulkan ray-query SPIR-V file");
        const auto bytes_spv = static_cast<std::streamoff>(f.tellg());
        if (bytes_spv < 20 || bytes_spv > 8*1024*1024 || bytes_spv % 4)
            throw std::runtime_error("Invalid Vulkan ray-query SPIR-V size");
        std::vector<uint32_t> code(static_cast<size_t>(bytes_spv) / 4);
        f.seekg(0);
        if (!f.read(reinterpret_cast<char*>(code.data()), bytes_spv) || code[0] != 0x07230203)
            throw std::runtime_error("Invalid Vulkan ray-query SPIR-V file");
        auto ci = vkstruct<VkShaderModuleCreateInfo>(VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO);
        ci.codeSize = static_cast<size_t>(bytes_spv); ci.pCode = code.data();
        checked(vkCreateShaderModule(device, &ci, nullptr, &shader), "Cannot create Vulkan ray-query shader");
        auto pipe = vkstruct<VkComputePipelineCreateInfo>(VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO);
        pipe.layout = layout;
        pipe.stage = vkstruct<VkPipelineShaderStageCreateInfo>(VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO);
        pipe.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT; pipe.stage.module = shader; pipe.stage.pName = "main";
        checked(vkCreateComputePipelines(device, {}, 1, &pipe, nullptr, &pipeline), "Cannot create Vulkan ray-query pipeline");
    }

    void render(const float* transforms, const void* cameras, uint32_t n,
                const float* light_data, uint32_t light_count, uint32_t* result) {
        if (!cameras || !result || !n || n > max_views || (!transforms && !tlas_ready) ||
            (light_count && !light_data))
            throw std::runtime_error("Missing Vulkan RGB-D render inputs");
        const uint64_t light_bytes = uint64_t(light_count)*16*sizeof(float);
        if (light_bytes > properties.limits.maxStorageBufferRange)
            throw std::runtime_error("Model lights exceed Vulkan storage buffer limit");
        if (light_bytes > lights.size) {
            // Geometric growth keeps all retained allocations below twice the
            // maximum capacity, even when lights are activated one at a time.
            uint64_t capacity = lights.size;
            while (capacity < light_bytes) capacity *= 2;
            capacity = std::min(capacity, uint64_t(properties.limits.maxStorageBufferRange));
            lights = buffer(capacity, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT, true);
            const VkDescriptorBufferInfo info{lights.handle, 0, lights.size};
            auto write = vkstruct<VkWriteDescriptorSet>(VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET);
            write.dstSet = descriptor; write.dstBinding = 5; write.descriptorCount = 1;
            write.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER; write.pBufferInfo = &info;
            vkUpdateDescriptorSets(device, 1, &write, 0, nullptr);
        }
        if (light_count) std::memcpy(lights.mapped, light_data, light_bytes);
        if (transforms) {
            auto* input = static_cast<VkAccelerationStructureInstanceKHR*>(instances.mapped);
            for (size_t i = 0; i < blas.size(); ++i) {
                VkAccelerationStructureInstanceKHR entry{};
                std::memcpy(entry.transform.matrix, transforms + i*16, 12*sizeof(float));
                entry.instanceCustomIndex = static_cast<uint32_t>(i);
                // Bit 0 keeps camera/depth hits; bit 1 selects physical shadow casters.
                entry.mask = 1u | (static_cast<const Surface*>(surfaces.mapped)[i].pbr[2] > .5f ? 2u : 0u);
                entry.flags = VK_GEOMETRY_INSTANCE_TRIANGLE_FACING_CULL_DISABLE_BIT_KHR;
                entry.accelerationStructureReference = blas[i].address;
                input[i] = entry;
            }
        }
        begin();
        constexpr auto build = VK_PIPELINE_STAGE_ACCELERATION_STRUCTURE_BUILD_BIT_KHR;
        constexpr auto read = VK_ACCESS_ACCELERATION_STRUCTURE_READ_BIT_KHR;
        constexpr auto write = VK_ACCESS_ACCELERATION_STRUCTURE_WRITE_BIT_KHR;
        if (transforms) {
            tlas_build.mode = tlas_ready ? VK_BUILD_ACCELERATION_STRUCTURE_MODE_UPDATE_KHR :
                                           VK_BUILD_ACCELERATION_STRUCTURE_MODE_BUILD_KHR;
            tlas_build.srcAccelerationStructure = tlas_ready ? tlas.handle : VK_NULL_HANDLE;
            VkAccelerationStructureBuildRangeInfoKHR range{};
            range.primitiveCount = static_cast<uint32_t>(blas.size());
            const VkAccelerationStructureBuildRangeInfoKHR* ptr = &range;
            build_as(command, 1, &tlas_build, &ptr);
        }
        // Also make the previous TLAS build visible when its transforms are unchanged.
        barrier(build, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, write, read);
        vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
        vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 1, &descriptor, 0, nullptr);
        for (uint32_t i = 0; i < n; ++i) {
            // The foreign caller's struct has the same byte layout but may
            // not be aligned to the C++/GLSL vec4 alignment.
            Camera camera{};
            std::memcpy(&camera, static_cast<const uint8_t*>(cameras) + i*sizeof(Camera), sizeof(Camera));
            camera.image[0] = SCALE*width; camera.image[1] = SCALE*height; camera.image[2] = i*width*height*SCALE*SCALE;
            camera.image[3] = light_count;
            // Trace, clamp, five a-trous passes, remodulate, edge AA, then 2x2 resolve.
            for (int pass=0; pass<10; ++pass) {
                if (pass) barrier(VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
                                  VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT);
                camera.clip[2] = float(pass);
                vkCmdPushConstants(command, layout, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(camera), &camera);
                const uint32_t scale = pass == 9 ? 1 : SCALE;
                vkCmdDispatch(command, (scale*width+7)/8, (scale*height+7)/8, 1);
            }
        }
        barrier(VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
                VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_HOST_READ_BIT);
        submit();
        tlas_ready = true;
        std::memcpy(result, output.mapped, uint64_t(width) * height * n * 8);
    }
};
} // namespace

EOW_EXPORT uint32_t eow_vk_abi() { return 8; }

EOW_EXPORT void* eow_vk_open(const char* shader_path, const Mesh* meshes, uint32_t mesh_count,
                            uint32_t width, uint32_t height, uint32_t max_views, int physical_index,
                            Info* info, char* error, size_t capacity) {
    try {
        if (!shader_path || !info) throw std::runtime_error("Missing Vulkan loader parameters");
        auto context = std::make_unique<Context>();
        context->width = width; context->height = height; context->max_views = max_views;
        context->init_device(physical_index, *info);
        context->build_geometry(meshes, mesh_count);
        context->configure(shader_path);
        return context.release();
    } catch (const std::exception& e) {
        message(error, capacity, e.what());
        return nullptr;
    } catch (...) {
        message(error, capacity, "Unknown Vulkan initialization error");
        return nullptr;
    }
}

EOW_EXPORT int eow_vk_render(void* handle, const float* transforms, const void* cameras, uint32_t count,
                             const float* lights, uint32_t light_count,
                             uint32_t* output, char* error, size_t capacity) {
    try {
        if (!handle) throw std::runtime_error("Vulkan renderer closed");
        static_cast<Context*>(handle)->render(transforms, cameras, count, lights, light_count, output);
        return 0;
    } catch (const std::exception& e) {
        message(error, capacity, e.what());
        return -1;
    } catch (...) {
        message(error, capacity, "Unknown Vulkan render error");
        return -1;
    }
}

EOW_EXPORT void eow_vk_close(void* handle) { delete static_cast<Context*>(handle); }

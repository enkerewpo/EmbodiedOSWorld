#include <metal_stdlib>
#include <metal_raytracing>

using namespace metal;
using namespace raytracing;

struct MeshInfo {
    uint4 offsets;                 // vertex and triangle offsets, in elements
    float4 base_roughness;        // linear base RGB and perceptual roughness
    float4 metal_pad;
};
struct RigidTransform { float4 row[4]; };
struct CameraInput {
    float4 origin, right, up, forward;
    float4 intrinsics;            // fx, fy, cx, cy
    float4 clip;                  // near and far in optical-axis meters
};
struct ImageSize { uint width, height, cameras, pad; };

using TriangleIntersector = intersector<triangle_data, instancing>;
using Hit = TriangleIntersector::result_type;
constant float PI = 3.14159265359f;
constant float EPSILON = 0.00015f;

static ray make_ray(float3 origin, float3 direction, float near_t, float far_t) {
    ray r;
    r.origin = origin;
    r.direction = direction;
    r.min_distance = near_t;
    r.max_distance = far_t;
    return r;
}

static Hit trace(instance_acceleration_structure scene, ray r) {
    TriangleIntersector intersector;
    intersector.assume_geometry_type(geometry_type::triangle);
    return intersector.intersect(r, scene);
}

static bool blocked(instance_acceleration_structure scene, ray r) {
    TriangleIntersector intersector;
    intersector.assume_geometry_type(geometry_type::triangle);
    intersector.accept_any_intersection(true);
    return intersector.intersect(r, scene).type != intersection_type::none;
}

static float3 normal_for(Hit hit, float3 incoming,
                         device const packed_float3 *vertices,
                         device const packed_uint3 *triangles,
                         device const MeshInfo *meshes,
                         device const RigidTransform *poses) {
    const uint instance = hit.instance_id;
    const uint4 offsets = meshes[instance].offsets;
    const uint3 tri = uint3(triangles[offsets.y + hit.primitive_id]) + offsets.x;
    const float3 a = float3(vertices[tri.x]);
    const float3 b = float3(vertices[tri.y]);
    const float3 c = float3(vertices[tri.z]);
    const float3 n = cross(b-a, c-a);
    const float3 world = float3(dot(poses[instance].row[0].xyz,n),
                                dot(poses[instance].row[1].xyz,n),
                                dot(poses[instance].row[2].xyz,n));
    const float3 oriented = normalize(world);
    return dot(oriented,incoming) > 0.0f ? -oriented : oriented;
}

static float3 sky(float3 direction) {
    // Analytic studio environment. It is deliberately not the Filament HDR or
    // OVRTX lighting profile, so the resulting RGB is a different benchmark arm.
    const float t = max(direction.z, 0.0f);
    return mix(float3(.075f,.085f,.11f), float3(.30f,.36f,.45f), t);
}

static float3 around(float3 axis, float2 offset) {
    const float3 tangent = normalize(cross(abs(axis.z) < .98f ?
                                      float3(0,0,1) : float3(0,1,0), axis));
    const float3 bitangent = cross(axis,tangent);
    return normalize(axis + offset.x*tangent + offset.y*bitangent);
}

static float2 disk_sample(uint seed) {
    // A fixed spatial sequence: frame arrival/order never changes the sample.
    seed ^= seed >> 16;
    seed *= 0x7feb352du;
    seed ^= seed >> 15;
    seed *= 0x846ca68bu;
    seed ^= seed >> 16;
    const float angle = 2.0f*PI*(float(seed & 0xffffu)+.5f)/65536.0f;
    const float radius = sqrt((float(seed >> 16)+.5f)/65536.0f);
    return radius*float2(cos(angle), sin(angle));
}

static float3 direct(instance_acceleration_structure scene, float3 p, float3 n,
                     float3 v, float3 base, float roughness, float metallic,
                     float2 sample) {
    const float3 light = around(normalize(float3(.655f,-.442f,.613f)), .16f*sample);
    const float nl = max(dot(n, light), 0.0f);
    const float nv = max(dot(n, v), .0001f);
    if (nl <= 0.0f || blocked(scene, make_ray(p + EPSILON*n, light, EPSILON, 1000.0f)))
        return float3(0.0f);
    const float3 h = normalize(light + v);
    const float nh = max(dot(n,h), 0.0f);
    const float vh = max(dot(v,h), 0.0f);
    const float a = max(.05f, roughness*roughness);
    const float a2 = a*a;
    const float d0 = nh*nh*(a2-1.0f)+1.0f;
    const float distribution = a2/(PI*d0*d0);
    const float k = (roughness+1.0f)*(roughness+1.0f)*.125f;
    const float g = (nv/(nv*(1.0f-k)+k))*(nl/(nl*(1.0f-k)+k));
    const float3 f0 = mix(float3(.04f), base, metallic);
    const float3 f = f0 + (1.0f-f0)*pow(1.0f-vh, 5.0f);
    const float3 diffuse = (1.0f-f)*(1.0f-metallic)*base/PI;
    const float3 glossy = f*g*distribution/max(4.0f*nv*nl, .0001f);
    return (diffuse + glossy) * nl * float3(3.6f,3.52f,3.45f);
}

static uchar srgb(float x) {
    x = max(x, 0.0f);
    x = x/(1.0f+x); // fixed, simple photographic highlight roll-off
    const float y = x <= .0031308f ? 12.92f*x : 1.055f*pow(x,1.0f/2.4f)-.055f;
    return uchar(clamp(y*255.0f+.5f,0.0f,255.0f));
}

kernel void eow_trace_rgbd(
    instance_acceleration_structure scene [[buffer(0)]],
    device const packed_float3 *vertices [[buffer(1)]],
    device const packed_uint3 *triangles [[buffer(2)]],
    device const MeshInfo *meshes [[buffer(3)]],
    device const RigidTransform *poses [[buffer(4)]],
    device const CameraInput *cameras [[buffer(5)]],
    device uchar4 *rgb [[buffer(6)]],
    device float *depth [[buffer(7)]],
    constant ImageSize &size [[buffer(8)]],
    uint3 tid [[thread_position_in_grid]]) {
    if (tid.x >= size.width || tid.y >= size.height || tid.z >= size.cameras)
        return;
    const uint pixel = (tid.z*size.height + tid.y)*size.width + tid.x;
    const CameraInput cam = cameras[tid.z];
    const float u = (float(tid.x)-cam.intrinsics.z)/cam.intrinsics.x;
    const float v = (cam.intrinsics.w-float(tid.y))/cam.intrinsics.y;
    const float3 dir = normalize(cam.forward.xyz + u*cam.right.xyz + v*cam.up.xyz);
    const float axis_cos = dot(dir, cam.forward.xyz);
    const ray primary = make_ray(cam.origin.xyz, dir, cam.clip.x/axis_cos, cam.clip.y/axis_cos);
    const Hit hit = trace(scene, primary);
    // RGB visibility and axial metric depth use precisely the same primary hit.
    float3 color = sky(dir);
    depth[pixel] = 0.0f; // finite invalid-depth sentinel used by the SDK
    if (hit.type == intersection_type::triangle) {
        depth[pixel] = hit.distance*axis_cos;
        const MeshInfo primary_material = meshes[hit.instance_id];
        const float3 base = primary_material.base_roughness.xyz;
        const float roughness = primary_material.base_roughness.w;
        const float metallic = primary_material.metal_pad.x;
        const float3 p = primary.origin + hit.distance*dir;
        const float3 n = normal_for(hit,dir,vertices,triangles,meshes,poses);
        const float2 sample = disk_sample(tid.x + tid.y*size.width + 1239u);
        color = direct(scene,p,n,-dir,base,roughness,metallic,sample);
        // One bounded secondary ray, mixed between glossy reflection and
        // diffuse indirect. A secondary geometry hit receives its own shadow ray.
        const bool glossy = metallic > .5f || roughness < .3f;
        const float3 reflection = reflect(dir,n);
        const float3 rough_ray = around(reflection, .55f*roughness*roughness*sample);
        const float3 bounce_dir = glossy && dot(rough_ray,n) > .01f ? rough_ray : around(n, 1.2f*sample);
        const ray secondary = make_ray(p+EPSILON*n,bounce_dir,EPSILON,1000.0f);
        const Hit bounce = trace(scene,secondary);
        float3 indirect = sky(bounce_dir);
        if (bounce.type == intersection_type::triangle) {
            const MeshInfo secondary_material = meshes[bounce.instance_id];
            const float3 q = secondary.origin + bounce.distance*bounce_dir;
            const float3 bn = normal_for(bounce,bounce_dir,vertices,triangles,meshes,poses);
            indirect = direct(scene,q,bn,-bounce_dir,secondary_material.base_roughness.xyz,
                              secondary_material.base_roughness.w,secondary_material.metal_pad.x,-sample);
        }
        const float3 f0 = mix(float3(.04f),base,metallic);
        const float3 fresnel = f0+(1.0f-f0)*pow(1.0f-max(dot(n,-dir),0.0f),5.0f);
        color += indirect*(glossy ? fresnel+.45f*(1.0f-metallic)*base : .72f*(1.0f-metallic)*base);
    }
    rgb[pixel] = uchar4(srgb(color.x), srgb(color.y), srgb(color.z), 255);
}


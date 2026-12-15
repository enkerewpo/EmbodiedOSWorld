#include <metal_stdlib>
#include <metal_raytracing>

using namespace metal;
using namespace raytracing;

struct MeshInfo {
    uint4 offsets;                 // vertex and triangle offsets, in elements
    float4 base_roughness;        // linear base RGB and perceptual roughness
    float4 metal_pad;
    uint4 texture_info;
};
struct RigidTransform { float4 row[4]; };
struct CameraInput {
    float4 origin, right, up, forward;
    float4 intrinsics;            // fx, fy, cx, cy
    float4 clip;                  // near and far in optical-axis meters
};
struct ImageSize { uint width, height, cameras, light_count; };

using TriangleIntersector = intersector<triangle_data, instancing>;
using Hit = TriangleIntersector::result_type;
struct Light { float4 position_type, direction_cutoff, diffuse, attenuation_exponent; };
constant uint SAMPLES = 4;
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
                         device const RigidTransform *poses,
                         device const packed_float3 *normals,
                         thread float3 &geometric) {
    const uint instance = hit.instance_id;
    const uint4 offsets = meshes[instance].offsets;
    const uint3 tri = uint3(triangles[offsets.y + hit.primitive_id]) + offsets.x;
    const float3 a = float3(vertices[tri.x]);
    const float3 b = float3(vertices[tri.y]);
    const float3 c = float3(vertices[tri.z]);
    const float3 face = cross(b-a, c-a);
    const float2 uv = hit.triangle_barycentric_coord;
    float3 smooth = (1.0f-uv.x-uv.y)*float3(normals[tri.x])
                    + uv.x*float3(normals[tri.y]) + uv.y*float3(normals[tri.z]);
    if (dot(smooth,smooth) < 1e-12f) smooth = face;
    const RigidTransform pose = poses[instance];
    geometric = normalize(float3(dot(pose.row[0].xyz,face), dot(pose.row[1].xyz,face),
                                  dot(pose.row[2].xyz,face)));
    float3 n = normalize(float3(dot(pose.row[0].xyz,smooth), dot(pose.row[1].xyz,smooth),
                                dot(pose.row[2].xyz,smooth)));
    if (dot(geometric,incoming) > 0.0f) geometric = -geometric;
    if (dot(n,geometric) < 0.0f) n = -n;
    return dot(n,incoming) < 0.0f ? n : geometric;
}


float3 texel_linear(device const uint *texels,  uint4 info, int2 xy) {
    int2 size = int2(info.yz);
    xy = ((xy % size) + size) % size;
    uint rgba = texels[info.x + uint(xy.y)*info.y + uint(xy.x)];
    return float3(as_type<float>(texels[rgba & 255u]),
                  as_type<float>(texels[(rgba>>8) & 255u]),
                  as_type<float>(texels[(rgba>>16) & 255u]));
}

float3 texture_color(device const uint *texels,  uint4 info, float2 uv) {
    if (info.y == 0u || info.z == 0u) return float3(1.0);
    // Repeat with texel-center bilinear filtering in linear color space.
    float2 p = fract(uv)*float2(info.yz)-.5;
    int2 cell = int2(floor(p));
    float2 f = fract(p);
    return mix(mix(texel_linear(texels,  info,cell),texel_linear(texels,  info,cell+int2(1,0)),f.x),
               mix(texel_linear(texels,  info,cell+int2(0,1)),texel_linear(texels,  info,cell+int2(1,1)),f.x),f.y);
}

static float3 base_for(Hit hit, device const packed_uint3 *triangles,
                       device const MeshInfo *meshes, device const packed_float2 *uvs,
                       device const uint *texels) {
    MeshInfo m = meshes[hit.instance_id];
    uint3 tri = uint3(triangles[m.offsets.y+hit.primitive_id])+m.offsets.x;
    float2 b = hit.triangle_barycentric_coord;
    float2 uv = (1.0-b.x-b.y)*float2(uvs[tri.x])+b.x*float2(uvs[tri.y])+b.y*float2(uvs[tri.z]);
    return m.base_roughness.xyz*texture_color(texels,m.texture_info,uv);
}

static float3 sky(float3 direction, device const Light *lights, uint light_count) {
    if (light_count > 0u && lights[light_count-1u].position_type.w > 3.5f) {
        Light env = lights[light_count-1u];
        return max(float3(0.0f),env.position_type.xyz+direction.x*env.direction_cutoff.xyz
                   +direction.y*env.diffuse.xyz+direction.z*env.attenuation_exponent.xyz);
    }
    return mix(float3(.075f,.085f,.11f), float3(.30f,.36f,.45f), max(direction.z,0.0f));
}

static float3 around(float3 axis, float2 offset) {
    const float3 tangent = normalize(cross(abs(axis.z) < .98f ?
                                      float3(0,0,1) : float3(0,1,0), axis));
    const float3 bitangent = cross(axis,tangent);
    return normalize(axis + offset.x*tangent + offset.y*bitangent);
}

static uint hash_sample(uint seed) {
    seed ^= seed >> 16;
    seed *= 0x7feb352du;
    seed ^= seed >> 15;
    seed *= 0x846ca68bu;
    return seed ^ (seed >> 16);
}

static float2 sample_2d(uint pixel, uint sample_index, uint stream) {
    // Four Latin-hypercube strata for light and BSDF sampling.
    uint seed = hash_sample(pixel ^ (stream*0x9e3779b9u));
    uint i = sample_index ^ (seed & 3u);
    uint j = ((i & 1u)<<1) | (((i>>1)^(i & 1u)) & 1u);
    uint jitter = hash_sample(seed ^ (sample_index*0x85ebca6bu));
    float2 offset = float2(float(jitter >> 8), float(hash_sample(jitter) >> 8))/16777216.0;
    return (float2(float(i),float(j))+offset)/float(SAMPLES);
}

static float2 disk_sample(float2 sample_point) {
    float angle = 2.0f*PI*sample_point.y;
    return sqrt(sample_point.x)*float2(cos(angle),sin(angle));
}

static float3 hemisphere(float3 n, float2 sample_point) {
    float2 disk = disk_sample(sample_point);
    float3 tangent = normalize(cross(abs(n.z) < .98f ? float3(0,0,1) : float3(0,1,0), n));
    return disk.x*tangent + disk.y*cross(n,tangent) + sqrt(max(0.0f,1.0f-sample_point.x))*n;
}

static float3 bounce_direction(float3 incoming, float3 n, float roughness, float metallic, float2 sample_point) {
    // A dielectric always receives diffuse samples, even when polished.
    float probability = .25 + .75*metallic;
    bool glossy = sample_point.x < probability;
    sample_point.x = glossy ? sample_point.x/probability :
                             (sample_point.x-probability)/(1.0-probability);
    return glossy ? around(reflect(incoming,n),.55*roughness*roughness*disk_sample(sample_point)) :
                    hemisphere(n,sample_point);
}

static float3 bounce_weight(float3 incoming, float3 n, float3 base, float roughness, float metallic, float2 sample_point) {
    float3 f0 = mix(float3(.04f),base,metallic);
    float3 fresnel = f0+(1.0f-f0)*pow(1.0f-max(dot(n,-incoming),0.0f),5.0f);
    float probability = .25 + .75*metallic;
    return sample_point.x < probability ? fresnel/probability :
        (1.0-fresnel)*(1.0-metallic)*base/(1.0-probability);
}

static float3 brdf(float3 n, float3 v, float3 light, float3 base, float roughness, float metallic) {
    const float nl = max(dot(n, light), 0.0f);
    const float nv = max(dot(n, v), .0001f);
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
    return (diffuse + glossy)*nl;
}

static float3 direct(instance_acceleration_structure scene, device const Light *lights, uint light_count,
                     float3 p, float3 n, float3 geometric, float3 v,
                     float3 base, float roughness, float metallic,
                     uint pixel, uint sample_index, uint stream) {
    float3 color = float3(0.0f);
    // Uniform next-event light sampling: one shadow ray, with its PDF weight.
    // Trailing ambient/environment packets are not sampled as direct emitters.
    uint count = light_count;
    while (count > 0u && lights[count-1u].position_type.w > 2.5) --count;
    uint selected = count > 0u ? min(uint(sample_2d(pixel,sample_index,stream+2048u).x*float(count)),count-1u) : 0u;
    for (uint i = 0; i < light_count; ++i) {
        if (lights[i].position_type.w > 3.5f || (i < count && i != selected)) continue;
        float2 sample_point = disk_sample(sample_2d(pixel,sample_index,stream+i));
        float3 light;
        Light source = lights[i];
        float3 radiance = source.diffuse.xyz;
        if (max(radiance.x,max(radiance.y,radiance.z)) <= 0.0f) continue;
        if (source.position_type.w > 2.5f) {
            color += radiance*(1.0f-metallic)*base;
            continue;
        }
        radiance *= float(count);
        float limit = 1000.0f;
        if (source.position_type.w < .5f) {
            light = around(-source.direction_cutoff.xyz,source.diffuse.w*sample_point);
        } else {
            float3 delta = source.position_type.xyz-p;
            float distance = length(delta);
            if (distance <= 2.0f*EPSILON) continue;
            float3 axis = delta/distance;
            float3 tangent = normalize(cross(abs(axis.z) < .98f ? float3(0,0,1) : float3(0,1,0),axis));
            // A small disk emitter softens point and spot shadows in world meters.
            delta += source.diffuse.w*(sample_point.x*tangent + sample_point.y*cross(axis,tangent));
            limit = length(delta)-EPSILON;
            light = normalize(delta);
            float3 attenuation = source.attenuation_exponent.xyz;
            radiance /= max(dot(attenuation,float3(1.0f,distance,distance*distance)),.0001f);
            if (source.position_type.w > 1.5f) {
                float cone = dot(-light,source.direction_cutoff.xyz);
                if (cone < source.direction_cutoff.w) continue;
                radiance *= pow(max(cone,0.0f),source.attenuation_exponent.w);
            }
        }
        if (dot(n,light) <= 0.0f || dot(geometric,light) <= 0.0f) continue;
        // Geometry always occludes model lights, including raster lights without shadows.
        if (!blocked(scene,make_ray(p+EPSILON*geometric,light,EPSILON,limit)))
            color += brdf(n,v,light,base,roughness,metallic)*radiance;
    }
    return color;
}


float3 display_color(float3 c) {
    c = max(c,float3(0.0));
    float low = min(c.x,min(c.y,c.z));
    c -= low < .08 ? low-6.25*low*low : .04;
    float peak = max(c.x,max(c.y,c.z));
    if (peak < .76) return c;
    float compressed = 1.0-.24*.24/(peak-.52);
    c *= compressed/peak;
    float desaturate = 1.0-1.0/(.15*(peak-compressed)+1.0);
    return mix(c,float3(compressed),desaturate);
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
    device const Light *lights [[buffer(9)]],
    device const packed_float3 *normals [[buffer(10)]],
    device const packed_float2 *uvs [[buffer(11)]],
    device const uint *texels [[buffer(12)]],
    device float4 *raw_color [[buffer(13)]],
    device float4 *guide [[buffer(14)]],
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
    // Keep this center ray and its depth arithmetic independent of RGB sampling.
    depth[pixel] = 0.0f;
    if (hit.type == intersection_type::triangle)
        depth[pixel] = hit.distance*axis_cos;
    float3 center_normal = float3(0.0f), center_geometric = float3(0.0f);
    float3 base = float3(1.0f);
    float roughness = 1.0f, metallic = 0.0f;
    if (hit.type == intersection_type::triangle) {
        base = base_for(hit,triangles,meshes,uvs,texels);
        roughness = meshes[hit.instance_id].base_roughness.w;
        metallic = meshes[hit.instance_id].metal_pad.x;
        center_normal = normal_for(hit,dir,vertices,triangles,meshes,poses,normals,center_geometric);
    }
    float3 albedo = max(base,float3(.04f));
    guide[2*pixel] = float4(center_normal,depth[pixel]);
    guide[2*pixel+1] = float4(albedo,roughness);
    const uint seed = tid.x + tid.y*size.width;
    float4 direct_sum = float4(0.0f), indirect_sum = float4(0.0f);
    float3 d = dir, n = center_normal, geometric = center_geometric;
    float3 p = cam.origin.xyz+(depth[pixel] > 0.0f ? hit.distance : 0.0f)*d;
    // Reuse the center hit; antialias reconstructed RGB after denoising.
    for (uint sample_index = 0; sample_index < SAMPLES; ++sample_index) {
        if (hit.type != intersection_type::triangle) {
            // A fitted environment only lights the scene; the studio background is black.
            if (size.light_count == 0u || lights[size.light_count-1u].position_type.w < 3.5f)
                direct_sum.xyz += sky(d,lights,size.light_count)*cam.clip.w;
            continue;
        }
        float3 sample_color = direct(scene,lights,size.light_count,p,n,geometric,-d,
                                     base,roughness,metallic,seed,sample_index,16u);
        float3 bounce_dir = bounce_direction(d,n,roughness,metallic,sample_2d(seed,sample_index,2u));
        float3 indirect = float3(0.0f);
        if (dot(bounce_dir,geometric) > 0.0f) {
            ray secondary = make_ray(p+EPSILON*geometric,bounce_dir,EPSILON,1000.0f);
            Hit bounce = trace(scene,secondary);
            indirect = sky(bounce_dir,lights,size.light_count);
            if (bounce.type == intersection_type::triangle) {
                MeshInfo bm = meshes[bounce.instance_id];
                float3 bounce_base = base_for(bounce,triangles,meshes,uvs,texels);
                float3 q = secondary.origin+bounce.distance*bounce_dir;
                float3 bg;
                float3 bn = normal_for(bounce,bounce_dir,vertices,triangles,meshes,poses,normals,bg);
                indirect = direct(scene,lights,size.light_count,q,bn,bg,-bounce_dir,
                                  bounce_base,bm.base_roughness.w,bm.metal_pad.x,
                                  seed,sample_index,1040u);
                // Terminal environment is visibility-tested: walls must not leak sky light.
                float3 env_dir = bounce_direction(bounce_dir,bn,bm.base_roughness.w,bm.metal_pad.x,
                                                  sample_2d(seed,sample_index,3u));
                if (dot(env_dir,bg) > 0.0f && !blocked(scene,make_ray(q+EPSILON*bg,env_dir,EPSILON,1000.0f)))
                    indirect += sky(env_dir,lights,size.light_count)*bounce_weight(bounce_dir,bn,bounce_base,
                                                         bm.base_roughness.w,bm.metal_pad.x,sample_2d(seed,sample_index,3u));
            }
        }
        indirect *= bounce_weight(d,n,base,roughness,metallic,sample_2d(seed,sample_index,2u));
        sample_color *= cam.clip.w/albedo;
        indirect *= cam.clip.w/albedo;
        direct_sum += float4(sample_color,pow(dot(sample_color,float3(.2126f,.7152f,.0722f)),2.0f));
        indirect_sum += float4(indirect,pow(dot(indirect,float3(.2126f,.7152f,.0722f)),2.0f));
    }
    direct_sum /= float(SAMPLES);
    indirect_sum /= float(SAMPLES);
    direct_sum.w = max(0.0f,direct_sum.w-pow(dot(direct_sum.xyz,float3(.2126f,.7152f,.0722f)),2.0f))/float(SAMPLES-1);
    indirect_sum.w = max(0.0f,indirect_sum.w-pow(dot(indirect_sum.xyz,float3(.2126f,.7152f,.0722f)),2.0f))/float(SAMPLES-1);
    raw_color[2*pixel+2*tid.z*size.width*size.height] = direct_sum;
    raw_color[2*pixel+2*tid.z*size.width*size.height+1] = indirect_sum;
}


float luminance(float3 c) { return dot(c,float3(.2126,.7152,.0722)); }

// Normal-plane distance rejects silhouettes without rejecting a sloping floor.
float surface_weight(float4 a, float4 b, float3 delta, float rough_a, float rough_b) {
    if (a.w == 0.0 || b.w == 0.0) return 0.0;
    float cosine = max(dot(a.xyz,b.xyz),0.0);
    float plane = max(abs(dot(a.xyz,delta)),abs(dot(b.xyz,delta)));
    return pow(cosine,32.0)*exp(-plane/max(.001,.002*a.w))
           *max(0.0,1.0-4.0*abs(rough_a-rough_b));
}

float3 filtered_sample(device const float4 *raw_color, uint start, int2 shape, float2 p) {
    p = clamp(p,float2(0.0),float2(shape-1));
    int2 cell = int2(floor(p)), hi = min(cell+1,shape-1);
    float2 f = fract(p);
    return mix(mix(raw_color[start+2*uint(cell.y*shape.x+cell.x)].xyz,
                   raw_color[start+2*uint(cell.y*shape.x+hi.x)].xyz,f.x),
               mix(raw_color[start+2*uint(hi.y*shape.x+cell.x)].xyz,
                   raw_color[start+2*uint(hi.y*shape.x+hi.x)].xyz,f.x),f.y);
}

kernel void eow_filter_rgb(
    device float4 *raw_color [[buffer(0)]],
    device const float4 *guide [[buffer(1)]],
    device uchar4 *rgb [[buffer(2)]],
    constant ImageSize &size [[buffer(3)]],
    constant uint &stage [[buffer(4)]],
    device const CameraInput *cameras [[buffer(5)]],
    uint3 tid [[thread_position_in_grid]]) {
    if (tid.x >= size.width || tid.y >= size.height || tid.z >= size.cameras) return;
    int2 p = int2(tid.xy), shape = int2(size.width,size.height);
    uint offset = tid.z*size.width*size.height;
    CameraInput cam = cameras[tid.z];
    float4 intrinsics = cam.intrinsics;
    float3 forward = cam.forward.xyz, right = cam.right.xyz, up = cam.up.xyz;
    uint pixel = offset+uint(p.y*shape.x+p.x);
    uint count = uint(shape.x*shape.y), base = 4*offset;
    uint local = 2*(pixel-offset);
    float4 center = guide[2*pixel], material = guide[2*pixel+1];
    // Clamp -> three a-trous passes at steps 1, 2, 4 -> remodulate -> AA.
    uint source = base+(stage%2)*2*count, target = base+(1-stage%2)*2*count;
    if (stage == 4u) {
        float3 c = (raw_color[base+local].xyz+raw_color[base+local+1].xyz)*material.xyz;
        c = display_color(c);
        c = select(1.055*pow(c,float3(1.0/2.4))-.055,12.92*c,c <= float3(.0031308));
        raw_color[base+2*count+local] = float4(clamp(c,0.0,1.0),0.0);
        return;
    }
    if (stage == 5u) {
        uint start = base+2*count;
        float3 c = raw_color[start+local].xyz;
        float nw = luminance(filtered_sample(raw_color,start,shape,float2(p)+float2(-1,-1)));
        float ne = luminance(filtered_sample(raw_color,start,shape,float2(p)+float2(1,-1)));
        float sw = luminance(filtered_sample(raw_color,start,shape,float2(p)+float2(-1,1)));
        float se = luminance(filtered_sample(raw_color,start,shape,float2(p)+float2(1,1)));
        float mid = luminance(c), low = min(mid,min(min(nw,ne),min(sw,se)));
        float high = max(mid,max(max(nw,ne),max(sw,se)));
        if (high-low > max(.0312,.125*high)) {
            float2 direction = float2(-(nw+ne-sw-se),nw+sw-ne-se);
            float reduce = max((nw+ne+sw+se)*.03125,.0078125);
            direction = clamp(direction/(min(abs(direction.x),abs(direction.y))+reduce),-8.0,8.0);
            float3 a = .5*(filtered_sample(raw_color,start,shape,float2(p)-direction/6.0)
                          +filtered_sample(raw_color,start,shape,float2(p)+direction/6.0));
            float3 b = .5*a+.25*(filtered_sample(raw_color,start,shape,float2(p)-.5*direction)
                                +filtered_sample(raw_color,start,shape,float2(p)+.5*direction));
            float l = luminance(b);
            c = l < low || l > high ? a : b;
        }
        rgb[pixel] = uchar4(uchar3(clamp(c*255.0+.5,0.0,255.0)),255);
        return;
    }
    float4 a = raw_color[source+local], b = raw_color[source+local+1];
    float4 sum_a = float4(0.0), sum_b = float4(0.0);
    float2 total = float2(0.0), mean = float2(0.0), second = float2(0.0);
    float support = 0.0;
    int step = stage == 0u ? 1 : 1 << (stage-1u);
    float3 view = forward + (float(p.x)-intrinsics.z)/intrinsics.x*right
                         - (float(p.y)-intrinsics.w)/intrinsics.y*up;
    for (int y=-1; y<=1; ++y) for (int x=-1; x<=1; ++x) {
        if (x==0 && y==0) continue;
        int2 q = p+step*int2(x,y);
        if (q.x<0 || q.y<0 || q.x>=shape.x || q.y>=shape.y) continue;
        uint neighbor = offset+uint(q.y*shape.x+q.x), at = source+2*(neighbor-offset);
        float4 other = guide[2*neighbor];
        float3 delta = (other.w-center.w)*view+other.w*float(step)
                        *(float(x)/intrinsics.x*right-float(y)/intrinsics.y*up);
        float w = surface_weight(center,other,delta,material.w,guide[2*neighbor+1].w);
        float4 na = raw_color[at], nb = raw_color[at+1];
        float2 l = float2(luminance(na.xyz),luminance(nb.xyz));
        if (stage == 0u) {
            mean += w*l; second += w*l*l; support += w;
        } else {
            float2 sigma = sqrt(max(float2(a.w+na.w,b.w+nb.w),float2(.0001)));
            float2 difference = abs(float2(luminance(a.xyz),luminance(b.xyz))-l);
            float2 weight = w*(x*y==0 ? 2.0 : 1.0)*exp(-difference/(float2(4.0,8.0)*sigma+.02));
            sum_a.xyz += weight.x*na.xyz; sum_b.xyz += weight.y*nb.xyz;
            sum_a.w += weight.x*weight.x*na.w; sum_b.w += weight.y*weight.y*nb.w;
            total += weight;
        }
    }
    if (stage == 0u) {
        // Exclude the center from the statistics so an isolated firefly cannot
        // raise its own clamp. Keep sample variance plus a spatial estimate.
        if (support > 2.0) {
            mean /= support;
            float2 variance = max(second/support-mean*mean,float2(0.0));
            float2 limit = mean+3.0*sqrt(variance)+.02;
            float2 scale = min(float2(1.0),limit/max(float2(luminance(a.xyz),luminance(b.xyz)),float2(.0001)));
            // A stable narrow highlight is signal, not a firefly.
            if (a.w <= .01*luminance(a.xyz)*luminance(a.xyz)) scale.x = 1.0;
            if (b.w <= .01*luminance(b.xyz)*luminance(b.xyz)) scale.y = 1.0;
            a.xyz *= scale.x; b.xyz *= scale.y;
            a.w = max(a.w*scale.x*scale.x,variance.x/float(SAMPLES));
            b.w = max(b.w*scale.y*scale.y,variance.y/float(SAMPLES));
        }
    } else {
        total += 4.0;
        a = float4((sum_a.xyz+4.0*a.xyz)/total.x,(sum_a.w+16.0*a.w)/(total.x*total.x));
        b = float4((sum_b.xyz+4.0*b.xyz)/total.y,(sum_b.w+16.0*b.w)/(total.y*total.y));
    }
    raw_color[target+local] = a;
    raw_color[target+local+1] = b;
}

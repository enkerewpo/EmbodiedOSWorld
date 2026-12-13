// Screen-space RGB pass for Studio. All distances are in metres. The private
// visibility buffer is independent of the simulation's calibrated depth.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace {
using Byte = uint8_t;
struct Vec {
  float x, y, z;
  Vec operator+(Vec b) const { return {x + b.x, y + b.y, z + b.z}; }
  Vec operator-(Vec b) const { return {x - b.x, y - b.y, z - b.z}; }
  Vec operator*(float k) const { return {x * k, y * k, z * k}; }
};
float dot(Vec a, Vec b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
Vec unit(Vec a) { return a * (1 / std::sqrt(std::max(1e-16f, dot(a, a)))); }
Vec read(const double* a) { return {float(a[0]), float(a[1]), float(a[2])}; }
struct Pose {
  Vec pos, x, y, z;
  Pose(const double* p, const double* r)
      : pos(read(p)), x(read(r)), y(read(r + 3)), z(read(r + 6)) {}
  Vec rotate(Vec a) const { return {dot(a, x), dot(a, y), dot(a, z)}; }
  Vec apply(Vec a) const { return rotate(a) + pos; }
};
struct Triangle {
  Vec p[3], n[3];
};
struct Mesh {
  int geom, kind, start, count;
};
struct Sphere {
  Vec center;
  float radius;
};
enum { Opaque, Glass, Water, Steel, Glazing, Parquet };
struct Hit {
  float inv;
  int kind;
  Vec normal;
};
struct Pixel {
  Byte c[3];
};
struct Blend {
  int dst, src;
  Pixel color;
  Byte alpha;
};
static_assert(sizeof(Blend) == 12);
struct Pass {
  int width, height;
  float focal, near;
  Vec eye, right, down, forward;
  // Allocate only touched 16x16 tiles. Most of a frame needs no ray work.
  int stride;
  std::vector<int> index;
  std::vector<Hit> hits;
  std::vector<int> tiles;
  std::vector<float> farthest;

  Vec project(Vec p) const {
    Vec a = p - eye;
    float z = dot(forward, a);
    if (z < near) return {0, 0, 0};
    return {width * .5f + dot(right, a) * focal / z - .5f,
            height * .5f + dot(down, a) * focal / z - .5f, 1 / z};
  }

  void raster(const Triangle& t, int kind, const Pose& pose, bool clip = false) {
    Vec a = project(pose.apply(t.p[0])), b = project(pose.apply(t.p[1])),
        c = project(pose.apply(t.p[2]));
    if (!a.z || !b.z || !c.z) {
      // A room-sized floor often straddles the eye plane. Clip its two
      // triangles and any crossing occluders before perspective division.
      if (!clip || (!a.z && !b.z && !c.z)) return;
      Vec p[4], n[4];
      int count = 0;
      for (int i = 0; i < 3; ++i) {
        int j = (i + 1) % 3;
        float u = dot(forward, pose.apply(t.p[i]) - eye) - near - 1e-5f;
        float v = dot(forward, pose.apply(t.p[j]) - eye) - near - 1e-5f;
        if (u >= 0) {
          p[count] = t.p[i];
          n[count++] = t.n[i];
        }
        if ((u >= 0) != (v >= 0)) {
          float s = u / (u - v);
          p[count] = t.p[i] + (t.p[j] - t.p[i]) * s;
          n[count++] = t.n[i] + (t.n[j] - t.n[i]) * s;
        }
      }
      for (int i = 2; i < count; ++i)
        raster({{p[0], p[i-1], p[i]}, {n[0], n[i-1], n[i]}}, kind, pose);
      return;
    }
    int x0 = std::max(0, int(std::ceil(std::min({a.x, b.x, c.x}))));
    int y0 = std::max(0, int(std::ceil(std::min({a.y, b.y, c.y}))));
    int x1 = std::min(width - 1, int(std::max({a.x, b.x, c.x})));
    int y1 = std::min(height - 1, int(std::max({a.y, b.y, c.y})));
    if (x0 > x1 || y0 > y1) return;
    Vec u = b - a, v = c - a;
    float det = u.x * v.y - u.y * v.x;
    if (std::abs(det) < 1e-6f || (kind == Opaque && det > 0)) return;
    float reciprocal = 1 / det, nearest = std::max({a.z, b.z, c.z});
    for (int j = y0 / 16; j <= y1 / 16; ++j)
      for (int i = x0 / 16; i <= x1 / 16; ++i) {
        int tile = j * stride + i;
        int& base = index[tile];
        if (!kind && nearest <= farthest[tile]) continue;
        if (base < 0) {
          if (!kind) continue;
          base = hits.size();
          hits.resize(base + 256);
          tiles.push_back(tile);
          farthest[tile] = 1 / near;
        }
        for (int y = std::max(y0, j * 16); y <= std::min(y1, j * 16 + 15); ++y)
          for (int x = std::max(x0, i * 16); x <= std::min(x1, i * 16 + 15); ++x) {
            float s = ((x - a.x) * v.y - (y - a.y) * v.x) * reciprocal;
            float r = ((y - a.y) * u.x - (x - a.x) * u.y) * reciprocal;
            if (s < 0 || r < 0 || s + r > 1) continue;
            Hit& hit = hits[base + (y % 16) * 16 + x % 16];
            float z = (1 - s - r) * a.z + s * b.z + r * c.z;
            if (z <= hit.inv || (!kind && !hit.kind)) continue;
            hit.inv = z;
            hit.kind = kind;
            if (!kind) continue;
            farthest[tile] = std::min(farthest[tile], z);
            hit.normal =
                pose.rotate(t.n[0] * ((1 - s - r) * a.z) + t.n[1] * (s * b.z) + t.n[2] * (r * c.z));
          }
      }
  }

  // Reject occluders whose sphere misses every occupied tile.
  bool visible(Vec center, float radius) const {
    Vec d = center - eye;
    float z = dot(d, forward);
    if (z + radius < near) return false;
    if (z - radius < near) return true;
    Vec p = project(center);
    float scale = radius / (z - radius);
    float rx = (focal + std::abs(p.x - width * .5f)) * scale;
    float ry = (focal + std::abs(p.y - height * .5f)) * scale;
    int x0 = std::max(0, int((p.x - rx) / 16)), x1 = std::min(stride - 1, int((p.x + rx) / 16));
    int y0 = std::max(0, int((p.y - ry) / 16)),
        y1 = std::min((height - 1) / 16, int((p.y + ry) / 16));
    for (int y = y0; y <= y1; ++y)
      for (int x = x0; x <= x1; ++x)
        if (index[y * stride + x] >= 0) return true;
    return false;
  }

  static float exit_distance(float p, float d, float low, float high) {
    if (std::abs(d) < 1e-7f) return 1e8f;
    return ((d > 0 ? high : low) - p) / d;
  }

  int shade(Blend* blend, const Pixel* probe, const float* room) {
    int count = 0;
    Vec origin{room[1], room[2], room[0] + room[3]};
    for (int tile : tiles)
      for (int j = 0; j < 256; ++j) {
        Hit hit = hits[index[tile] + j];
        if (!hit.kind) continue;
        int x = tile % stride * 16 + j % 16, y = tile / stride * 16 + j / 16;
        Vec ray = forward + right * ((x + .5f - width * .5f) / focal) +
                  down * ((y + .5f - height * .5f) / focal);
        Vec n = unit(hit.normal), incident = unit(ray);
        float cosine = dot(n, incident);
        Pixel sample{};
        int source = -1;
        float weight;
        if (hit.kind >= Steel) {
          // Intersect the reflected ray from the surface with the room
          // box. Look up that hit from the actual Cycles capture point.
          Vec p = eye + ray * (1 / hit.inv), d = incident - n * (2 * cosine);
          bool wood = hit.kind == Parquet;
          // The daylight probe only covers the room up to the doorway.
          // Beyond it the hall and study keep their native material.
          if (wood && p.y >= 1.85f) continue;
          float extent = wood ? 3.4f : 3.055f;
          float t = std::min({exit_distance(p.x, d.x, -extent, extent),
                              exit_distance(p.y, d.y, wood ? -2.65f : -4.54f,
                                            wood ? 1.85f : 1.525f),
                              exit_distance(p.z, d.z, room[0], room[0] + (wood ? 2.7f : 3.f))});
          Vec v = p + d * t - origin;
          float az = 128 + 40.743665f * std::atan2(-v.y, v.x);
          float el = 64 - 40.743665f * std::atan2(v.z, std::hypot(v.x, v.y));
          int u = int(az) & 255, row = std::clamp(int(el), 0, 127);
          sample = probe[(hit.kind == Glazing ? 32768 : 0) + row * 256 + u];
          weight = hit.kind == Steel ? .19f : .36f;
          if (wood) {
            // Bilinear filtering prevents moving steps in the varnish.
            int next = std::min(row + 1, 127);
            float a = az - std::floor(az), b = el - std::floor(el);
            for (int k = 0; k < 3; ++k) {
              auto line = [&](int y) {
                return (1-a) * probe[y * 256 + u].c[k] +
                       a * probe[y * 256 + ((u + 1) & 255)].c[k];
              };
              sample.c[k] = Byte((1-b) * line(row) + b * line(next) + .5f);
            }
            // Screen-space reflection with the room envelope as a depth
            // proxy. Project the reflected hit into this camera, falling
            // back to the prefiltered probe beyond the sensor boundary.
            Vec q = project(p + d * t);
            weight = .04f + .65f * std::pow(1.f - std::abs(cosine), 5.f);
            weight *= std::clamp((1.85f - p.y) * 1.6f, 0.f, 1.f);
            // Negative indices below -1 select the glossy screen buffer.
            // Clamp to its border, fading to the probe at the frame edge.
            int sx = std::clamp(int(q.x), 0, width - 1);
            int sy = std::clamp(int(q.y), 0, height - 1);
            source = -2 - (sy * width + sx);
          }
          // Smoked appliance glazing attenuates the reflected room.
          if (hit.kind == Glazing)
            for (auto& channel : sample.c) channel /= 4;
        } else {
          // Snell's law at the nearest interface. Use a short effective
          // path through the vessel or stream and sample this frame only.
          if (cosine > 0) n = n * (-1);
          float eta = hit.kind == Water ? 1 / 1.333f : 1 / 1.50f;
          float distance = hit.kind == Water ? .012f : .010f;
          Vec refracted = incident * eta + n * (eta * std::abs(cosine) -
                                                std::sqrt(1 - eta * eta * (1 - cosine * cosine)));
          Vec q = project(eye + ray * (1 / hit.inv) + refracted * distance);
          if (!q.z) continue;
          int sx = std::clamp(int(q.x + .5f), 0, width - 1),
              sy = std::clamp(int(q.y + .5f), 0, height - 1);
          // The input is the immutable 2x Studio frame, including tint.
          source = sy * width + sx;
          weight = .65f * std::min(1.f, 4 * std::abs(cosine));
        }
        blend[count++] = {y * width + x, source, sample, Byte(255 * weight)};
      }
    return count;
  }
};
}  // namespace

extern "C" int project_scene(int w, int h, float focal, float near, int count, int water_count,
                             Blend* blend, const double* camera, const double* pos,
                             const double* rot, const float* room, const Mesh* meshes,
                             const Sphere* bounds, const Triangle* tri, const Pixel* probe,
                             const Triangle* water) {
  const double identity[] = {1, 0, 0, 0, 1, 0, 0, 0, 1}, zero[] = {0, 0, 0};
  Pose fixed(zero, identity);
  auto axis = [&](int i) {
    return Vec{float(camera[i + 3]), float(camera[i + 6]), float(camera[i + 9])};
  };
  int stride = (w + 15) / 16;
  Pass pass{w,
            h,
            focal,
            near,
            read(camera),
            axis(0),
            axis(1) * (-1),
            axis(2) * (-1),
            stride,
            std::vector<int>(stride * ((h + 15) / 16), -1),
            {},
            {},
            std::vector<float>(stride * ((h + 15) / 16))};
  pass.hits.reserve(w * h / 6);
  for (int i = 0; i < water_count; ++i) pass.raster(water[i], Water, fixed);
  for (int i = 0; i < count; ++i) {
    Mesh m = meshes[i];
    if (!probe && m.kind >= Steel) m.kind = Opaque;
    int g = m.geom;
    Pose pose = g < 0 ? fixed : Pose(pos + 3 * g, rot + 9 * g);
    if (!m.kind &&
        (pass.tiles.empty() || !pass.visible(pose.apply(bounds[i].center), bounds[i].radius)))
      continue;
    for (int j = m.start; j < m.start + m.count; ++j)
      pass.raster(tri[j], m.kind, pose, meshes[0].kind == Parquet);
  }
  return pass.shade(blend, probe, room);
}

// Read refracted samples from the original buffer, never a previously blended pixel.
extern "C" void resolve(int w, int h, const Pixel* __restrict src, Pixel* __restrict out,
                        const Blend* blend, int count, int scale, const Pixel* glossy) {
  if (scale == 1) {
    std::copy_n(src, w * h, out);
  } else for (int y = 0; y < h; ++y) {
    auto* row = src + 4 * y * w;
    for (int x = 0; x < w; ++x)
      for (int k = 0; k < 3; ++k)
        out[y * w + x].c[k] = (row[2 * x].c[k] + row[2 * x + 1].c[k] + row[2 * x + 2 * w].c[k] +
                               row[2 * x + 2 * w + 1].c[k] + 2) /
                              4;
  }
  for (int i = 0; i < count; ++i) {
    const Blend& b = blend[i];
    auto& pixel = out[b.dst];
    Pixel sample = b.color;
    if (b.src < -1 && glossy) {
      // Bright window reflections add energy in linear light. Approximate
      // the sRGB transfer with gamma two and fade into the probe at edges.
      int s = -2 - b.src, x = s % w, y = s / w;
      float edge = std::min({x, y, w - 1 - x, h - 1 - y});
      // The display buffer clips the daylight visible through the windows.
      // Retain the local sky radiance from the box-projected probe.
      float screen = .38f * std::min(1.f, edge * 14 / h);
      // Preserve dark contacts where the reflected sky is occluded.
      float f = b.alpha / 255.f * std::clamp(pixel.c[0] / 68.f, .12f, 1.f);
      for (int k = 0; k < 3; ++k) {
        float reflected = screen * glossy[s].c[k] + (1 - screen) * 1.73f * sample.c[k];
        float base = pixel.c[k];
        float linear = (1-f) * base * base + f * reflected * reflected;
        pixel.c[k] = Byte(std::min(255.f, std::sqrt(linear) + .5f));
      }
      continue;
    } else if (b.src >= 0 && scale == 1) {
      sample = src[b.src];
    } else if (b.src >= 0) {
      const Pixel* p = src + 4 * w * (b.src / w) + 2 * (b.src % w);
      for (int k = 0; k < 3; ++k)
        sample.c[k] = (p[0].c[k] + p[1].c[k] + p[2 * w].c[k] + p[2 * w + 1].c[k] + 2) / 4;
    }
    for (int k = 0; k < 3; ++k)
      pixel.c[k] = (pixel.c[k] * (255 - b.alpha) + sample.c[k] * b.alpha + 127) / 255;
  }
}

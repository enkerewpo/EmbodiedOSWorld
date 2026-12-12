// Position based fluids. SI at the interface, normalized separation in the
// kernel.
#include <cmath>
#include <cstring>
#include <new>
#ifdef __CUDACC__
#include <cuda_runtime.h>
#define FN __device__
#define KERNEL __global__
#define FOR                                                                    \
  int i = blockIdx.x * blockDim.x + threadIdx.x;                               \
  if (i >= s.n)                                                                \
    return;
#define RUN(f) f<<<(s.n + 127) / 128, 128>>>(s)
#define ADD(a, b) atomicAdd(&(a), b)
#define CHECK(x)                                                               \
  if ((x) != cudaSuccess)                                                      \
  return -1
#else
#define FN inline
#define KERNEL static
#define FOR for (int i = 0; i < s.n; i++)
#define RUN(f) f(s)
#define ADD(a, b) ((a) += (b))
#endif

namespace {
struct V {
  float x, y, z;
};
FN V operator+(V a, V b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
FN V operator-(V a, V b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
FN V operator*(V a, float f) { return {a.x * f, a.y * f, a.z * f}; }
FN float dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
FN V cross(V a, V b) {
  return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}

// Rotation rows map from parent coordinates to local coordinates.
struct Frame {
  V pos, u, v, w;
  FN V local(V p) const {
    V q = p - pos;
    return {dot(q, u), dot(q, v), dot(q, w)};
  }
  FN V world(V d) const { return u * d.x + v * d.y + w * d.z; }
};
struct Body {
  Frame frame;
  V com;
  float bound;
  int first, end;
};
struct Shape {
  Frame frame;
  V size;
  int kind, first, end;
};
struct Face {
  V normal, a, b, c;
};
static_assert(sizeof(Body) == 18 * 4 && sizeof(Shape) == 18 * 4 &&
              sizeof(Face) == 12 * 4);
constexpr int bins = 65536, cap = 96;
struct State {
  int n;
  float dx, dt;
  int nb;
  V gravity;
  Body *bodies;
  Shape *shapes;
  Face *faces;
  int *resting;
  V *x, *v, *p, *tmp, *reaction;
  float *lambda;
  int *head, *next, *count, *ids, *overflow;
};
FN int hash(int x, int y, int z) {
  return (x * 73856093u ^ y * 19349663u ^ z * 83492791u) & (bins - 1);
}
FN V cell(V p, float dx) {
  V q = p * (1.f / (2.1f * dx));
  return {floorf(q.x), floorf(q.y), floorf(q.z)};
}
KERNEL void predict(State s) {
  FOR {
    s.resting[i] = 0;
    V p = s.p[i] = s.x[i] + (s.v[i] + s.gravity * s.dt) * s.dt;
    V c = cell(p, s.dx);
    int &h = s.head[hash(c.x, c.y, c.z)];
#ifdef __CUDACC__
    s.next[i] = atomicExch(&h, i);
#else
    s.next[i] = h;
    h = i;
#endif
  }
}
KERNEL void neighbors(State s) {
  FOR {
    V p = s.p[i], c = cell(p, s.dx);
    int n = 0;
    for (int z = -1; z <= 1; z++)
      for (int y = -1; y <= 1; y++)
        for (int x = -1; x <= 1; x++) {
          for (int j = s.head[hash(c.x + x, c.y + y, c.z + z)]; j != -1;
               j = s.next[j]) {
            V d = p - s.p[j];
            if (i == j || dot(d, d) > 4.41f * s.dx * s.dx)
              continue;
            // Only accept particles belonging to this cell, even on hash
            // collisions.
            V t = cell(s.p[j], s.dx);
            if (t.x != c.x + x || t.y != c.y + y || t.z != c.z + z)
              continue;
            if (n == cap) {
              ADD(*s.overflow, 1);
              break;
            }
            s.ids[n++ * s.n + i] = j;
          }
        }
    s.count[i] = n;
  }
}
// Cubic spline with support 2 and volume per sample dx^3.
FN float weight(float r) {
  float t = fmaxf(0.f, 2 - r);
  return .318309886f *
         (r < 1 ? 1 - r * r * (1.5f - .75f * r) : .25f * t * t * t);
}
FN float gradient(float r) {
  float t = fmaxf(0.f, 2 - r);
  return .318309886f * (r < 1 ? -3 + 2.25f * r : -.75f * t * t / r);
}
KERNEL void density(State s) {
  FOR {
    float rho = weight(0), denom = 0;
    V sum = {};
    for (int k = 0; k < s.count[i]; k++) {
      int j = s.ids[k * s.n + i];
      V d = (s.p[i] - s.p[j]) * (1 / s.dx);
      float r = sqrtf(dot(d, d));
      rho += weight(r);
      V g = d * gradient(r);
      sum = sum + g;
      denom += dot(g, g);
    }
    s.lambda[i] = -fmaxf(0.f, rho - 1) / (denom + dot(sum, sum) + .25f);
  }
}

FN float length(V d) { return sqrtf(dot(d, d)); }
FN V positive(V d) { return {fmaxf(d.x, 0), fmaxf(d.y, 0), fmaxf(d.z, 0)}; }
FN V segment(V p, V a, V b) {
  V d = b - a;
  return a + d * fminf(1, fmaxf(0, dot(p - a, d) / dot(d, d)));
}
// For interior points use the most restrictive oriented plane. Outside a
// convex MuJoCo collision mesh, the closest feature may be an edge or vertex.
FN float meshDistance(V p, const Shape &g, const Face *faces, V &n, float pad) {
  float side = -1e30f, best = 1e30f;
  V closest = {};
  for (int j = g.first; j < g.end; ++j) {
    const Face &f = faces[j];
    float h = dot(p - f.a, f.normal);
    if (h >= pad)
      return h;
    if (h > side) {
      side = h;
      n = f.normal;
    }
    if (h <= 0)
      continue;
    V q = p - f.normal * h;
    V vertex[] = {f.a, f.b, f.c, f.a};
    bool inside = true;
    for (int k = 0; k < 3; ++k) {
      V a = vertex[k], b = vertex[k + 1];
      if (dot(cross(b - a, q - a), f.normal) < 0)
        inside = false;
      V d = p - segment(p, a, b);
      if (dot(d, d) < best) {
        best = dot(d, d);
        closest = d;
      }
    }
    if (inside) {
      n = f.normal;
      return h;
    }
  }
  if (side <= 0)
    return side;
  float r = sqrtf(best);
  n = closest * (1 / r);
  return r;
}
// Signed Euclidean distances to the compiled collision solids, positive
// in free space. Shape codes are private to liquid.py.
FN float distanceTo(V p, const Shape &g, const Face *faces, V &n, float pad) {
  V a = g.size;
  if (g.kind == 0) {
    n = {0, 0, 1};
    return p.z;
  }
  if (g.kind == 1) {
    V d = {fabsf(p.x) - a.x, fabsf(p.y) - a.y, fabsf(p.z) - a.z};
    if (d.x >= pad || d.y >= pad || d.z >= pad)
      return pad;
    V v = positive(d);
    float r = length(v);
    if (r > 0) {
      n = {copysignf(v.x / r, p.x), copysignf(v.y / r, p.y),
           copysignf(v.z / r, p.z)};
      return r;
    }
    if (d.x >= d.y && d.x >= d.z) {
      n = {copysignf(1, p.x), 0, 0};
      return d.x;
    }
    if (d.y >= d.z) {
      n = {0, copysignf(1, p.y), 0};
      return d.y;
    }
    n = {0, 0, copysignf(1, p.z)};
    return d.z;
  }
  if (g.kind == 2) {
    float r = sqrtf(p.x * p.x + p.y * p.y), side = r - a.x,
          top = fabsf(p.z) - a.y;
    V radial = r > 0 ? V{p.x / r, p.y / r, 0} : V{1, 0, 0};
    V axial = {0, 0, copysignf(1, p.z)};
    if (side > 0 && top > 0) {
      V d = radial * side + axial * top;
      n = d * (1 / length(d));
      return length(d);
    }
    n = side > top ? radial : axial;
    return fmaxf(side, top);
  }
  if (g.kind == 3) {
    p.z -= fminf(a.y, fmaxf(-a.y, p.z));
    float r = length(p);
    n = r > 0 ? p * (1 / r) : V{1, 0, 0};
    return r - a.x;
  }
  if (fabsf(p.x) > a.x + pad || fabsf(p.y) > a.y + pad ||
      fabsf(p.z) > a.z + pad)
    return pad;
  return meshDistance(p, g, faces, n, pad);
}
FN void collide(const State &s, int i, V &p, float pad) {
  for (int j = 0; j < s.nb; j++) {
    const Body &b = s.bodies[j];
    V q = p - b.frame.pos;
    if (dot(q, q) > (b.bound + pad) * (b.bound + pad))
      continue;
    V x = b.frame.local(p);
    for (int k = b.first; k < b.end; k++) {
      const Shape &g = s.shapes[k];
      V normal = {};
      float d = distanceTo(g.frame.local(x), g, s.faces, normal, pad);
      if (d >= pad)
        continue;
      V push = g.frame.world(normal) * (pad - d);
      x = x + push;
      V delta = b.frame.world(push);
      V torque = cross(p - b.com, delta);
      V *reaction = s.reaction + 2 * j;
      ADD(reaction[0].x, -delta.x);
      ADD(reaction[0].y, -delta.y);
      ADD(reaction[0].z, -delta.z);
      ADD(reaction[1].x, -torque.x);
      ADD(reaction[1].y, -torque.y);
      ADD(reaction[1].z, -torque.z);
      if (j == 0)
        s.resting[i] = 1;
      p = p + delta;
    }
  }
}
KERNEL void project(State s) {
  FOR {
    V corr = {};
    for (int k = 0; k < s.count[i]; k++) {
      int j = s.ids[k * s.n + i];
      V d = (s.p[i] - s.p[j]) * (1 / s.dx);
      float r = sqrtf(dot(d, d));
      // Short-range repulsion prevents isolated pairs collapsing at the
      // surface.
      float repulsion = .18f * fmaxf(.85f - r, 0.f);
      corr = corr +
             d * (.65f * (s.lambda[i] + s.lambda[j]) * gradient(r) + repulsion);
    }
    V p = s.p[i] + corr * s.dx;
    float pad = .48f * s.dx;
    collide(s, i, p, pad);
    s.tmp[i] = p;
  }
}
KERNEL void finish(State s) {
  FOR {
    V v = (s.p[i] - s.x[i]) * (1 / s.dt), dv = {};
    for (int k = 0; k < s.count[i]; k++) {
      int j = s.ids[k * s.n + i];
      V d = (s.p[i] - s.p[j]) * (1 / s.dx);
      V u = (s.p[j] - s.x[j]) * (1 / s.dt);
      float r = sqrtf(dot(d, d));
      dv = dv + (u - v) * (.12f * weight(r)) -
           d * (.0015f * fmaxf(0.f, 1 - fabsf(r - 1.3f) * 2));
    }
    s.v[i] = (v + dv) * (s.resting[i] ? .92f : 1.f);
  }
}

template <class T> bool alloc(T *&a, int n) {
#ifdef __CUDACC__
  return cudaMalloc(&a, n * sizeof(T)) == cudaSuccess;
#else
  a = new (std::nothrow) T[n];
  return a != nullptr;
#endif
}

template <class T> void release(T *a) {
#ifdef __CUDACC__
  if (a)
    cudaFree(a);
#else
  delete[] a;
#endif
}
#ifdef __CUDACC__
#define UPLOAD(a, b, n) CHECK(cudaMemcpy(a, b, n, cudaMemcpyHostToDevice))
#define DOWNLOAD(a, b, n) CHECK(cudaMemcpy(a, b, n, cudaMemcpyDeviceToHost))
#define CLEAR(a, b, n) CHECK(cudaMemset(a, b, n))
#else
#define UPLOAD(a, b, n) memcpy(a, b, n)
#define DOWNLOAD(a, b, n) memcpy(a, b, n)
#define CLEAR(a, b, n) memset(a, b, n)
#endif
} // namespace
#define API extern "C" __attribute__((visibility("default")))

API void destroy(State *p) {
  if (!p)
    return;
  State &s = *p;
  release(s.x);
  release(s.v);
  release(s.p);
  release(s.tmp);
  release(s.lambda);
  release(s.head);
  release(s.next);
  release(s.count);
  release(s.ids);
  release(s.reaction);
  release(s.resting);
  release(s.bodies);
  release(s.shapes);
  release(s.faces);
  delete p;
}

API int initialize(State **handle, int n, float dx, float dt, V *x, int nb,
                   int ng, Shape *shapes, int nf, Face *faces, V *gravity) {
  *handle = new (std::nothrow) State{};
  if (!*handle)
    return -1;
  State &s = **handle;
  s.n = n;
  s.dx = dx;
  s.dt = dt;
  s.nb = nb;
  s.gravity = *gravity;
  if (!alloc(s.x, n) || !alloc(s.p, n) || !alloc(s.v, n) || !alloc(s.tmp, n) ||
      !alloc(s.lambda, n) || !alloc(s.head, bins) || !alloc(s.next, n) ||
      !alloc(s.count, n) || !alloc(s.ids, n * cap) ||
      !alloc(s.reaction, 2 * nb + 1) || !alloc(s.resting, n) ||
      !alloc(s.bodies, nb) || !alloc(s.shapes, ng) || !alloc(s.faces, nf + 1))
    return -1;
  s.overflow = reinterpret_cast<int *>(s.reaction + 2 * nb);
  UPLOAD(s.x, x, n * sizeof(V));
  UPLOAD(s.shapes, shapes, ng * sizeof(Shape));
  if (nf) {
    UPLOAD(s.faces, faces, nf * sizeof(Face));
  }
  CLEAR(s.v, 0, n * sizeof(V));
  return 0;
}

API int step(State *handle, Body *walls, V *out, V *snapshot) {
  State &s = *handle;
  UPLOAD(s.bodies, walls, s.nb * sizeof(Body));
  CLEAR(s.head, -1, bins * sizeof(int));
  CLEAR(s.reaction, 0, (2 * s.nb + 1) * sizeof(V));
  RUN(predict);
  RUN(neighbors);
  for (int k = 0; k < 4; k++) {
    RUN(density);
    RUN(project);
    V *p = s.tmp;
    s.tmp = s.p;
    s.p = p;
  }
  RUN(finish);
  V *p = s.x;
  s.x = s.p;
  s.p = p;

  DOWNLOAD(out, s.reaction, (2 * s.nb + 1) * sizeof(V));
  DOWNLOAD(snapshot, s.x, s.n * sizeof(V));
  return out[2 * s.nb].x != 0;
}

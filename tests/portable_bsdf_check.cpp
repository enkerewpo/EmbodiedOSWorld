// CPU harness for the actual GLSL BSDF helpers (inserted by pytest).
#include <algorithm>
#include <cmath>
#include <cassert>
#include <iostream>
using std::min; using std::max; using std::clamp;
constexpr float PI = 3.14159265359f;
struct vec2 { float x,y; vec2(float x, float y):x(x),y(y){} };
struct vec3 { float x,y,z; vec3(float a):x(a),y(a),z(a){} vec3(float x,float y,float z):x(x),y(y),z(z){} };
vec2 operator*(float a,vec2 b){return {a*b.x,a*b.y};}
vec3 operator+(vec3 a,vec3 b){return {a.x+b.x,a.y+b.y,a.z+b.z};}
vec3 operator-(vec3 a,vec3 b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
vec3 operator-(vec3 a){return {-a.x,-a.y,-a.z};}
vec3 operator*(vec3 a,vec3 b){return {a.x*b.x,a.y*b.y,a.z*b.z};}
vec3 operator/(vec3 a,vec3 b){return {a.x/b.x,a.y/b.y,a.z/b.z};}
float dot(vec3 a,vec3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
float dot(vec2 a,vec2 b){return a.x*b.x+a.y*b.y;}
vec3 cross(vec3 a,vec3 b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
vec3 normalize(vec3 a){return a/std::sqrt(dot(a,a));}
vec3 reflect(vec3 a,vec3 n){return a-2.0f*dot(a,n)*n;}
vec3 mix(vec3 a,vec3 b,float t){return (1-t)*a+t*b;}
// SHADER_HELPERS
float radical_inverse(unsigned i) {
    float r=0,scale=.5f;
    while(i) { r+=float(i&1)*scale; i>>=1; scale*=.5f; }
    return r;
}
int main() {
    const vec3 n(0,0,1), base(.7f,.4f,.2f);
    for(float rough : {.2f,.5f,1.f}) for(float metal : {0.f,1.f}) for(float nv : {.2f,1.f}) {
        vec3 v(std::sqrt(1-nv*nv),0,nv), sampled(0), integrated(0);
        constexpr unsigned count=262144, nz=4096, np=1024;
        double sums[3]={}, integrals[3]={};
        for(unsigned i=0;i<count;++i) {
            vec2 u((i+.5f)/count,radical_inverse(i));
            vec3 out=bounce_direction(-v,n,rough,metal,u);
            assert(std::abs(dot(out,out)-1)<2e-5f);
            vec3 w=bounce_weight(-v,n,out,base,rough,metal);
            assert(std::isfinite(w.x) && w.x>=0);
            sums[0]+=w.x; sums[1]+=w.y; sums[2]+=w.z;
        }
        // Independent uniform solid-angle quadrature, not the sampling PDF.
        for(unsigned iz=0;iz<nz;++iz) for(unsigned ip=0;ip<np;++ip) {
            float z=(iz+.5f)/nz,phi=2*PI*(ip+.5f)/np,r=std::sqrt(1-z*z);
            vec3 l(r*std::cos(phi),r*std::sin(phi),z);
            vec3 value=brdf(n,v,l,base,rough,metal);
            integrals[0]+=value.x; integrals[1]+=value.y; integrals[2]+=value.z;
        }
        sampled=vec3(sums[0]/count,sums[1]/count,sums[2]/count);
        integrated=vec3(integrals[0],integrals[1],integrals[2])*(2*PI/float(nz*np));
        std::cout<<rough<<" "<<metal<<" "<<nv<<" sample "<<sampled.x<<" quadrature "<<integrated.x<<"\n";
        assert(std::abs(sampled.x-integrated.x)<.015f);
        assert(std::abs(sampled.y-integrated.y)<.015f);
        assert(std::abs(sampled.z-integrated.z)<.015f);
        assert(sampled.x<=1.01f);
    }
}

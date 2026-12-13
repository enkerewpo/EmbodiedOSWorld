// CPU-only orthographic point renderer. Geometry is local to each rigid body.
// Stored positions and scalar-first quaternions are in world coordinates.
function rotate([x, y, z], [, , , w, a, b, c]) {
  const u = 2 * (b * z - c * y), v = 2 * (c * x - a * z), t = 2 * (a * y - b * x);
  return [x - w * u + b * t - c * v, y - w * v + c * u - a * t, z - w * t + a * v - b * u];
}

export function worldView(canvas) {
  const ctx = canvas.getContext("2d", {willReadFrequently:true});
  let tracks, model, index, yaw, pitch, zoom, center, span, spanHeight;
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

  function draw() {
    if (!tracks || !canvas.clientWidth) return;
    const w = canvas.width = canvas.clientWidth, h = canvas.height = canvas.clientHeight;
    const scale = zoom * Math.min(h, w) / span;
    const c = Math.cos(yaw), s = Math.sin(yaw), p = Math.sin(pitch), q = Math.cos(pitch);
    const axes = [[c, s, 0], [s*p, -c*p, -q], [s*q, -c*q, p]];
    function project(point) {
      const v = center.map((n, i) => point[i] - n);
      return [w/2 + scale * dot(axes[0], v), h/2 + scale * dot(axes[1], v), dot(axes[2], v)];
    }
    function line(path, color, width) {
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.beginPath();
      for (const point of path) {
        const [x, y] = project(point);
        ctx.lineTo(x, y);
      }
      ctx.stroke();
    }
    for (let i = -20; i <= 20; i++) {
      line([[i/5,-4,0],[i/5,4,0]], "#284453", 1);
      line([[-4,i/5,0],[4,i/5,0]], "#284453", 1);
    }
    if (model) {
      const img = ctx.getImageData(0, 0, w, h);
      const depth = new Float32Array(w * h).fill(-Infinity);
      for (const [name, pts] of Object.entries(model.clouds)) {
        const pose = model.poses[index][name];
        const [ox, oy, oz] = project(pose);
        // Inverse-rotate the three view axes once, instead of rotating every point.
        const [u, v, d] = axes.map(axis => rotate(axis, pose));
        const fade = Math.max(.22, Math.min(1, 1.5 + oz / span * 1.8));
        const radius = Math.min(3, Math.round(scale / 200));
        for (let j = 0; j < pts.length; j += 6) {
          const a = pts[j], b = pts[j+1], f = pts[j+2];
          const x = Math.round(ox + scale * (u[0]*a + u[1]*b + u[2]*f));
          const y = Math.round(oy + scale * (v[0]*a + v[1]*b + v[2]*f));
          if (x < radius || y < radius || x >= w-radius || y >= h-radius) continue;
          const z = oz + d[0]*a + d[1]*b + d[2]*f;
          for (let r = -radius; r <= radius; r++) {
            for (let k = -radius; k <= radius; k++) {
              const offset = (y+r)*w + x+k;
              if (depth[offset] >= z) continue;
              depth[offset] = z;
              img.data[offset*4] = pts[j+3] * fade;
              img.data[offset*4+1] = pts[j+4] * fade;
              img.data[offset*4+2] = pts[j+5] * fade;
              img.data[offset*4+3] = 255;
            }
          }
        }
      }
      ctx.putImageData(img, 0, 0);
    }
    for (const [path, color] of [[tracks.base, "#ffbf65"], [tracks.tcp, "#63d5ff"]]) {
      line(path, color + "80", 2);
      line(path.slice(0, index+1), color, 3);
      const [x,y] = project(path[index]);
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(x,y,5,0,Math.PI*2);
      ctx.fill();
      ctx.strokeStyle = "#142b3b";
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }
    ctx.fillStyle = "#e2f2f9";
    ctx.fillRect(8,h-10,.2*scale,1);
    ctx.fillText("0.2 m", 8,h-15);
  }

  function fit() {
    yaw = .36;
    pitch = .39;
    zoom = 1;
    draw();
  }
  canvas.onpointerdown = e => canvas.setPointerCapture(e.pointerId);
  canvas.onpointermove = e => {
    if (!canvas.hasPointerCapture(e.pointerId)) return;
    yaw -= e.movementX / 100;
    pitch = Math.max(-1.55, Math.min(1.55, pitch + e.movementY / 100));
    draw();
  };
  canvas.onwheel = e => {
    e.preventDefault();
    zoom = Math.max(.25, Math.min(5, zoom * Math.exp(-e.deltaY/600)));
    draw();
  };
  new ResizeObserver(draw).observe(canvas);
  return {
    fit,
    load(data) {
      tracks = data;
      model = null;
      index = 0;
      const extrema = [0,1,2].map(i => [...data.tcp, ...data.base].map(row => row[i]));
      const low = extrema.map(v => Math.min(...v)), high = extrema.map(v => Math.max(...v));
      high[2] = Math.max(high[2], low[2]+.82);
      spanHeight = high[2] - low[2];
      center = low.map((n,i) => (n+high[i])/2);
      span = Math.max(...high.map((n,i) => n-low[i])) * 1.36;
      fit();
    },
    replay(data) {
      for (const [key, encoded] of Object.entries(data.clouds)) {
        const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
        data.clouds[key] = new Float32Array(bytes.buffer);
      }
      // Fit taller robots from the body origins near the base and tool paths.
      // Ignore distant furniture so it does not shrink the manipulation area.
      const low = center[2] - spanHeight/2;
      let high = center[2] + spanHeight/2;
      for (const row of data.poses) {
        for (const [x,y,z] of Object.values(row)) {
          if (Math.hypot(x-center[0], y-center[1]) < .65)
            high = Math.max(high, z+.16);
        }
      }
      center[2] = (low+high)/2;
      span = Math.max(span, (high-low)*1.36);
      model = data;
      draw();
    },
    show(frame) { index = frame; draw(); }
  };
}

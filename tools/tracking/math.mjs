// MediaPipe packs 4x4 transformation matrices column first. Remove translation
// and scale. Each column of the result is an axis of the face in camera space.
export function rotation(data) {
  const out = [];
  for (const i of [0, 4, 8]) {
    const axis = data.slice(i, i + 3);
    const length = Math.hypot(...axis);
    for (const v of axis) out.push(v / length);
  }
  return out;
}

// R_neutral^T R removes even a tilted camera's fixed rotation. Express yaw
// and pitch in the player's neutral frame, independently of the mirrored preview.
export function angles(base, frame) {
  function dot(i, j) {
    return base[i] * frame[j] + base[i+1] * frame[j+1] + base[i+2] * frame[j+2];
  }
  const deg = 180 / Math.PI;
  return [
    -Math.atan2(dot(0, 6), dot(6, 6)) * deg,
    Math.atan2(dot(3, 6), Math.hypot(dot(0, 6), dot(6, 6))) * deg,
    // For Y-X-Z rotations these are cos(pitch) times sin(roll) and
    // cos(roll). Using the X-X entry here also folds yaw into the result.
    Math.atan2(dot(3, 0), dot(3, 3)) * deg,
  ];
}

// Project each iris into its own eye's local coordinate system. Use the real
// pixel aspect ratio. A closed or severely foreshortened eye invalidates gaze.
export function inspectEyes(points, w, h) {
  function eye(a, b, c, top, bottom) {
    const dx = (points[b].x - points[a].x) * w;
    const dy = (points[b].y - points[a].y) * h;
    const size = dx*dx + dy*dy;
    if (size < 14*14) return 'small';
    function project(i) {
      const x = (points[i].x - points[a].x) * w;
      const y = (points[i].y - points[a].y) * h;
      return [(dx*x + dy*y) / size, (dx*y - dy*x) / size];
    }
    const [u, v] = project(c);
    if (u < 0.05 || u > 0.95) return 'edge';
    if (project(bottom)[1] - project(top)[1] < 0.115) return 'closed';
    return [u, v];
  }
  const left = eye(33, 133, 468, 159, 145);
  const right = eye(362, 263, 473, 386, 374);
  if (typeof left === 'string') return left;
  if (typeof right === 'string') return right;
  return left.map((v, i) => (v + right[i]) / 2);
}

export function eyes(points, w, h) {
  const result = inspectEyes(points, w, h);
  return Array.isArray(result) ? result : null;
}

export function median(values) {
  const arr = [...values].sort((a,b) => a-b);
  const i = Math.floor(arr.length / 2);
  return (arr[i] + arr[arr.length-1-i]) / 2;
}

export function center(frames) {
  return frames[0].map((_, i) => median(frames.map(f => f[i])));
}

// Each pair fixes the same screen point while the head moves in opposite
// directions. Subtraction cancels the unknown resting iris position. Solve
// for both iris coordinates together, including incidental cross-axis motion.
// Rows contain relative yaw, pitch, roll (degrees), then eye-local u and v.
export function fitHead(poses) {
  if (poses.length !== 6 || poses.some(p => p.length !== 5 || !p.every(Number.isFinite))) return null;
  const limits = [];
  const rows = [];
  for (let axis = 0; axis < 3; axis++) {
    const a = poses[axis*2], b = poses[axis*2+1];
    const reach = Math.min(Math.abs(a[axis]), Math.abs(b[axis]));
    if (reach < 4 || a[axis]*b[axis] >= 0) return null;
    limits.push(reach);
    rows.push(a.map((x, i) => x - b[i]));
  }
  // Partial pivoting. Reject nearly parallel movements instead of amplifying noise.
  for (let i = 0; i < 3; i++) {
    let pivot = i;
    for (let j = i+1; j < 3; j++) {
      if (Math.abs(rows[j][i]) > Math.abs(rows[pivot][i])) pivot = j;
    }
    [rows[i], rows[pivot]] = [rows[pivot], rows[i]];
    const scale = rows[i][i];
    if (Math.abs(scale) < 3) return null;
    rows[i] = rows[i].map(x => x/scale);
    for (let j = 0; j < 3; j++) {
      if (i !== j) rows[j] = rows[j].map((x,k) => x - rows[j][i]*rows[i][k]);
    }
  }
  const slopes = rows.map(row => row.slice(3));
  return {
    limits,
    accepts: delta => delta.every((x,i) => Math.abs(x) <= limits[i]),
    correct: (eye, delta) => eye.map((x,k) => x - delta.reduce((s,d,i) => s + d*slopes[i][k], 0)),
  };
}

// Fit a 2D affine mapping to per-target medians. Both axes may be coupled
// when the phone sits beside or below the screen. Do not clamp test results.
export function fit(samples) {
  const mean = [0,1,2,3].map(i => samples.reduce((sum,s) => sum+s[i], 0) / samples.length);
  const rows = samples.map(s => s.map((v,i) => v - mean[i]));
  const cov = (a,b) => rows.reduce((sum,r) => sum + r[a]*r[b], 0) / rows.length;
  const xx = cov(0,0), yy = cov(1,1), xy = cov(0,1);
  const det = xx*yy - xy*xy;
  if (Math.min(xx, yy) < 0.000004 || det < xx*yy*0.035) return null;
  const axes = [2,3].map(i => [
    (yy*cov(0,i) - xy*cov(1,i)) / det,
    (xx*cov(1,i) - xy*cov(0,i)) / det,
  ]);
  return ([x,y]) => axes.map(([a,b],i) => mean[i+2] + a*(x-mean[0]) + b*(y-mean[1]));
}

// hit only tells the horizontal third. cellHit also tells the top half from the
// bottom one, which is what choosing a target by gaze needs.
export function errorAt(actual, target, w, h) {
  const xPx = (actual[0]-target[0])*w, yPx = (actual[1]-target[1])*h;
  const px = Math.hypot(xPx, yPx);
  const zone = x => Math.max(0, Math.min(2, Math.floor(x*3)));
  const inside = actual.every(x => x >= 0 && x <= 1);
  const sameZone = zone(actual[0]) === zone(target[0]);
  const sameCell = sameZone && (actual[1] < .5) === (target[1] < .5);
  return {px, xPx, yPx, percent: 100*px/Math.hypot(w,h), inside, sameZone, sameCell,
    hit: inside && sameZone, cellHit: inside && sameCell};
}

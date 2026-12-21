import * as T from './vendor/three.module.js';

export const home = { x: 1.7, z: -5.25, h: 3.28 };
const tau = Math.PI * 2;

// Keep the miniature identical when the camera or the analysis layer changes.
function garden(scene) {
  let seed = 4701;
  function random() {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const box = new T.BoxGeometry();
  const bud = new T.IcosahedronGeometry(1, 0);
  const ball = new T.DodecahedronGeometry(1, 0);
  const cone = new T.ConeGeometry(1, 1, 8);
  const cylinder = new T.CylinderGeometry(1, 1, 1, 12);
  const pose = new T.Object3D();
  const batches = new Map();
  const foliage = new Set();
  function part(shape, color, x, y, z, w, h, d, rx = 0, ry = 0, rz = 0) {
    pose.position.set(x, y, z);
    pose.scale.set(w, h, d);
    pose.rotation.set(rx, ry, rz);
    pose.updateMatrix();
    if (!batches.has(shape)) batches.set(shape, []);
    batches.get(shape).push({ matrix: pose.matrix.clone(), color: new T.Color(color), x, z });
  }
  const timber = 0xae723b,
    cream = 0xffefcc;
  const green = [0x699935, 0x49832f, 0x497a21, 0x7fa526, 0x9bb936];
  const pick = (colors) => colors[Math.floor(random() * colors.length)];
  // Layers of clay, topsoil, turf and the pale gravel crossroads.
  part(box, 0x6a4737, 0, -0.8, 0, 13.14, 0.32, 13.14);
  part(box, 0x9a6141, 0, -0.48, 0, 13.29, 0.42, 13.29);
  part(box, 0x65402a, 0, -0.24, 0, 13.34, 0.2, 13.34);
  part(box, 0x8ca946, 0, -0.075, 0, 13.45, 0.26, 13.45);
  part(box, 0xd8b475, 0, 0.06, 0, 12.8, 0.018, 0.82);
  part(box, 0xe3c183, 0, 0.06, 0, 0.8, 0.02, 12.9);
  for (const side of [-1, 1]) {
    for (let i = 0; i < 80; i++) {
      const offset = random() * 13 - 6.5;
      const y = -0.27 - random() * 0.53;
      const edge = (y < -0.675 ? 6.56 : 6.63) * side;
      const color = pick([0x895435, 0xb4784d, 0x64402d]);
      const size = 0.035 + random() * 0.09;
      part(bud, color, edge, y, offset, 0.04, size * 0.6, size);
      part(bud, color, offset, y, edge, size, size * 0.6, 0.04);
    }
  }
  for (let i = 0; i < 120; i++) {
    const a = random() * 12.6 - 6.3,
      b = (random() - 0.5) * 0.73;
    part(bud, pick([0xbd995e, 0xf6dca1]), i % 2 ? a : b, 0.075, i % 2 ? b : a, 0.048, 0.012, 0.035);
  }
  // Painted fences leave a gate at each crossing.
  for (const side of [-1, 1]) {
    for (const direction of [-1, 1]) {
      for (let j = 0; j <= 6; j++) {
        const pos = direction * (0.67 + j * 0.94),
          edge = side * 6.38;
        part(box, cream, pos, 0.36, edge, 0.11, 0.63, 0.11);
        part(box, cream, edge, 0.36, pos, 0.11, 0.63, 0.11);
      }
      for (const h of [0.27, 0.5]) {
        part(box, 0xebd6a7, direction * 3.49, h, side * 6.38, 5.7, 0.088, 0.06);
        part(box, 0xebd6a7, side * 6.38, h, direction * 3.49, 0.06, 0.088, 5.7);
      }
    }
  }

  function cypress(x, z, height) {
    part(cylinder, 0x66432c, x, 0.42, z, 0.095, 0.85, 0.095);
    part(ball, 0x255e39, x, height * 0.54, z, 0.39, height * 0.4, 0.39);
    part(ball, 0x36783c, x, height * 0.76, z, 0.32, height * 0.33, 0.32);
  }
  for (const [x, z] of [
    [-5.9, -5.9],
    [-5, -5.9],
    [-0.8, -5.8],
    [-5.83, 5.9],
    [5.78, -5.8],
    [5.9, -4.8],
    [-5.9, -0.7],
  ]) {
    cypress(x, z, 1.85 + random() * 0.93);
  }

  // A gabled barn with a front loft, cross-braced door, slate roof and silo.
  const bx = -3.85,
    bz = -3.6;
  part(box, 0xba4430, bx, 0.8, bz, 3.12, 1.46, 2.51);
  for (let i = 0; i < 16; i++) {
    part(box, 0x9e3528, bx - 1.48 + i * 0.197, 0.83, bz + 1.26, 0.023, 1.38, 0.03);
  }
  for (const s of [-1, 1]) {
    const front = bz + s * 1.26;
    part(box, cream, bx - 1.54, 0.81, front, 0.1, 1.52, 0.11);
    part(box, cream, bx + 1.54, 0.81, front, 0.1, 1.52, 0.11);
    part(box, cream, bx, 1.49, front, 3.2, 0.11, 0.11);
    part(box, 0x812e24, bx, 0.72, front + s * 0.04, 1.22, 1.25, 0.06);
    part(box, cream, bx, 1.33, front + s * 0.08, 1.36, 0.09, 0.08);
    for (const end of [-1, 1]) {
      part(box, cream, bx + 0.61 * end, 0.7, front + s * 0.08, 0.09, 1.27, 0.08);
      part(box, cream, bx, 0.72, front + s * 0.08, 0.065, 1.62, 0.06, 0, 0, end * 0.79);
      part(box, cream, bx + end * 1.09, 0.93, front + s * 0.04, 0.51, 0.54, 0.07);
      part(box, 0x314546, bx + end * 1.09, 0.93, front + s * 0.09, 0.4, 0.43, 0.05);
    }
    for (let i = 0; i < 16; i++) {
      part(box, 0xc4442a, bx, 1.55 + i * 0.046, front, 3.12 - i * 0.19, 0.05, 0.05);
    }
    part(box, cream, bx, 1.79, front + s * 0.05, 0.41, 0.4, 0.05);
    part(box, 0x354447, bx, 1.79, front + s * 0.09, 0.31, 0.3, 0.05);
    part(box, 0x34414b, bx + s * 0.85, 1.88, bz, 1.96, 0.14, 2.97, 0, 0, -s * 0.46);
    for (let j = 0; j < 10; j++) {
      part(box, 0x495962, bx + s * 0.85, 1.96, bz - 1.39 + j * 0.31, 1.94, 0.04, 0.046, 0, 0, -s * 0.46);
    }
    part(box, cream, bx + s * 0.84, 1.89, bz + 1.49, 1.96, 0.11, 0.07, 0, 0, -s * 0.46);
  }
  part(box, 0xd9b984, bx, 0.077, -1.31, 1.49, 0.025, 1.96);
  part(cylinder, 0xb9c5bf, -1.41, 1.05, -4.65, 0.58, 2, 0.58);
  part(cone, 0x5e7679, -1.41, 2.31, -4.65, 0.65, 0.55, 0.65);
  for (const h of [0.23, 0.94, 1.88]) part(cylinder, 0x798c8b, -1.41, h, -4.65, 0.61, 0.085, 0.61);
  for (const [x, y, z] of [
    [-5.43, 0.35, -1.6],
    [-5.43, 0.35, -1],
    [-5.43, 0.89, -1.31],
  ]) {
    part(box, 0xe9ac3d, x, y, z, 0.86, 0.54, 0.55);
    for (const offset of [-0.24, 0.24]) part(box, 0xad6a28, x + offset, y, z, 0.037, 0.55, 0.57);
  }

  // The rotor turns in the plane perpendicular to the spindle.
  const tower = new T.CylinderGeometry(0.21, 0.42, 2.42, 10);
  part(tower, cream, -1.43, 1.28, -1.88, 1, 1, 1);
  part(cone, 0xb3452a, -1.43, 2.72, -1.88, 0.42, 0.59, 0.42);
  const rotorMount = new T.Group(),
    rotor = new T.Group();
  rotorMount.position.set(-1.43, 2.46, -1.88);
  rotorMount.rotation.y = 0.66;
  rotor.position.z = 0.38;
  rotorMount.add(rotor);
  scene.add(rotorMount);
  const sailPaint = new T.MeshLambertMaterial({ color: cream });
  const framePaint = new T.MeshLambertMaterial({ color: 0x694531 });
  for (let arm = 0; arm < 4; arm++) {
    const vane = new T.Group();
    vane.rotation.z = (arm * Math.PI) / 2;
    const beam = new T.Mesh(box, framePaint);
    beam.scale.set(0.06, 1.3, 0.065);
    beam.position.y = 0.65;
    const sail = new T.Mesh(box, sailPaint);
    sail.scale.set(0.23, 0.92, 0.04);
    sail.position.set(0.14, 0.84, 0);
    vane.add(beam, sail);
    rotor.add(vane);
  }
  const hub = new T.Mesh(ball, framePaint);
  hub.scale.setScalar(0.16);
  rotor.add(hub);

  const leaf = bud.clone();
  foliage.add(leaf);
  const canopy = ball.clone();
  foliage.add(canopy);
  function rosette(x, z, y, r) {
    for (let j = 0; j < 6; j++) {
      const a = (j * tau) / 6,
        radius = r * (0.62 + random() * 0.2);
      part(
        leaf,
        pick(green),
        x + Math.sin(a) * r * 0.46,
        y,
        z + Math.cos(a) * r * 0.46,
        r * 0.44,
        r * 0.38,
        radius,
        -0.52,
        a,
        0,
      );
    }
    part(leaf, 0x9fca42, x, y + 0.09, z, r * 0.57, r * 0.67, r * 0.54);
  }
  for (let row = 0; row < 7; row++) {
    const center = 0.92 + row * 0.795;
    part(box, 0x845536, -center, 0.14, 3.3, 0.65, 0.18, 5.29);
    part(box, 0x9b693c, 3.3, 0.14, center, 5.29, 0.18, 0.65);
    for (let j = 0; j < 9; j++) {
      const offset = 0.96 + j * 0.587;
      // Staked tomato vines to the west.
      part(box, timber, -center, 0.6, offset, 0.041, 0.9, 0.042);
      rosette(-center, offset, 0.39, 0.32);
      rosette(-center, offset, 0.69, 0.27);
      for (let k = 0; k < 3; k++) {
        const a = random() * tau;
        part(
          bud,
          pick([0xe74126, 0xfb6a22, 0xcc2e15]),
          -center + Math.cos(a) * 0.245,
          0.47 + random() * 0.22,
          offset + Math.sin(a) * 0.245,
          0.098,
          0.097,
          0.095,
        );
      }
      if (row < 4) {
        rosette(offset, center, 0.34, 0.32);
      } else {
        for (let k = 0; k < 8; k++) {
          const x = offset + random() * 0.49 - 0.25,
            z = center + random() * 0.55 - 0.27;
          const h = 0.48 + random() * 0.28;
          part(box, 0xc49122, x, 0.2 + h * 0.5, z, 0.035, h, 0.035);
          part(
            leaf,
            pick([0xf5c543, 0xffda65, 0xd9971c]),
            x,
            0.22 + h,
            z,
            0.092,
            0.21,
            0.095,
            0.16,
            random() * tau,
          );
        }
      }
    }
  }
  // Fruit trees with offset crowns and fruit clusters.
  for (let i = 0; i < 4; i++)
    for (let j = 0; j < 4; j++) {
      const x = 1.23 + i * 1.36,
        z = -1.21 - j * 1.34;
      const height = 1.06 + random() * 0.34;
      part(cylinder, 0x744427, x, 0.48, z, 0.107, 0.9, 0.107);
      part(canopy, 0x438033, x, height, z, 0.61, 0.56, 0.59);
      for (let k = 0; k < 5; k++) {
        const a = (k * tau) / 5;
        part(
          canopy,
          pick([0x3c812b, 0x69a42f, 0x558c1f]),
          x + Math.cos(a) * 0.32,
          height + random() * 0.29,
          z + Math.sin(a) * 0.32,
          0.38,
          0.4,
          0.38,
          0,
          a,
        );
        part(
          bud,
          0xff9b23,
          x + Math.cos(a) * 0.64,
          height + random() * 0.3,
          z + Math.sin(a) * 0.64,
          0.104,
          0.106,
          0.106,
        );
      }
    }
  // Render repeated details in a small number of instanced draws.
  const crops = [];
  for (const [geometry, instances] of batches) {
    const material = new T.MeshLambertMaterial({ flatShading: true });
    const mesh = new T.InstancedMesh(geometry, material, instances.length);
    instances.forEach(({ matrix, color }, index) => {
      mesh.setMatrixAt(index, matrix);
      mesh.setColorAt(index, color);
    });
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    scene.add(mesh);
    if (foliage.has(geometry)) crops.push({ mesh, instances });
  }
  return { rotor, crops };
}

function scout(scene) {
  const drone = new T.Group();
  const blades = [];
  scene.add(drone);
  const cube = new T.BoxGeometry();
  const disk = new T.CylinderGeometry(1, 1, 1, 20);
  const white = new T.MeshStandardMaterial({ color: 0xf7faf4 });
  const dark = new T.MeshStandardMaterial({ color: 0x1e2d35 });
  const signal = new T.MeshBasicMaterial({ color: 0xc3ff65 });
  function piece(geometry, material, x, y, z, w, h, d) {
    const part = new T.Mesh(geometry, material);
    part.position.set(x, y, z);
    part.scale.set(w, h, d);
    drone.add(part);
    return part;
  }
  piece(cube, dark, 0, 0, 0, 0.67, 0.2, 0.53);
  piece(cube, white, 0, 0.1, 0, 0.74, 0.16, 0.51);
  piece(cube, signal, 0, 0.19, 0, 0.22, 0.03, 0.36);
  piece(cube, dark, 0, -0.16, 0.21, 0.26, 0.21, 0.18);
  piece(disk, signal, 0, -0.15, 0.31, 0.057, 0.04, 0.057).rotation.x = Math.PI / 2;
  for (const side of [-1, 1])
    for (const end of [-1, 1]) {
      const arm = piece(cube, white, side * 0.38, 0, end * 0.29, 0.91, 0.1, 0.12);
      arm.rotation.y = -side * end * 0.65;
      piece(disk, dark, side * 0.72, 0.06, end * 0.55, 0.11, 0.22, 0.11);
      blades.push(piece(cube, dark, side * 0.72, 0.2, end * 0.55, 0.86, 0.035, 0.095));
      piece(disk, white, side * 0.72, 0.23, end * 0.55, 0.063, 0.05, 0.063);
    }
  const beam = new T.Mesh(
    new T.CylinderGeometry(0.08, 0.82, 1, 28, 1, true),
    new T.MeshBasicMaterial({
      color: 0xc6ff99,
      transparent: true,
      opacity: 0.22,
      depthWrite: false,
      side: T.DoubleSide,
    }),
  );
  const footprint = new T.Mesh(
    new T.RingGeometry(0.77, 0.81, 40),
    new T.MeshBasicMaterial({ color: 0xe1ff91, side: T.DoubleSide }),
  );
  footprint.rotation.x = -Math.PI / 2;
  scene.add(beam, footprint);
  return (pos, time, running, altitude) => {
    drone.position.set(pos.x, pos.h, pos.z);
    blades.forEach((blade, i) => (blade.rotation.y = (i % 2 ? -1 : 1) * time * 27));
    beam.visible = footprint.visible = running && pos.h > altitude;
    beam.position.set(pos.x, (pos.h + altitude) / 2, pos.z);
    beam.scale.y = Math.max(0.01, pos.h - altitude);
    footprint.position.set(pos.x, altitude, pos.z);
  };
}

export function createField(canvas, observations) {
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6));
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-10, 10, 8, -8, 0.1, 110);
  const sky = new T.HemisphereLight(0xfffce9, 0xb9c6d2, 1.67);
  const sun = new T.DirectionalLight(0xffedd2, 2.02);
  sun.position.set(-7, 15, 7);
  sun.castShadow = true;
  Object.assign(sun.shadow.camera, { left: -11, right: 11, top: 11, bottom: -11, near: 1, far: 43 });
  sun.shadow.mapSize.set(1024, 1024);
  sun.shadow.normalBias = 0.025;
  sun.shadow.bias = -0.00015;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;
  const shadow = new T.Mesh(new T.PlaneGeometry(30, 30), new T.ShadowMaterial({ opacity: 0.15 }));
  shadow.position.y = -1.03;
  shadow.rotation.x = -Math.PI / 2;
  shadow.receiveShadow = true;
  const landscape = new T.Scene();
  landscape.add(shadow, sun, sky);
  const { rotor, crops } = garden(landscape);
  const movingSun = sun.clone();
  movingSun.castShadow = false;
  scene.add(rotor.parent, movingSun, sky.clone());

  // Cache static color and depth together. The turning sails and drone can
  // pass behind trees without redrawing every plant on every frame.
  const terrain = new T.WebGLRenderTarget(1, 1, {
    samples: 4,
    depthTexture: new T.DepthTexture(1, 1),
    colorSpace: T.SRGBColorSpace,
  });
  const background = new T.Mesh(new T.PlaneGeometry(2, 2), new T.ShaderMaterial({
    uniforms: { image: { value: terrain.texture }, depth: { value: terrain.depthTexture } },
    vertexShader: `
      varying vec2 texCoords;
      void main() {
        texCoords = uv;
        gl_Position = vec4(position.xy, 0.0, 1.0);
      }`,
    fragmentShader: `
      varying vec2 texCoords;
      uniform sampler2D image;
      uniform sampler2D depth;
      void main() {
        gl_FragDepth = texture2D(depth, texCoords).r;
        gl_FragColor = texture2D(image, texCoords);
        #include <colorspace_fragment>
      }`,
  }));
  background.frustumCulled = false;
  background.renderOrder = -1;
  scene.add(background);
  let landscapeChanged = true;
  let previousFrame = '';
  canvas.addEventListener('webglcontextrestored', () => {
    landscapeChanged = true;
    renderer.shadowMap.needsUpdate = true;
  });
  const moveScout = scout(scene);
  const photos = new Map(),
    ray = new T.Raycaster();
  const plane = new T.Plane(new T.Vector3(0, 1, 0), -0.15);
  const tileGeometry = new T.PlaneGeometry(1.55, 1.55);
  function syncPhotos(items) {
    for (const [photo, mesh] of photos)
      if (!items.includes(photo)) {
        scene.remove(mesh);
        mesh.material.map.dispose();
        mesh.material.dispose();
        photos.delete(photo);
      }
    for (const photo of items) {
      let mesh = photos.get(photo);
      if (!mesh) {
        const texture = new T.Texture(photo.image);
        texture.colorSpace = T.SRGBColorSpace;
        texture.needsUpdate = true;
        mesh = new T.Mesh(tileGeometry, new T.MeshBasicMaterial({ map: texture }));
        mesh.rotation.x = -Math.PI / 2;
        scene.add(mesh);
        photos.set(photo, mesh);
      }
      mesh.position.set(photo.x, 2.18, photo.z);
    }
  }
  let lastLayer, lastMode;
  function changeLayer(layer, photoMode) {
    for (const { mesh, instances } of crops) {
      mesh.material.wireframe = layer === 'wire';
      instances.forEach(({ color, x, z }, i) => {
        if (layer !== 'health' || photoMode) mesh.setColorAt(i, color);
        else {
          const suspect = observations.some((point) => Math.hypot(point.x - x, point.z - z) < 1.25);
          mesh.setColorAt(i, new T.Color(suspect ? 0xff7427 : 0x43b972));
        }
      });
      mesh.instanceColor.needsUpdate = true;
    }
    renderer.shadowMap.needsUpdate = true;
    landscapeChanged = true;
    lastLayer = layer;
    lastMode = photoMode;
  }
  const route = new T.Line(
    new T.BufferGeometry(),
    new T.LineDashedMaterial({
      color: 0xdffd86,
      dashSize: 0.3,
      gapSize: 0.18,
    }),
  );
  scene.add(route);
  let routeKey = '',
    width = 1,
    height = 1;
  const projection = new T.Vector3();
  return {
    resize(w, h) {
      width = w;
      height = h;
      renderer.setSize(w, h, false);
      terrain.setSize(canvas.width, canvas.height);
    },
    camera(angle, tilt, zoom) {
      landscapeChanged = true;
      const pitch = tilt * 1.42,
        yaw = 0.68 + angle;
      const span = Math.max((20.9 * height) / width, 18.9 * Math.sin(pitch) + 4.15) / zoom;
      camera.top = span / 2;
      camera.bottom = -span / 2;
      camera.left = (-span * width) / height / 2;
      camera.right = -camera.left;
      camera.updateProjectionMatrix();
      camera.position.set(
        38 * Math.cos(pitch) * Math.sin(yaw),
        0.64 + 38 * Math.sin(pitch),
        38 * Math.cos(pitch) * Math.cos(yaw),
      );
      camera.lookAt(0, 0.64, 0);
      camera.updateMatrixWorld();
    },
    project(x, z, h) {
      projection.set(x, h, z).project(camera);
      return { x: ((projection.x + 1) * width) / 2, y: ((1 - projection.y) * height) / 2 };
    },
    ground(event) {
      const r = canvas.getBoundingClientRect();
      ray.setFromCamera(
        new T.Vector2(
          (2 * (event.clientX - r.left)) / r.width - 1,
          1 - (2 * (event.clientY - r.top)) / r.height,
        ),
        camera,
      );
      return ray.ray.intersectPlane(plane, new T.Vector3());
    },
    draw(pos, items, layer, time, manual, running) {
      const photoMode = items.length > 0;
      if (layer !== lastLayer || lastMode !== photoMode) changeLayer(layer, photoMode);
      const key = items.map((p) => [p.id, p.x, p.z].join(',')).join('|');
      const frame = [key, pos.x, pos.z, pos.h, time, manual, running].join(':');
      if (!landscapeChanged && frame === previousFrame) return;
      previousFrame = frame;
      if (landscapeChanged) {
        renderer.setRenderTarget(terrain);
        renderer.render(landscape, camera);
        renderer.setRenderTarget(null);
        landscapeChanged = false;
      }
      if (key !== routeKey) {
        routeKey = key;
        syncPhotos(items);
        route.geometry.dispose();
        route.geometry = new T.BufferGeometry().setFromPoints(
          [home, ...items, home].map((p) => new T.Vector3(p.x, 2.21, p.z)),
        );
        route.computeLineDistances();
      }
      route.visible = photoMode && !manual && running;
      rotor.rotation.z = 0.43 - time * 0.42;
      const surface = photoMode ? 2.23 : pos.x > 0 && pos.z < 0 ? 1.91 : 0.96;
      moveScout(pos, time, running, surface);
      renderer.render(scene, camera);
    },
  };
}

/* Studio Bioskop 3D (Three.js r128) + Pemutar HLS Adaptif (hls.js) + Watermark ID Penonton
 * Dapat berjalan tertanam di panel kanan Layar Pilih Kursi (#/seats) maupun layar penuh (#/pov). */
(function () {
  const $ = (id) => document.getElementById(id);
  const ROWS = ["J", "H", "G", "F", "E", "D", "C", "B", "A"];
  const DEFAULT_SOLD = ["B9", "B10", "C10", "C11", "C12"];
  const PX = 0.8, PZ = 1.1, RISE = 0.3, SZ = 0.2, CURVE = 40;
  const BROWN = 0x8a5d17, GREY = 0x475569, AMBER = 0xd4fb38, BLUE = 0x2563eb;
  const FORMATS = { scope: 2.39, flat: 1.85 };
  let SW = 15, SH = 6.3, SY = 4.6, fmt = "scope";

  const stage = $("stage"), canvas = $("c");
  if (!stage || !canvas) return;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  } catch (e) {
    if ($("pov-verdict-desc")) $("pov-verdict-desc").textContent = "Browser tidak mendukung WebGL. Coba browser lain.";
    return;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0a0b0e);
  const camera = new THREE.PerspectiveCamera(70, 1, 0.1, 100);
  const amb = new THREE.AmbientLight(0xffffff, 0.6); scene.add(amb);
  const pl = new THREE.PointLight(0xffffff, 0.9, 40); pl.position.set(0, 8, 8); scene.add(pl);
  const sl = new THREE.PointLight(0xaec4ff, 0, 40); scene.add(sl);
  const lam = (c) => new THREE.MeshLambertMaterial({ color: c });
  const bas = (c) => new THREE.MeshBasicMaterial({ color: c });
  const add = (g, m, x, y, z) => { const o = new THREE.Mesh(g, m); o.position.set(x, y, z); scene.add(o); return o; };
  const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);

  /* Ruangan, panggung, dinding kayu bersirip, garis LED */
  add(box(18, 9, 22), new THREE.MeshLambertMaterial({ color: 0x18171c, side: THREE.BackSide }), 0, 4.5, 10.5);
  add(box(17.6, 0.25, 2.4), lam(0x141418), 0, 0.125, 1.4);
  const wood = lam(0x8a6035), warm = bas(0xffe2b0);
  const slatM = new THREE.InstancedMesh(box(0.14, 1, 0.1), wood, 200), dm = new THREE.Object3D();
  let sn = 0;
  const put = (x, y, z, ry, h, k) => {
    dm.position.set(x, y, z); dm.rotation.set(0, ry, 0); dm.scale.set(1, h, k);
    dm.updateMatrix(); slatM.setMatrixAt(sn++, dm.matrix);
  };
  for (let z = 2.1, i = 0; z < 21.2; z += 0.34, i++) {
    put(8.9, 3.3, z, Math.PI / 2, 4.6, i % 2 ? 1.6 : 1);
    put(-8.9, 3.3, z, Math.PI / 2, 4.6, i % 2 ? 1.6 : 1);
  }
  for (let x = -8.8, j = 0; x <= 8.8; x += 0.34, j++) put(x, 4.2, -0.35, 0, 8.4, j % 2 ? 1.6 : 1);
  slatM.count = sn; scene.add(slatM);

  const hc = document.createElement("canvas"); hc.width = hc.height = 64;
  const hx = hc.getContext("2d"), hg = hx.createRadialGradient(32, 32, 2, 32, 32, 32);
  hg.addColorStop(0, "rgba(255,255,255,1)"); hg.addColorStop(1, "rgba(255,255,255,0)");
  hx.fillStyle = hg; hx.fillRect(0, 0, 64, 64);
  const halo = new THREE.MeshBasicMaterial({
    map: new THREE.CanvasTexture(hc), color: 0xffc27a, transparent: true, opacity: 0.7,
    blending: THREE.AdditiveBlending, depthWrite: false,
  });
  [-1, 1].forEach((s) => {
    for (let k = 0; k < 14; k++) {
      const z0 = 2 + k * 1.4, z1 = z0 + 1.4, y0 = 6.2 + (k % 2 ? 0.3 : -0.3), y1 = 6.2 + (k % 2 ? -0.3 : 0.3);
      const seg = add(box(0.04, 0.04, Math.hypot(z1 - z0, y1 - y0)), warm, s * 8.93, (y0 + y1) / 2, (z0 + z1) / 2);
      seg.rotation.x = -Math.atan2(y1 - y0, z1 - z0);
    }
    add(box(0.04, 0.04, 18.5), bas(0xffb02e), s * 8.88, 0.55, 11.8);
    add(box(0.1, 0.05, 21), warm, s * 8.2, 8.92, 10.5);
    add(box(0.05, 0.25, 0.7), bas(0x2ee66b), s * 8.95, 7.4, 1.2);
    [5.2, 9.2, 13.2, 17.2].forEach((z) => {
      const h = add(new THREE.PlaneGeometry(1.8, 3.2), halo, s * 8.76, 3.3, z); h.rotation.y = -s * Math.PI / 2;
      add(new THREE.CylinderGeometry(0.17, 0.17, 0.05, 24), warm, s * 8.78, 3.3, z).rotation.z = Math.PI / 2;
    });
    [4, 10, 16].forEach((z) => add(box(0.4, 0.6, 0.5), lam(0x0d0d10), s * 8.65, 5.0, z));
  });

  /* Model kursi bioskop gabungan */
  function rshape(w, h, r) {
    const s = new THREE.Shape(), x = -w / 2, y = -h / 2;
    s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r);
    s.lineTo(x + w, y + h - r); s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    s.lineTo(x + r, y + h); s.quadraticCurveTo(x, y + h, x, y + h - r);
    s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
    return s;
  }
  function rbox(w, h, d, r, b) {
    const g = new THREE.ExtrudeGeometry(rshape(w - 2 * b, h - 2 * b, r), {
      depth: d - 2 * b, bevelEnabled: true, bevelThickness: b, bevelSize: b, bevelSegments: 1, curveSegments: 3,
    });
    g.center(); return g;
  }
  function mx(x, y, z, rx) { return new THREE.Matrix4().makeRotationX(rx || 0).setPosition(x, y, z); }

  const stc = document.createElement("canvas"); stc.width = stc.height = 64;
  const sxx = stc.getContext("2d"); sxx.fillStyle = "#fff"; sxx.fillRect(0, 0, 64, 64);
  sxx.strokeStyle = "rgba(0,0,0,.5)"; sxx.lineWidth = 2;
  sxx.beginPath(); sxx.moveTo(32, 0); sxx.lineTo(64, 32); sxx.lineTo(32, 64); sxx.lineTo(0, 32); sxx.closePath(); sxx.stroke();
  sxx.fillStyle = "rgba(0,0,0,.6)"; sxx.beginPath(); sxx.arc(32, 32, 3, 0, 7); sxx.fill();
  const stitchTex = new THREE.CanvasTexture(stc);
  stitchTex.wrapS = stitchTex.wrapT = THREE.RepeatWrapping; stitchTex.anisotropy = 4;

  function mergeG(parts) {
    const ps = [], ns = [], ts = [], ss = []; let L = 0;
    parts.forEach((pt) => {
      const g = pt[0].index ? pt[0].toNonIndexed() : pt[0].clone();
      g.applyMatrix4(pt[1]);
      ps.push(g.attributes.position.array); ns.push(g.attributes.normal.array);
      ts.push(pt[2] === undefined ? 1 : pt[2]); ss.push(!!pt[3]);
      L += ps[ps.length - 1].length;
    });
    const P = new Float32Array(L), N = new Float32Array(L), C = new Float32Array(L), U = new Float32Array(L / 3 * 2);
    let o = 0, u = 0;
    ps.forEach((a, i) => {
      P.set(a, o); N.set(ns[i], o);
      for (let j = 0; j < a.length; j += 3) {
        C[o + j] = C[o + j + 1] = C[o + j + 2] = ts[i];
        const nx = Math.abs(ns[i][j]), ny = Math.abs(ns[i][j + 1]), nz = Math.abs(ns[i][j + 2]);
        const x = a[j], y = a[j + 1], z = a[j + 2];
        let uu = 0.5, vv = 0.25;
        if (ss[i]) {
          if (nx >= ny && nx >= nz) { uu = z / 0.1; vv = y / 0.1; }
          else if (ny >= nz) { uu = x / 0.1; vv = z / 0.1; }
          else { uu = x / 0.1; vv = y / 0.1; }
        }
        U[u++] = uu; U[u++] = vv;
      }
      o += a.length;
    });
    const out = new THREE.BufferGeometry();
    out.setAttribute("position", new THREE.BufferAttribute(P, 3));
    out.setAttribute("normal", new THREE.BufferAttribute(N, 3));
    out.setAttribute("color", new THREE.BufferAttribute(C, 3));
    out.setAttribute("uv", new THREE.BufferAttribute(U, 2));
    return out;
  }

  function seatG(left) {
    const P = [
      [box(0.3, 0.02, 0.3), mx(0, 0.01, 0.12), 0.15],
      [box(0.14, 0.3, 0.16), mx(0, 0.15, 0.1), 0.2],
      [rbox(0.62, 0.14, 0.54, 0.05, 0.025), mx(0, 0.37, -0.02), 0.95, true],
      [rbox(0.66, 0.8, 0.13, 0.12, 0.03), mx(0, 0.87, 0.29, 0.16), 0.9, true],
      [rbox(0.38, 0.2, 0.14, 0.07, 0.03), mx(0, 1.17, 0.24, 0.16), 1, true],
    ];
    (left ? [-0.4, 0.4] : [0.4]).forEach((ax) => {
      P.push([rbox(0.1, 0.07, 0.54, 0.03, 0.015), mx(ax, 0.57, 0.02), 0.7]);
      P.push([box(0.06, 0.22, 0.1), mx(ax, 0.45, 0.2), 0.25]);
      P.push([new THREE.CylinderGeometry(0.034, 0.034, 0.012, 14), mx(ax, 0.606, -0.1), 0.06]);
    });
    return mergeG(P);
  }

  const SEATG = seatG(false), SEATGL = seatG(true);
  const stepMat = lam(0x3a1f26), seatMeshes = [], seats = {};
  ROWS.forEach((rn, r) => {
    const top = RISE * (r + 1), z = 5.2 + r * PZ;
    add(box(17.8, top, PZ), stepMat, 0, top / 2, z);
    add(box(17.6, 0.02, 0.05), bas(0xffb02e), 0, top + 0.012, z - PZ / 2 + 0.08);
    const rg = rn === "A" ? [1, 18] : [3, 17];
    for (let c = rg[0]; c <= rg[1]; c++) {
      const id = rn + c, x = (c - 9.5) * PX, sold = DEFAULT_SOLD.indexOf(id) >= 0;
      const mat = new THREE.MeshLambertMaterial({ color: sold ? GREY : BROWN, map: stitchTex, vertexColors: true });
      const sm = add(c === rg[0] ? SEATGL : SEATG, mat, x, top, z);
      sm.userData.id = id;
      seatMeshes.push(sm);
      seats[id] = { id, row: rn, col: c, x, top, z, sold, status: sold ? "blocked" : "available", mat, mesh: sm, left: c === rg[0] };
    }
  });

  /* Pelat nomor kuningan & LED kursi */
  const ids = Object.keys(seats), ac = document.createElement("canvas"); ac.width = 1024; ac.height = 512;
  const actx = ac.getContext("2d"); actx.textAlign = "center"; actx.textBaseline = "middle"; actx.font = "bold 20px system-ui,sans-serif";
  ids.forEach((id, i) => {
    const cx = (i % 16) * 64, cy = Math.floor(i / 16) * 32;
    actx.fillStyle = "#c9a24a"; actx.fillRect(cx + 2, cy + 2, 60, 28);
    actx.fillStyle = "#2a1b05"; actx.fillText(id, cx + 32, cy + 17);
  });
  const PW = 0.2, PH = 0.1, TH = 0.16;
  const pp = new Float32Array(ids.length * 12), pu = new Float32Array(ids.length * 8), pix = new Uint16Array(ids.length * 6);
  ids.forEach((id, i) => {
    const s = seats[id], cy0 = s.top + 0.97, cz0 = s.z + 0.38, c = Math.cos(TH), sn2 = Math.sin(TH);
    [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach((q, k) => {
      const dy = q[1] * PH / 2;
      pp.set([s.x + q[0] * PW / 2, cy0 + dy * c, cz0 + dy * sn2], i * 12 + k * 3);
    });
    const u0 = (i % 16) / 16, vt = 1 - Math.floor(i / 16) / 16;
    pu.set([u0, vt - 1 / 16, u0 + 1 / 16, vt - 1 / 16, u0 + 1 / 16, vt, u0, vt], i * 8);
    pix.set([i * 4, i * 4 + 1, i * 4 + 2, i * 4, i * 4 + 2, i * 4 + 3], i * 6);
  });
  const pg = new THREE.BufferGeometry();
  pg.setAttribute("position", new THREE.BufferAttribute(pp, 3));
  pg.setAttribute("uv", new THREE.BufferAttribute(pu, 2));
  pg.setIndex(new THREE.BufferAttribute(pix, 1));
  const plateMat = new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(ac), side: THREE.DoubleSide });
  scene.add(new THREE.Mesh(pg, plateMat));

  const RING = new THREE.RingGeometry(0.036, 0.046, 14); RING.rotateX(-Math.PI / 2);
  const ledParts = [];
  ids.forEach((id) => {
    const s = seats[id];
    ledParts.push([box(0.5, 0.015, 0.015), mx(s.x, s.top + 0.29, s.z - 0.28)]);
    ledParts.push([RING, mx(s.x + 0.4, s.top + 0.614, s.z - 0.1)]);
    if (s.left) ledParts.push([RING, mx(s.x - 0.4, s.top + 0.614, s.z - 0.1)]);
  });
  scene.add(new THREE.Mesh(mergeG(ledParts), bas(0xb86a1f)));

  /* Layar melengkung */
  const tc = document.createElement("canvas"), tctx = tc.getContext("2d");
  const lo = document.createElement("canvas"), lctx = lo.getContext("2d");
  tc.width = 960; tc.height = 402;
  let tex = new THREE.CanvasTexture(tc);
  const screenMat = new THREE.MeshBasicMaterial({ map: tex });
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), screenMat); scene.add(screen);
  const frameM = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), bas(0x040405)); scene.add(frameM);
  const led = [0, 1, 2, 3].map(() => { const m = new THREE.Mesh(box(1, 1, 1), bas(0xa8c0ff)); scene.add(m); return m; });

  function curved(w, h) {
    const g = new THREE.PlaneGeometry(w, h, 48, 1), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) p.setZ(i, p.getX(i) * p.getX(i) / (2 * CURVE));
    return g;
  }
  function buildScreen() {
    const ar = FORMATS[fmt]; SW = Math.min(15, 6.4 * ar); SH = SW / ar; SY = 1.5 + SH / 2;
    tc.height = Math.round(960 / ar);
    tex.dispose(); tex = new THREE.CanvasTexture(tc); screenMat.map = tex; screenMat.needsUpdate = true;
    screen.geometry.dispose(); screen.geometry = curved(SW, SH); screen.position.set(0, SY, SZ);
    frameM.geometry.dispose(); frameM.geometry = curved(SW + 0.6, SH + 0.6); frameM.position.set(0, SY, SZ - 0.05);
    const hw = SW / 2 + 0.42, hh = SH / 2 + 0.42, lz = SZ - 0.03, sz = lz + hw * hw / (2 * CURVE);
    led[0].geometry.dispose(); led[0].geometry = curved(SW + 0.84, 0.07); led[0].position.set(0, SY + hh, lz);
    led[1].geometry.dispose(); led[1].geometry = curved(SW + 0.84, 0.07); led[1].position.set(0, SY - hh, lz);
    led[2].scale.set(0.07, SH + 0.84, 0.05); led[2].position.set(-hw, SY, sz);
    led[3].scale.set(0.07, SH + 0.84, 0.05); led[3].position.set(hw, SY, sz);
    sl.position.set(0, SY, 4);
  }

  /* Pemutar HLS AES-128 & Watermark */
  let video = null, hls = null, hlsOn = false, session = null, currentShowtimeId = null;
  let SID = Math.random().toString(16).slice(2, 6).toUpperCase();
  const QUAL = { tinggi: { f: 1, l: "Tinggi", mb: "1,5" }, sedang: { f: 0.5, l: "Sedang", mb: "0,8" }, rendah: { f: 0.25, l: "Rendah", mb: "0,4" } };
  let qual = "sedang";

  function demo(t, W, H) {
    const h = (t / 40) % 360, g = tctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, "hsl(" + h + ",60%,32%)"); g.addColorStop(1, "hsl(" + ((h + 80) % 360) + ",60%,16%)");
    tctx.fillStyle = g; tctx.fillRect(0, 0, W, H);
    tctx.fillStyle = "rgba(255,255,255,.85)";
    tctx.beginPath(); tctx.arc(W / 2 + Math.sin(t / 700) * W * 0.3, H * 0.55 + Math.cos(t / 900) * H * 0.18, H * 0.09, 0, 7); tctx.fill();
    tctx.textAlign = "center"; tctx.font = "bold " + Math.round(H * 0.1) + "px system-ui,sans-serif";
    tctx.fillText("Trailer film (HLS terenkripsi)", W / 2, H * 0.24);
    tctx.font = Math.round(H * 0.05) + "px system-ui,sans-serif";
    tctx.fillText("Memuat segmen video...", W / 2, H * 0.88);
    tctx.fillStyle = "rgba(255,255,255,.6)"; tctx.fillRect(0, H - 8, W * ((t / 12000) % 1), 8);
  }
  function drawScreen(t) {
    const W = 960, H = tc.height;
    if (video && video.readyState >= 2) {
      tctx.fillStyle = "#000"; tctx.fillRect(0, 0, W, H);
      const s = Math.min(W / video.videoWidth, H / video.videoHeight), w = video.videoWidth * s, h = video.videoHeight * s;
      tctx.drawImage(video, (W - w) / 2, (H - h) / 2, w, h);
    } else demo(t, W, H);
    const f = hlsOn ? 1 : QUAL[qual].f;
    if (f < 1) {
      const lw = Math.round(W * f), lh = Math.round(H * f);
      if (lo.width !== lw || lo.height !== lh) { lo.width = lw; lo.height = lh; }
      lctx.drawImage(tc, 0, 0, lw, lh);
      tctx.imageSmoothingEnabled = false; tctx.drawImage(lo, 0, 0, lw, lh, 0, 0, W, H); tctx.imageSmoothingEnabled = true;
    }
    if ($("wm") && $("wm").checked) {
      tctx.save(); tctx.globalAlpha = 0.22; tctx.fillStyle = "#fff"; tctx.textAlign = "left";
      tctx.font = Math.round(H * 0.045) + "px system-ui,sans-serif";
      const x = (t / 30) % (W + 260) - 260;
      tctx.fillText("ID " + SID, x, H * 0.3); tctx.fillText("ID " + SID, W - 260 - x % (W + 260) + 260, H * 0.75);
      tctx.restore();
    }
    tex.needsUpdate = true;
  }

  function autoQ() {
    const c = navigator.connection; if (!c) return "sedang";
    if (c.effectiveType === "4g" && (c.downlink || 10) >= 5) return "tinggi";
    return (c.effectiveType === "4g" || c.effectiveType === "3g") ? "sedang" : "rendah";
  }
  function applyQual() {
    const qEl = $("qual");
    const v = qEl ? qEl.value : "auto";
    qual = v === "auto" ? autoQ() : v;
    if (hls && hlsOn) { hls.currentLevel = v === "auto" ? -1 : ({ rendah: 0, sedang: 1, tinggi: 2 })[v]; qHls(); return; }
    if ($("qline")) {
      $("qline").textContent = "Simulasi streaming: kualitas " + QUAL[qual].l + ", perkiraan " + QUAL[qual].mb + " Mbps" + (v === "auto" ? " (otomatis)" : "") + ".";
    }
  }
  if ($("qual")) $("qual").addEventListener("change", applyQual);
  if (navigator.connection) navigator.connection.addEventListener("change", applyQual);
  if ($("file")) {
    $("file").addEventListener("change", (e) => {
      const f = e.target.files && e.target.files[0]; if (!f) return;
      try {
        if (hls) { hls.destroy(); hls = null; hlsOn = false; } if (video) { video.pause(); URL.revokeObjectURL(video.src); }
        video = document.createElement("video"); video.src = URL.createObjectURL(f);
        video.muted = true; video.loop = true; video.playsInline = true; video.play().catch(() => {});
      } catch (err) { if ($("pov-verdict-desc")) $("pov-verdict-desc").textContent = "Video gagal dimuat: " + err.message; }
    });
  }

  function qHls() {
    if (!hls || !$("qline")) return;
    const L = hls.levels[hls.currentLevel >= 0 ? hls.currentLevel : hls.loadLevel] || null;
    $("qline").textContent = "HLS terenkripsi AES-128 · sesi " + (session ? session.viewer_id : "-") +
      (L ? " · kualitas " + (L.name || (L.height ? L.height + "p" : "?")) + " (" + Math.round(L.bitrate / 1000) + " kbps)" : "") +
      ($("qual") && $("qual").value === "auto" ? " · adaptif" : " · manual");
  }
  async function startSession(id) {
    if (session && session.seat === id && session.showtime_id === currentShowtimeId && hlsOn) return;
    try {
      const payload = { seat: id };
      if (currentShowtimeId) payload.showtime_id = currentShowtimeId;
      const r = await fetch("/api/session", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (r.status === 429) throw new Error("terlalu banyak permintaan");
      if (!r.ok) throw new Error("HTTP " + r.status);
      session = await r.json();
      session.showtime_id = currentShowtimeId;
      SID = session.viewer_id;
      attachHls(session.master_url);
    } catch (e) {
      hlsOn = false;
      if ($("qline")) $("qline").textContent = "Server HLS tidak tersedia (" + e.message + "), memakai trailer demo.";
    }
  }
  function attachHls(url) {
    if (hls) { hls.destroy(); hls = null; }
    if (video) { try { video.pause(); } catch (e) {} }
    video = document.createElement("video"); video.muted = true; video.loop = true; video.playsInline = true;
    video.setAttribute("playsinline", "");
    video.setAttribute("webkit-playsinline", "");
    if (window.Hls && Hls.isSupported()) {
      hls = new Hls({ maxBufferLength: 10 });
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        hlsOn = true;
        applyQual();
        if (video.currentTime < 3) { try { video.currentTime = 3; } catch (_) {} }
        video.play().catch(() => {});
      });
      hls.on(Hls.Events.LEVEL_SWITCHED, qHls);
      hls.on(Hls.Events.ERROR, (ev, d) => { if (d.fatal) { hlsOn = false; if ($("qline")) $("qline").textContent = "HLS gagal (" + d.details + "), memakai trailer demo."; } });
      hls.loadSource(url); hls.attachMedia(video);
    } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
      // Safari iOS mendukung HLS AES-128 secara bawaan tanpa hls.js
      video.src = url;
      video.addEventListener("loadedmetadata", () => {
        hlsOn = true;
        if ($("qline")) $("qline").textContent = "HLS terenkripsi AES-128 (pemutar bawaan iOS/Safari) · sesi " + (session ? session.viewer_id : "-");
        video.play().catch(() => {});
      });
    } else {
      if ($("qline")) $("qline").textContent = "Browser tidak mendukung HLS, memakai trailer demo.";
    }
  }

  let film = false;
  function setFilm(on) {
    film = on; amb.intensity = on ? 0.14 : 0.6; pl.intensity = on ? 0.1 : 0.9;
    sl.intensity = on ? 1.1 : 0; halo.opacity = on ? 0.25 : 0.7;
    plateMat.color.setScalar(on ? 0.4 : 1);
    if ($("btn-film-mode")) $("btn-film-mode").classList.toggle("on", on);
    if ($("film")) $("film").classList.toggle("on", on);
  }
  if ($("btn-film-mode")) $("btn-film-mode").addEventListener("click", () => setFilm(!film));
  if ($("film")) $("film").addEventListener("click", () => setFilm(!film));

  /* Kamera & Geometri Sudut Pandang */
  let yaw = 0, pitch = 0;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  let tw = null, ready = false;
  const wrapA = (a) => Math.atan2(Math.sin(a), Math.cos(a));
  function moveTo(p, yT, pT, fT) {
    if (!ready) { camera.position.set(p[0], p[1], p[2]); yaw = yT; pitch = pT; camera.fov = fT; camera.updateProjectionMatrix(); return; }
    tw = {
      t: performance.now(), d: matchMedia("(prefers-reduced-motion: reduce)").matches ? 1 : 850,
      p0: camera.position.clone(), p1: new THREE.Vector3(p[0], p[1], p[2]),
      y0: yaw, y1: yaw + wrapA(yT - yaw), pt0: pitch, pt1: pT, f0: camera.fov, f1: fT,
    };
  }
  function lookFrom(p, t, f) {
    const dx = t[0] - p[0], dy = t[1] - p[1], dz = t[2] - p[2];
    moveTo(p, Math.atan2(-dx, -dz), Math.atan2(dy, Math.hypot(dx, dz)), f || camera.fov);
  }
  let selected = null;
  function geom(s) {
    const dz = s.z - SZ, ey = s.top + 1.15, a = [-SW / 2 - s.x, -dz], b = [SW / 2 - s.x, -dz];
    const ang = Math.acos((a[0] * b[0] + a[1] * b[1]) / (Math.hypot(a[0], a[1]) * Math.hypot(b[0], b[1]))) * 180 / Math.PI;
    return { ang, d: Math.hypot(s.x, ey - SY, dz), ey, dz };
  }
  function positionLabel(s, m) {
    const rowGroup = ["J", "H", "G"].includes(s.row) ? "Depan" : (["F", "E", "D"].includes(s.row) ? "Tengah" : "Belakang");
    const sideGroup = s.x < -1.5 ? "sisi kiri" : (s.x > 1.5 ? "sisi kanan" : "tengah");
    if (rowGroup === "Tengah" && sideGroup === "tengah") return `${s.id} · Posisi tengah`;
    return `${s.id} · ${rowGroup} ${sideGroup}`;
  }

  function overview() {
    selected = null; lookFrom([0, 7.6, 21], [0, 2.4, 7], 75);
    if ($("pov-badge")) $("pov-badge").textContent = "POV · STUDIO";
    if ($("seatName")) $("seatName").textContent = "Pilih kursi";
    if ($("metrics")) $("metrics").textContent = "Ketuk kursi di denah atau langsung di studio.";
    if ($("verdict")) $("verdict").textContent = "";
    if ($("warn")) $("warn").textContent = "";
    if ($("mfill")) $("mfill").style.width = "0";
    refreshSeatColors();
  }

  function pick(id, opts) {
    const s = seats[id]; if (!s || s.sold) return;
    selected = id;
    if (window.SeatAPI) SeatAPI.saveState({ active_seat: id });
    if (!(opts && opts.skipSavePicked) && window.SeatsView && window.SeatsView.syncFrom3D) {
      window.SeatsView.syncFrom3D(id);
    }
    const m = geom(s);
    startSession(id);
    moveTo([s.x, m.ey, s.z], 0, clamp(Math.atan2(SY - m.ey, m.dz) * 0.7, 0, 0.5), 70);

    const posTitle = positionLabel(s, m);
    const verdictMain = m.ang > 70
      ? "Layar terasa dekat dan memenuhi hampir seluruh pandangan."
      : m.ang < 35
      ? "Layar terlihat lebih jauh dengan sudut pandang yang tenang."
      : "Sudut seimbang, nyaman untuk menikmati layar.";
    const lat = Math.atan2(Math.abs(s.x), m.dz) * 180 / Math.PI;
    const nearSp = Math.abs(s.x) > 5 && [4, 10, 16].some((z) => Math.abs(z - s.z) < 1.2);
    const w = [];
    if (lat > 28) w.push(`Sudut dari tengah sekitar ${lat.toFixed(0)}°.`);
    if (nearSp) w.push("Dekat speaker samping.");

    // Perbarui panel embed di #/seats
    if ($("pov-badge")) $("pov-badge").textContent = "POV · KURSI " + id;
    if ($("pov-verdict-title")) $("pov-verdict-title").textContent = posTitle;
    if ($("pov-verdict-desc")) {
      $("pov-verdict-desc").textContent = `${verdictMain} (Jarak ${m.d.toFixed(1)} m · Sudut layar ${m.ang.toFixed(0)}°${w.length ? " · " + w.join(" ") : ""})`;
    }

    // Perbarui HUD layar penuh (#/pov)
    if ($("seatName")) $("seatName").textContent = posTitle;
    if ($("metrics")) $("metrics").textContent = `Jarak ke layar ${m.d.toFixed(1)} m | sudut layar ${m.ang.toFixed(0)}°`;
    if ($("verdict")) $("verdict").textContent = verdictMain;
    if ($("warn")) $("warn").textContent = w.join(" ");

    const mf = $("mfill");
    if (mf) {
      mf.style.width = Math.min(100, m.ang / 120 * 100) + "%";
      mf.style.background = m.ang > 70 ? "#e5484d" : m.ang < 35 ? "#4c9be8" : "#d4fb38";
    }
    refreshSeatColors();
  }

  function best() {
    let b = null, bc = 1e9;
    for (const id in seats) {
      const s = seats[id]; if (s.sold) continue;
      const c = Math.abs(geom(s).ang - 50) + Math.abs(s.x) * 2.5;
      if (c < bc) { bc = c; b = id; }
    }
    if (b) pick(b);
  }
  if ($("best")) $("best").addEventListener("click", best);
  if ($("btn-best-inline")) $("btn-best-inline").addEventListener("click", best);
  if ($("fmt")) $("fmt").addEventListener("change", (e) => { fmt = e.target.value; buildScreen(); if (selected) pick(selected, { skipSavePicked: true }); });

  /* Denah mini untuk mode layar penuh #/pov */
  const map = $("map"), btns = {};
  if (map) {
    ROWS.forEach((rn) => {
      const rg = rn === "A" ? [1, 18] : [3, 17];
      for (let c = rg[0]; c <= rg[1]; c++) {
        const id = rn + c, b = document.createElement("button");
        b.type = "button"; b.textContent = id; b.style.gridColumn = c; b.style.gridRow = ROWS.indexOf(rn) + 1;
        b.disabled = seats[id].sold; b.title = id + (b.disabled ? " (tidak tersedia)" : "");
        b.addEventListener("click", () => { pick(id); if (window.innerWidth < 640) setPanel(true); });
        map.appendChild(b); btns[id] = b;
      }
    });
  }

  function refreshSeatColors() {
    const st = window.SeatAPI ? SeatAPI.loadState() : {};
    const multi = Array.isArray(st.selected_seats) ? st.selected_seats : [];
    for (const id in seats) {
      const s = seats[id];
      const b = btns[id];
      if (b) {
        b.disabled = s.sold;
        b.classList.toggle("held", s.status === "held");
      }
      if (s.sold) {
        s.mat.color.setHex(s.status === "held" ? BLUE : GREY);
        if (b) b.classList.remove("sel");
        continue;
      }
      const on = id === selected || multi.includes(id);
      if (b) b.classList.toggle("sel", on);
      s.mat.color.setHex(on ? AMBER : BROWN);
    }
  }
  function setPanel(h) {
    if (!$("pov-fullscreen-panel")) return;
    $("pov-fullscreen-panel").classList.toggle("hide", h);
    if ($("toggle")) $("toggle").textContent = h ? "Tampilkan denah" : "Sembunyikan";
  }
  if ($("back")) $("back").addEventListener("click", () => { overview(); setPanel(false); });
  if ($("toggle")) $("toggle").addEventListener("click", () => setPanel(!$("pov-fullscreen-panel").classList.contains("hide")));

  function applyServerSeats(data, showtimeId) {
    if (!data || !data.rows) return;
    if (showtimeId !== undefined) currentShowtimeId = showtimeId;
    data.rows.forEach((r) => {
      r.seats.forEach((item) => {
        const s = seats[item.id];
        if (!s) return;
        const st = item.status || (item.sold ? "sold" : "available");
        s.status = st;
        s.sold = st !== "available";
      });
    });
    if (data.showtime && data.showtime.screen_format && FORMATS[data.showtime.screen_format]) {
      fmt = data.showtime.screen_format;
      if ($("fmt")) $("fmt").value = fmt;
      buildScreen();
    }
    refreshSeatColors();
  }

  /* Memindahkan kanvas 3D antara mode tertanam (#pov-embed-host) dan layar penuh (#view-pov) */
  function mountInto(targetId) {
    const host = $(targetId);
    if (!host || stage.parentElement === host) { resize(); return; }
    host.appendChild(stage);
    requestAnimationFrame(resize);
  }

  /* Interaksi pointer & giroskop */
  let down = null, last = null;
  canvas.addEventListener("pointerdown", (e) => {
    tw = null; down = { x: e.clientX, y: e.clientY }; last = { x: e.clientX, y: e.clientY };
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!last) return;
    yaw -= (e.clientX - last.x) * 0.005; pitch = clamp(pitch - (e.clientY - last.y) * 0.005, -1.2, 1.2);
    last = { x: e.clientX, y: e.clientY };
  });
  canvas.addEventListener("pointerup", (e) => {
    const moved = down && Math.hypot(e.clientX - down.x, e.clientY - down.y) > 6;
    if (down && !moved) {
      const r = canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
      ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
      const hit = ray.intersectObjects(seatMeshes)[0];
      if (hit && !seats[hit.object.userData.id].sold) pick(hit.object.userData.id);
    }
    down = null; last = null;
  });
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault(); camera.fov = clamp(camera.fov + e.deltaY * 0.03, 40, 90); camera.updateProjectionMatrix();
  }, { passive: false });

  let gOn = false, a0 = null, y0 = 0;
  function onOri(e) {
    if (e.alpha == null) return;
    if (a0 === null) { a0 = e.alpha; y0 = yaw; }
    yaw = y0 + (((e.alpha - a0 + 540) % 360) - 180) * Math.PI / 180;
    pitch = clamp((e.beta - 90) * Math.PI / 180, -1.2, 1.2);
  }
  if ($("gyro")) {
    $("gyro").addEventListener("click", async () => {
      try {
        if (typeof DeviceOrientationEvent !== "undefined" && typeof DeviceOrientationEvent.requestPermission === "function") {
          if (await DeviceOrientationEvent.requestPermission() !== "granted") return;
        }
        gOn = !gOn; a0 = null; $("gyro").classList.toggle("on", gOn);
        if (gOn) window.addEventListener("deviceorientation", onOri); else window.removeEventListener("deviceorientation", onOri);
      } catch (err) { if ($("verdict")) $("verdict").textContent = "Giroskop tidak tersedia."; }
    });
  }

  function resize() {
    const w = stage.clientWidth, h = stage.clientHeight;
    if (w > 0 && h > 0) {
      renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
    }
  }
  window.addEventListener("resize", resize);
  if (typeof ResizeObserver !== "undefined") {
    new ResizeObserver(resize).observe(stage);
  }

  buildScreen(); applyQual(); overview(); resize(); ready = true;

  fetch("/api/seats").then((r) => r.ok ? r.json() : null).then((d) => {
    if (d && currentShowtimeId === null) applyServerSeats(d);
  }).catch(() => {});

  let lastT = 0, paused = false;
  function setPaused(p) {
    paused = !!p;
    if (video) {
      if (paused) { try { video.pause(); } catch (_) {} }
      else { video.play().catch(() => {}); }
    }
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && video) { try { video.pause(); } catch (_) {} }
    else if (!document.hidden && !paused && video) { video.play().catch(() => {}); }
  });
  (function loop(t) {
    requestAnimationFrame(loop);
    if (paused || document.hidden) return;
    if (t - lastT > 41) { drawScreen(t || 0); lastT = t; }
    if (tw) {
      const k = Math.min(1, (performance.now() - tw.t) / tw.d), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
      camera.position.lerpVectors(tw.p0, tw.p1, e); yaw = tw.y0 + (tw.y1 - tw.y0) * e; pitch = tw.pt0 + (tw.pt1 - tw.pt0) * e;
      camera.fov = tw.f0 + (tw.f1 - tw.f0) * e; camera.updateProjectionMatrix(); if (k >= 1) tw = null;
    }
    camera.rotation.set(pitch, yaw, 0, "YXZ");
    renderer.render(scene, camera);
  })();

  window.POVView = {
    resize,
    pick,
    overview,
    mountInto,
    setPaused,
    applyServerSeats,
    openFullscreen: async function (seatId) {
      setPaused(false);
      mountInto("view-pov");
      if (window.innerWidth < 640) setPanel(true);
      const st = window.SeatAPI ? SeatAPI.loadState() : {};
      if (st.showtime_id) {
        try {
          const smap = await SeatAPI.getShowtimeSeats(st.showtime_id);
          applyServerSeats(smap, st.showtime_id);
        } catch (_) {}
      }
      const target = seatId || st.active_seat || (st.selected_seats && st.selected_seats[0]) || "F8";
      if (target && seats[target] && !seats[target].sold) pick(target, { skipSavePicked: true });
    },
  };
})();

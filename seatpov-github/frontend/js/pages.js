/* Halaman sekunder sesuai Figma: Bioskop (#/bioskop), Promo (#/promo), Tiket saya (#/my-tickets) */
(function () {
  const $ = (id) => document.getElementById(id);

  function renderBioskop() {
    const el = $("bioskop-list");
    if (!el) return;
    el.innerHTML = `
      <div class="cinema-item">
        <div>
          <b style="font-size:20px">Royal Plaza Surabaya</b>
          <div class="muted" style="margin:4px 0 6px;font-size:13.5px">2,4 km &nbsp;•&nbsp; Surabaya</div>
          <div style="color:var(--lime);font-size:13.5px;font-weight:600">Preview POV tersedia &nbsp;•&nbsp; Regular 2D</div>
        </div>
        <button type="button" class="btn-lime" onclick="location.hash='#/movie?id=sintel'">Lihat jadwal →</button>
      </div>
      <div class="cinema-item">
        <div>
          <b style="font-size:20px">XXI Ciputra</b>
          <div class="muted" style="margin:4px 0 6px;font-size:13.5px">2,8 km &nbsp;•&nbsp; Surabaya</div>
          <div class="muted" style="font-size:13.5px">Regular 2D &nbsp;•&nbsp; Premiere (Segera hadir)</div>
        </div>
        <span class="muted" style="font-size:12px">Simulasi belum aktif</span>
      </div>
      <div class="cinema-item">
        <div>
          <b style="font-size:20px">XXI Transmart</b>
          <div class="muted" style="margin:4px 0 6px;font-size:13.5px">5,1 km &nbsp;•&nbsp; Surabaya</div>
          <div class="muted" style="font-size:13.5px">Regular 2D &nbsp;•&nbsp; Luxe (Segera hadir)</div>
        </div>
        <span class="muted" style="font-size:12px">Simulasi belum aktif</span>
      </div>
    `;
  }

  async function renderPromo() {
    const el = $("promo-grid");
    const note = $("promo-status-note");
    if (!el) return;
    try {
      const data = await SeatAPI.getPromos();
      const promos = data.promos || [];
      el.innerHTML = "";
      promos.forEach((p) => {
        const card = document.createElement("div");
        card.className = "promo-card " + (p.featured ? "featured" : "");
        card.innerHTML = `
          <div>
            <div style="font-size:11px;font-weight:800;letter-spacing:0.06em;opacity:0.75">${p.tag}</div>
            <h3 style="margin:12px 0 10px;font-size:26px">${p.title}</h3>
            <p style="margin:0;font-size:14px;opacity:0.85">${p.desc}</p>
          </div>
          <div style="margin-top:16px">
            <div class="row" style="margin-bottom:8px">
              <b style="font-size:14px">Kode: ${p.code}</b>
              <button type="button" class="pill-btn use-promo-btn" data-code="${p.code}" style="${p.featured ? "background:#0b0e17;color:#d4fb38;border-color:#0b0e17" : ""}">Pakai promo →</button>
            </div>
            <div style="font-size:12px;opacity:0.7">${p.expires_label}</div>
          </div>
        `;
        el.appendChild(card);
      });

      el.querySelectorAll(".use-promo-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          const code = btn.dataset.code;
          const st = SeatAPI.loadState();
          SeatAPI.saveState({ pending_promo: code });
          if (st.hold && st.hold.hold_id) {
            location.hash = "#/payment";
          } else {
            if (note) {
              note.innerHTML = `<div class="alert ok">Kode promo <b>${code}</b> dipilih! Silakan pilih film, jam tayang, dan kursi yang memenuhi syarat lalu promo akan dipasang otomatis saat bayar.</div>`;
            }
          }
        });
      });
    } catch (e) {
      el.innerHTML = `<div class="alert err">Gagal memuat promo: ${e.message}</div>`;
    }
  }

  let myTab = "active";
  async function renderMyTickets() {
    const listBox = $("mytickets-list");
    const authBanner = $("mytickets-auth-banner");
    if (!listBox) return;

    const esc = SeatAPI.esc;
    const auth = SeatAPI.getAuth();
    if (authBanner) {
      authBanner.innerHTML = auth
        ? `<div class="alert ok" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px"><span>Menampilkan tiket akun <b>${esc(auth.user.name)}</b> (${esc(auth.user.email)}) langsung dari database.</span><button type="button" class="pill-btn" onclick="AppUI.doLogout()">Keluar</button></div>`
        : `<div class="alert" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px"><span class="muted">Masuk ke akun supaya tiket tersimpan di database lintas perangkat.</span><button type="button" class="btn-lime" style="padding:7px 14px;font-size:13px" onclick="AppUI.openAuthModal()">Masuk / Daftar</button></div>`;
    }

    const byCode = new Map();
    if (auth) {
      try {
        const res = await SeatAPI.getMyTickets();
        (res.tickets || []).forEach((t) => byCode.set(t.code, t));
      } catch (_) {}
    }

    const st = SeatAPI.loadState();
    const localList = Array.isArray(st.tickets) ? st.tickets : [];
    for (const item of localList) {
      if (byCode.has(item.code)) continue;
      try {
        const fresh = await SeatAPI.getTicket(item.code);
        byCode.set(fresh.code, fresh);
      } catch (_) {}
    }

    const verified = Array.from(byCode.values());
    const nowTs = Math.floor(Date.now() / 1000);
    const active = verified.filter((t) => t.showtime && t.showtime.starts_at >= nowTs);
    const past = verified.filter((t) => t.showtime && t.showtime.starts_at < nowTs);

    $("tab-tk-active").textContent = `Tiket aktif (${active.length})`;
    $("tab-tk-past").textContent = `Riwayat (${past.length})`;
    $("tab-tk-active").classList.toggle("active", myTab === "active");
    $("tab-tk-past").classList.toggle("active", myTab === "past");

    const showing = myTab === "active" ? active : past;
    if (!showing.length) {
      listBox.innerHTML = `
        <div class="card">
          <b>Belum ada ${myTab === "active" ? "tiket aktif" : "riwayat tiket"}</b>
          <p class="muted" style="margin:6px 0 14px">Pesan film melalui Beranda, atau masukkan kode booking di bawah untuk membuka e-tiket.</p>
          <button type="button" class="btn-lime" onclick="location.hash='#/browse'">Jelajahi Film →</button>
        </div>
      `;
      return;
    }

    listBox.innerHTML = "";
    showing.forEach((t) => {
      const s = t.showtime || {};
      const card = document.createElement("div");
      card.className = "card";
      card.style.marginBottom = "14px";
      card.innerHTML = `
        <div class="eyebrow" style="margin-bottom:12px">${t.status === "paid" ? "SUDAH DIBAYAR" : "MENUNGGU PEMBAYARAN"} · ${t.code}</div>
        <div class="row">
          <div style="display:flex;gap:18px;align-items:center">
            <div class="pay-thumb">${s.poster ? `<img src="${s.poster}" alt="${s.title}">` : ""}</div>
            <div>
              <b style="font-size:20px">${s.title || "-"}</b>
              <div class="muted" style="margin-top:4px">${s.cinema || "Royal Plaza Surabaya"}</div>
              <div class="muted">${s.day_label || ""}, ${s.date_nice || s.date || ""} · ${s.time || ""}</div>
              <div style="margin-top:8px;font-weight:700">${s.studio || "Studio"} · Kursi ${t.seats.join(", ")}</div>
            </div>
          </div>
          <button type="button" class="btn-lime">Lihat e-tiket →</button>
        </div>
      `;
      card.querySelector("button").addEventListener("click", () => {
        location.hash = "#/ticket?code=" + encodeURIComponent(t.code);
      });
      listBox.appendChild(card);
    });
  }

  function bindMyTickets() {
    const a = $("tab-tk-active"), p = $("tab-tk-past");
    if (a && p) {
      a.addEventListener("click", () => { myTab = "active"; renderMyTickets(); });
      p.addEventListener("click", () => { myTab = "past"; renderMyTickets(); });
    }
    const f = $("myticket-lookup-form");
    if (f) {
      f.addEventListener("submit", (e) => {
        e.preventDefault();
        const code = ($("myticket-lookup-code").value || "").trim().toUpperCase();
        if (code) location.hash = "#/ticket?code=" + encodeURIComponent(code);
      });
    }
  }

  window.PagesView = { renderBioskop, renderPromo, renderMyTickets, bindMyTickets };
})();

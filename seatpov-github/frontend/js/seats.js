/* Layar 3: Pilih Kursi + Live SeatPOV 3D & Trailer HLS Terenkripsi (sesuai Website · Kursi F8/C3.png) */
(function () {
  const $ = (id) => document.getElementById(id);
  const ROWS = ["J", "H", "G", "F", "E", "D", "C", "B", "A"];
  let currentShowtime = null;
  let seatData = {};
  let picked = [];

  async function render(showtimeId) {
    const st = SeatAPI.loadState();
    let id = Number(showtimeId || st.showtime_id || 0);
    const errBox = $("seats-alert");
    if (errBox) errBox.innerHTML = "";

    // Tempatkan kanvas 3D SeatPOV ke dalam panel kanan halaman Pilih Kursi
    if (window.POVView && window.POVView.mountInto) {
      window.POVView.mountInto("pov-embed-host");
    }

    if (!id) {
      try {
        const mv = await SeatAPI.getMovies();
        for (const m of mv.movies || []) {
          const avail = (m.showtimes || []).find((x) => !x.is_past);
          if (avail) { id = avail.id; break; }
        }
        if (!id && mv.dates && mv.dates[1]) {
          const mv2 = await SeatAPI.getMovies(mv.dates[1].date);
          if (mv2.movies[0] && mv2.movies[0].showtimes[0]) id = mv2.movies[0].showtimes[0].id;
        }
      } catch (_) {}
      if (!id) { location.hash = "#/browse"; return; }
    }

    try {
      const [data] = await Promise.all([
        SeatAPI.getShowtimeSeats(id),
        window.AppUI && window.AppUI.ensureSeatPOV ? window.AppUI.ensureSeatPOV() : Promise.resolve(),
      ]);
      if (window.POVView && window.POVView.mountInto) {
        window.POVView.mountInto("pov-embed-host");
      }
      if (window.POVView && window.POVView.setPaused) {
        window.POVView.setPaused(false);
      }
      currentShowtime = data.showtime;
      seatData = {};
      data.rows.forEach((r) => r.seats.forEach((s) => { seatData[s.id] = s.status; }));

      const prev = st.showtime_id === id && Array.isArray(st.selected_seats) ? st.selected_seats : [];
      picked = prev.filter((sid) => seatData[sid] === "available");
      if (!picked.length) {
        const fallback = seatData["F8"] === "available" ? "F8" : Object.keys(seatData).find((k) => seatData[k] === "available");
        if (fallback) picked = [fallback];
      }
      const previewSeat = st.active_seat && seatData[st.active_seat] === "available" ? st.active_seat : picked[0];

      SeatAPI.saveState({ showtime_id: id, showtime: currentShowtime, selected_seats: picked, active_seat: previewSeat });

      $("seats-sub-1").textContent = `${currentShowtime.title} · ${currentShowtime.cinema || "Royal Plaza Surabaya"}`;
      $("seats-sub-2").textContent =
        `${SeatAPI.niceDate(currentShowtime.date)} · ${currentShowtime.time} · ${currentShowtime.studio} · ${currentShowtime.ticket_type || "Regular 2D"}`;

      if (window.POVView) {
        window.POVView.applyServerSeats(data, id);
        if (previewSeat) window.POVView.pick(previewSeat, { skipSavePicked: true });
      }

      drawGrid();
      updateSummary();
    } catch (e) {
      if (errBox) errBox.innerHTML = `<div class="alert err">${e.message}</div>`;
    }
  }

  function drawGrid() {
    const map = $("seats2d-map");
    if (!map) return;
    const st = SeatAPI.loadState();
    const activeSeat = st.active_seat;
    map.innerHTML = "";

    ROWS.forEach((rn) => {
      const rowEl = document.createElement("div");
      rowEl.className = "seat-row";
      const lbl = document.createElement("span");
      lbl.className = "row-lbl";
      lbl.textContent = rn;
      rowEl.appendChild(lbl);

      const cols = document.createElement("div");
      cols.className = "seat-cols";
      const rg = rn === "A" ? [1, 18] : [3, 17];
      for (let c = rg[0]; c <= rg[1]; c++) {
        const id = rn + c;
        const status = seatData[id] || "available";
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = c;
        b.style.gridColumn = c;
        const isUnavail = status !== "available";
        b.disabled = isUnavail;
        if (status === "held") b.classList.add("held");
        if (picked.includes(id)) b.classList.add("sel");
        if (id === activeSeat) b.classList.add("preview-ring");
        b.title = `Kursi ${id} (${status})`;
        b.addEventListener("click", () => toggleSeat(id));
        cols.appendChild(b);
      }
      rowEl.appendChild(cols);
      map.appendChild(rowEl);
    });
  }

  function toggleSeat(id) {
    if (seatData[id] !== "available") return;
    const idx = picked.indexOf(id);
    if (idx >= 0) {
      if (picked.length > 1) picked.splice(idx, 1);
    } else {
      if (picked.length >= 6) {
        $("seats-alert").innerHTML = '<div class="alert err">Maksimal 6 kursi per pemesanan.</div>';
        return;
      }
      picked.push(id);
    }
    SeatAPI.saveState({ selected_seats: picked, active_seat: id });
    if (window.POVView) window.POVView.pick(id, { skipSavePicked: true });
    drawGrid();
    updateSummary();
  }

  function previewCompare(id) {
    if (seatData[id] !== "available") return;
    picked = [id];
    SeatAPI.saveState({ selected_seats: picked, active_seat: id });
    if (window.POVView) window.POVView.pick(id, { skipSavePicked: true });
    drawGrid();
    updateSummary();
  }

  function updateSummary() {
    const price = currentShowtime ? currentShowtime.price : 50000;
    const labelEl = $("seats-bar-label");
    const totalEl = $("seats-bar-total");
    const btn = $("btn-seats-pay");
    if (labelEl) {
      labelEl.textContent = picked.length
        ? `Kursi ${picked.join(", ")} · ${picked.length} tiket`
        : "Pilih minimal 1 kursi";
    }
    if (totalEl) totalEl.textContent = SeatAPI.rupiah(picked.length * price);
    if (btn) btn.disabled = picked.length === 0;
  }

  async function goToPayment() {
    if (!currentShowtime || !picked.length) return;
    const errBox = $("seats-alert");
    errBox.innerHTML = "";
    try {
      const hold = await SeatAPI.holdSeats(currentShowtime.id, picked);
      SeatAPI.saveState({ hold, showtime: currentShowtime, selected_seats: hold.seats });
      location.hash = "#/payment";
    } catch (e) {
      errBox.innerHTML = `<div class="alert err">${e.message}</div>`;
      render(currentShowtime.id);
    }
  }

  function bind() {
    const btnPay = $("btn-seats-pay");
    if (btnPay) btnPay.addEventListener("click", goToPayment);
    const cmpC3 = $("btn-cmp-c3");
    if (cmpC3) cmpC3.addEventListener("click", () => previewCompare("C3"));
    const cmpF8 = $("btn-cmp-f8");
    if (cmpF8) cmpF8.addEventListener("click", () => previewCompare("F8"));
    const btnFull = $("btn-pov-fullscreen");
    if (btnFull) btnFull.addEventListener("click", () => { location.hash = "#/pov"; });
  }

  window.SeatsView = {
    render,
    bind,
    syncFrom3D: function (id) {
      if (seatData[id] !== "available") return;
      if (!picked.includes(id)) {
        if (picked.length >= 6) picked.shift();
        picked.push(id);
      }
      SeatAPI.saveState({ selected_seats: picked, active_seat: id });
      drawGrid();
      updateSummary();
    },
  };
})();

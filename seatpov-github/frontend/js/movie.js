/* Layar 2: Detail Film & Pilih Jadwal Otomatis Hari Ini WIB (sesuai Website · Detail film.png) */
(function () {
  const $ = (id) => document.getElementById(id);
  let selectedDate = null;
  let selectedShowtime = null;
  let currentMovie = null;

  async function render(movieId, dateParam) {
    const box = $("movie-detail-wrap");
    if (!box) return;
    box.innerHTML = '<div class="card muted" style="margin-top:18px">Memuat detail film dan jadwal...</div>';
    const stState = SeatAPI.loadState();
    const id = movieId || stState.movie_id || "sintel";

    try {
      let data = await SeatAPI.getMovies(dateParam || undefined);
      let movies = data.movies || [];
      currentMovie = movies.find((m) => m.id === id) || movies[0];
      if (!currentMovie) {
        location.hash = "#/browse";
        return;
      }

      let autoAdvancedNote = "";
      let showtimes = currentMovie.showtimes || [];
      // Jika user membuka halaman di malam hari setelah semua jadwal hari ini lewat, otomatis arahkan ke besok
      if (!dateParam && showtimes.length && showtimes.every((s) => s.is_past) && data.dates && data.dates[1]) {
        const nextDate = data.dates[1].date;
        const data2 = await SeatAPI.getMovies(nextDate);
        const m2 = (data2.movies || []).find((m) => m.id === currentMovie.id);
        if (m2 && (m2.showtimes || []).some((s) => !s.is_past)) {
          data = data2;
          currentMovie = m2;
          showtimes = m2.showtimes || [];
          autoAdvancedNote = "Semua jam tayang hari ini sudah lewat — menampilkan jadwal terdekat berikutnya.";
        }
      }

      selectedDate = data.selected_date;
      SeatAPI.saveState({ movie_id: currentMovie.id });

      $("movie-breadcrumb").textContent = currentMovie.title;
      const statusLabel = currentMovie.status === "coming_soon" ? "SEGERA HADIR" : "SEDANG TAYANG";
      const firstOpen = showtimes.find((s) => !s.is_past) || showtimes[0] || null;
      if (!selectedShowtime || !showtimes.some((s) => s.id === selectedShowtime.id) || selectedShowtime.is_past) {
        selectedShowtime = firstOpen;
      }

      const niceHeaderDate = SeatAPI.niceDate(selectedDate);
      const isToday = selectedDate === data.today_wib;

      box.innerHTML = `
        <div class="detail-top">
          <div class="detail-poster">
            ${currentMovie.poster ? `<img src="${currentMovie.poster}" alt="${currentMovie.title}">` : ""}
          </div>
          <div>
            <span class="eyebrow">${statusLabel}</span>
            <h1 style="margin:6px 0 10px;font-size:clamp(28px,3.6vw,40px);letter-spacing:-0.02em">${currentMovie.title}</h1>
            <div class="muted" style="font-size:14px;margin-bottom:16px">
              <span style="color:var(--lime);font-weight:700">★ ${currentMovie.score || "8,5"}</span>
              &nbsp;•&nbsp; ${currentMovie.rating || "SU"}
              &nbsp;•&nbsp; ${currentMovie.genre || ""}
              &nbsp;•&nbsp; ${currentMovie.duration_min} menit
            </div>
            <p style="margin:0;color:#d6dce6;max-width:680px;line-height:1.65">${currentMovie.synopsis || ""}</p>
            <div class="muted" style="margin-top:10px;font-size:12px">
              Lisensi terbuka <a href="${currentMovie.license_url}" target="_blank" rel="noopener" style="color:var(--lime)">${currentMovie.license}</a> — ${currentMovie.credit}
            </div>
            <div class="callout-box">
              <b style="font-size:15px">Pilih kursi dengan lebih yakin.</b>
              <div style="color:var(--lime);font-size:13px;margin-top:4px">SeatPOV membantumu melihat simulasi sudut layar 3D & trailer HLS sebelum bayar.</div>
            </div>
          </div>
        </div>

        <h2 style="margin:0 0 4px;font-size:22px">Pilih jadwal nontonmu</h2>
        <div class="muted" style="font-size:13px">
          Surabaya &nbsp;•&nbsp; ${isToday ? "Hari ini, " : ""}${niceHeaderDate} (sekarang ${data.now_wib || ""} WIB)
        </div>
        ${autoAdvancedNote ? `<div class="muted" style="color:var(--lime);font-size:12.5px;margin-top:6px">${autoAdvancedNote}</div>` : ""}

        <div class="date-chips" id="detail-dates"></div>
        <div id="detail-cinema-box"></div>
      `;

      const datesEl = $("detail-dates");
      (data.dates || []).slice(0, 5).forEach((d) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "date-chip" + (d.date === selectedDate ? " active" : "");
        b.textContent = (d.date === data.today_wib ? "Hari ini · " : `${d.day}, `) + d.num;
        b.addEventListener("click", () => {
          selectedShowtime = null;
          render(currentMovie.id, d.date);
        });
        datesEl.appendChild(b);
      });

      const cinBox = $("detail-cinema-box");
      if (!showtimes.length) {
        cinBox.innerHTML = '<div class="card muted">Belum ada jadwal tayang untuk film ini pada tanggal yang dipilih.</div>';
      } else {
        const unitPrice = showtimes[0].price;
        const card = document.createElement("div");
        card.className = "cinema-sched-card";
        card.innerHTML = `
          <div>
            <b style="font-size:18px">Royal Plaza Surabaya</b>
            <div class="muted" style="font-size:13px;margin:4px 0 8px">2,4 km &nbsp;•&nbsp; Surabaya &nbsp;•&nbsp; Regular 2D · ${showtimes[0].studio}</div>
            <div style="color:var(--lime);font-weight:700;font-size:14px">${SeatAPI.rupiah(unitPrice)} / kursi</div>
          </div>
          <div class="time-chips" id="detail-times"></div>
        `;
        cinBox.appendChild(card);

        const timesEl = $("detail-times");
        showtimes.forEach((st) => {
          const btn = document.createElement("button");
          btn.type = "button";
          const isSel = selectedShowtime && selectedShowtime.id === st.id;
          btn.className = "time-btn" + (isSel ? " active" : "");
          btn.disabled = !!st.is_past;
          btn.title = st.is_past ? "Jam tayang sudah lewat" : `${st.time} WIB`;
          btn.textContent = st.time;
          btn.addEventListener("click", () => {
            selectedShowtime = st;
            renderBottomBar();
            timesEl.querySelectorAll(".time-btn").forEach((x) => x.classList.remove("active"));
            btn.classList.add("active");
          });
          timesEl.appendChild(btn);
        });
      }

      renderBottomBar();
    } catch (e) {
      box.innerHTML = `<div class="alert err">Gagal memuat detail film: ${e.message}</div>`;
    }
  }

  function renderBottomBar() {
    const lbl = $("detail-bar-summary");
    const btn = $("btn-detail-choose-seat");
    if (!lbl || !btn) return;
    if (!selectedShowtime || selectedShowtime.is_past) {
      lbl.textContent = "Pilih jam tayang yang masih tersedia";
      btn.disabled = true;
      return;
    }
    lbl.textContent = `Royal Plaza Surabaya · ${selectedShowtime.studio} · ${selectedShowtime.date} · ${selectedShowtime.time} WIB`;
    btn.disabled = false;
    btn.onclick = () => {
      SeatAPI.saveState({ showtime_id: selectedShowtime.id, selected_seats: [], active_seat: "F8" });
      location.hash = "#/seats?showtime=" + selectedShowtime.id;
    };
  }

  window.MovieView = { render };
})();

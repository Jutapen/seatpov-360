/* Router utama, pengelola 2 mode navbar, modal Login/Daftar, dan dropdown kota */
(function () {
  const VIEWS = ["browse", "movie", "seats", "payment", "ticket", "pov", "bioskop", "promo", "my-tickets"];
  const BOOKING_ROUTES = new Set(["seats", "payment", "ticket", "pov"]);
  const $ = (id) => document.getElementById(id);
  let authMode = "login";

  function parseHash() {
    const raw = (location.hash || "#/browse").replace(/^#\/?/, "");
    const [pathPart, qs] = raw.split("?");
    const route = VIEWS.includes(pathPart) ? pathPart : "browse";
    const params = new URLSearchParams(qs || "");
    return { route, params };
  }

  function updateUserPill() {
    const btn = $("btn-nav-user");
    if (!btn) return;
    const auth = SeatAPI.getAuth();
    const compact = window.innerWidth < 480;
    if (auth && auth.user) {
      const first = auth.user.name.split(" ")[0];
      btn.textContent = "Hai, " + first + " ▾";
      btn.style.borderColor = "rgba(212, 251, 56, 0.45)";
    } else {
      btn.textContent = compact ? "Masuk" : "Masuk / Hai, pecinta film";
      btn.style.borderColor = "";
    }
  }

  function updateNavbar(route) {
    const isBooking = BOOKING_ROUTES.has(route);
    $("nav-browse-mode").style.display = isBooking ? "none" : "flex";
    $("nav-booking-mode").style.display = isBooking ? "flex" : "none";
    updateUserPill();

    const mNav = $("mobile-nav");
    if (mNav) mNav.style.display = isBooking ? "none" : "";

    const mapNav = {
      browse: "film",
      movie: "film",
      bioskop: "bioskop",
      promo: "promo",
      "my-tickets": "mytickets",
    };
    ["film", "bioskop", "promo", "mytickets"].forEach((key) => {
      const el = $("lnk-" + key);
      const mel = $("mlnk-" + key);
      const act = mapNav[route] === key;
      if (el) el.classList.toggle("active", act);
      if (mel) mel.classList.toggle("active", act);
    });

    const backBrowse = $("btn-nav-back-browse");
    const cityWrap = $("btn-nav-city");
    const userWrap = $("btn-nav-user");
    const isHome = route === "browse";
    if (backBrowse) backBrowse.style.display = isHome ? "none" : "inline-flex";
    if (cityWrap) cityWrap.style.display = isHome || route === "movie" ? "inline-flex" : "none";
    if (userWrap) userWrap.style.display = isHome || route === "movie" || route === "my-tickets" ? "inline-flex" : "none";

    const steps = { seats: 2, pov: 2, payment: 3, ticket: 4 };
    const cur = steps[route] || 2;
    [1, 2, 3, 4].forEach((n) => {
      const el = $("step-" + n);
      if (!el) return;
      el.classList.toggle("active", n === cur);
      el.classList.toggle("done", n < cur);
    });

    const rightBtn = $("btn-booking-back");
    if (rightBtn) {
      if (route === "seats") {
        rightBtn.textContent = "← Jadwal";
        rightBtn.onclick = () => {
          const st = SeatAPI.loadState();
          location.hash = "#/movie?id=" + encodeURIComponent(st.movie_id || "sintel");
        };
      } else if (route === "pov") {
        rightBtn.textContent = "← Kembali ke Pilih Kursi";
        rightBtn.onclick = () => {
          const st = SeatAPI.loadState();
          location.hash = st.showtime_id ? "#/seats?showtime=" + st.showtime_id : "#/browse";
        };
      } else if (route === "payment") {
        rightBtn.textContent = "← Ubah kursi";
        rightBtn.onclick = async () => {
          const st = SeatAPI.loadState();
          if (st.hold && st.hold.hold_id) {
            try { await SeatAPI.releaseHold(st.hold.hold_id, st.hold.hold_token); } catch (_) {}
            SeatAPI.clearHold();
          }
          location.hash = st.showtime_id ? "#/seats?showtime=" + st.showtime_id : "#/browse";
        };
      } else if (route === "ticket") {
        rightBtn.textContent = "Beranda →";
        rightBtn.onclick = () => { location.hash = "#/browse"; };
      }
    }
  }

  let povLoadPromise = null;
  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = resolve;
      s.onerror = () => reject(new Error("Gagal memuat " + src));
      document.body.appendChild(s);
    });
  }

  function ensureSeatPOV() {
    if (window.POVView) return Promise.resolve(window.POVView);
    if (!povLoadPromise) {
      const badge = $("pov-badge");
      if (badge) badge.textContent = "Memuat studio 3D...";
      povLoadPromise = loadScript("vendor/three.min.js")
        .then(() => loadScript("vendor/hls.min.js"))
        .then(() => loadScript("js/pov.js?v=3"))
        .then(() => window.POVView);
    }
    return povLoadPromise;
  }

  async function routeChange() {
    const { route, params } = parseHash();
    VIEWS.forEach((v) => {
      const el = $("view-" + v);
      if (el) el.classList.toggle("active", v === route);
    });
    updateNavbar(route);
    window.scrollTo(0, 0);

    // Hentikan sementara render loop 3D & video saat meninggalkan halaman 3D supaya HP tidak panas/ngelag
    if (window.POVView && window.POVView.setPaused) {
      window.POVView.setPaused(route !== "seats" && route !== "pov");
    }

    if (route === "browse" && window.BrowseView) BrowseView.render();
    else if (route === "movie" && window.MovieView) MovieView.render(params.get("id"), params.get("date"));
    else if (route === "seats" && window.SeatsView) SeatsView.render(params.get("showtime"));
    else if (route === "payment" && window.TicketView) TicketView.renderPayment();
    else if (route === "ticket" && window.TicketView) TicketView.renderTicket(params.get("code"));
    else if (route === "pov") {
      try {
        await ensureSeatPOV();
        if (window.POVView) window.POVView.openFullscreen(params.get("seat"));
      } catch (e) {
        console.error(e);
      }
    }
    else if (route === "bioskop" && window.PagesView) PagesView.renderBioskop();
    else if (route === "promo" && window.PagesView) PagesView.renderPromo();
    else if (route === "my-tickets" && window.PagesView) PagesView.renderMyTickets();
  }

  /* Modal Login / Daftar */
  function openAuthModal() {
    const modal = $("auth-modal");
    if (!modal) return;
    const auth = SeatAPI.getAuth();
    $("auth-alert").innerHTML = "";
    $("auth-guest-panel").style.display = auth ? "none" : "block";
    $("auth-user-panel").style.display = auth ? "block" : "none";
    if (auth && auth.user) {
      $("auth-user-name").textContent = auth.user.name;
      $("auth-user-email").textContent = auth.user.email;
    }
    modal.style.display = "flex";
  }

  function closeAuthModal() {
    if ($("auth-modal")) $("auth-modal").style.display = "none";
  }

  function switchAuthTab(mode) {
    authMode = mode;
    $("tab-auth-login").classList.toggle("active", mode === "login");
    $("tab-auth-reg").classList.toggle("active", mode === "register");
    $("auth-name-wrap").style.display = mode === "register" ? "flex" : "none";
    $("auth-name").required = mode === "register";
    $("btn-auth-submit").textContent = mode === "register" ? "Daftar & Masuk →" : "Masuk →";
    $("auth-alert").innerHTML = "";
  }

  function doLogout() {
    SeatAPI.logout();
    closeAuthModal();
    updateUserPill();
    routeChange();
  }

  function bindModals() {
    if ($("btn-nav-user")) $("btn-nav-user").addEventListener("click", openAuthModal);
    if ($("auth-close")) $("auth-close").addEventListener("click", closeAuthModal);
    if ($("auth-modal")) $("auth-modal").addEventListener("click", (e) => { if (e.target === $("auth-modal")) closeAuthModal(); });
    if ($("tab-auth-login")) $("tab-auth-login").addEventListener("click", () => switchAuthTab("login"));
    if ($("tab-auth-reg")) $("tab-auth-reg").addEventListener("click", () => switchAuthTab("register"));
    if ($("btn-auth-logout")) $("btn-auth-logout").addEventListener("click", doLogout);

    if ($("btn-auth-demo")) {
      $("btn-auth-demo").addEventListener("click", async () => {
        $("auth-alert").innerHTML = "";
        try {
          const res = await SeatAPI.demoLogin();
          SeatAPI.setAuth(res);
          closeAuthModal();
          updateUserPill();
          routeChange();
        } catch (err) {
          $("auth-alert").innerHTML = `<div class="alert err">${err.message}</div>`;
        }
      });
    }

    if ($("auth-form")) {
      $("auth-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        $("auth-alert").innerHTML = "";
        try {
          const email = $("auth-email").value.trim();
          const pass = $("auth-pass").value;
          const res = authMode === "register"
            ? await SeatAPI.register($("auth-name").value.trim(), email, pass)
            : await SeatAPI.login(email, pass);
          SeatAPI.setAuth(res);
          closeAuthModal();
          updateUserPill();
          routeChange();
        } catch (err) {
          $("auth-alert").innerHTML = `<div class="alert err">${err.message}</div>`;
        }
      });
    }

    // Dropdown kota Surabaya
    if ($("btn-nav-city")) {
      $("btn-nav-city").addEventListener("click", () => {
        const pop = $("city-popover");
        if (pop) pop.style.display = pop.style.display === "block" ? "none" : "block";
      });
    }
    document.addEventListener("click", (e) => {
      const pop = $("city-popover");
      const btn = $("btn-nav-city");
      if (pop && btn && !pop.contains(e.target) && !btn.contains(e.target)) {
        pop.style.display = "none";
      }
    });
  }

  window.AppUI = { openAuthModal, closeAuthModal, doLogout, ensureSeatPOV };
  window.addEventListener("hashchange", routeChange);
  window.addEventListener("DOMContentLoaded", () => {
    if (window.BrowseView) BrowseView.bind();
    if (window.SeatsView) SeatsView.bind();
    if (window.PagesView) PagesView.bindMyTickets();
    bindModals();
    routeChange();
  });
})();

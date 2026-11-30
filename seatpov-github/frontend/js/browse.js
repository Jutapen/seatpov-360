/* Layar 1: Beranda (sesuai Website · Beranda.png) */
(function () {
  const $ = (id) => document.getElementById(id);
  let activeTab = "now_showing";
  let cachedMovies = [];

  async function render() {
    const grid = $("home-grid");
    if (!grid) return;
    try {
      const data = await SeatAPI.getMovies();
      cachedMovies = data.movies || [];
      renderHero();
      renderGrid();
    } catch (e) {
      grid.innerHTML = `<div class="alert err" style="grid-column:1/-1">Gagal memuat katalog: ${e.message}</div>`;
    }
  }

  function renderHero() {
    const heroImg = $("hero-img");
    const heroCap = $("hero-caption");
    const featured = cachedMovies.find((m) => m.id === "sintel") || cachedMovies[0];
    if (!featured) return;
    if (heroImg && featured.poster) {
      heroImg.src = featured.poster;
      heroImg.alt = featured.title;
    }
    if (heroCap) {
      heroCap.innerHTML = `<div class="eyebrow">${featured.genre}</div><div style="font-weight:700;font-size:15px">${featured.title}</div><div class="muted" style="font-size:11px">${featured.credit || ""}</div>`;
    }
  }

  function renderGrid() {
    const grid = $("home-grid");
    if (!grid) return;
    const list = cachedMovies.filter((m) => (m.status || "now_showing") === activeTab);
    grid.innerHTML = "";

    list.forEach((m) => {
      const card = document.createElement("article");
      card.className = "film-card";
      card.innerHTML = `
        <div class="film-thumb">
          ${m.poster ? `<img src="${m.poster}" alt="${m.title}" loading="lazy">` : `<div style="padding:20px">${m.title}</div>`}
        </div>
        <div class="film-body">
          <div class="film-title">${m.title}</div>
          <div class="film-meta">
            <span>${(m.genre || "").split(",")[0]} · ${m.rating || "SU"}</span>
            <span class="film-score">★ ${m.score || "8,5"}</span>
          </div>
        </div>
      `;
      card.addEventListener("click", () => {
        location.hash = "#/movie?id=" + encodeURIComponent(m.id);
      });
      grid.appendChild(card);
    });

    // Kartu ke-4 berwarna lime sesuai Figma: "Jangan cuma pilih nomor. Pilih view-mu."
    const promo = document.createElement("article");
    promo.className = "promo-pov-card";
    promo.innerHTML = `
      <div>
        <div style="font-size:11px;font-weight:800;letter-spacing:0.08em;opacity:0.75">POV SEBELUM BOOKING</div>
        <h3>Jangan cuma pilih nomor.<br>Pilih view-mu.</h3>
        <p>Preview sudut layar dari kursi yang kamu pilih secara 3D sebelum membayar.</p>
      </div>
      <div class="cta-link">Kenali SeatPOV ↗</div>
    `;
    promo.addEventListener("click", () => {
      location.hash = "#/pov";
    });
    grid.appendChild(promo);
  }

  function bind() {
    const btnExplore = $("btn-hero-explore");
    if (btnExplore) {
      btnExplore.addEventListener("click", () => {
        const sec = $("sedang-tayang");
        if (sec) sec.scrollIntoView({ behavior: "smooth" });
      });
    }
    const tabNow = $("tab-now-showing");
    const tabSoon = $("tab-coming-soon");
    if (tabNow && tabSoon) {
      tabNow.addEventListener("click", () => {
        activeTab = "now_showing";
        tabNow.classList.add("active");
        tabSoon.classList.remove("active");
        renderGrid();
      });
      tabSoon.addEventListener("click", () => {
        activeTab = "coming_soon";
        tabSoon.classList.add("active");
        tabNow.classList.remove("active");
        renderGrid();
      });
    }
  }

  window.BrowseView = { render, bind };
})();

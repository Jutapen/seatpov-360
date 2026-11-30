/* Klien API, sesi akun (JWT), dan penyimpanan status pemesanan di browser */
(function () {
  const KEY = "seatpov_state_v2";
  const SERVICE_FEE = 4000;

  function loadState() {
    try {
      return JSON.parse(localStorage.getItem(KEY) || "{}") || {};
    } catch (_) {
      return {};
    }
  }

  function saveState(patch) {
    const next = Object.assign(loadState(), patch);
    try {
      localStorage.setItem(KEY, JSON.stringify(next));
    } catch (_) {}
    return next;
  }

  function clearHold() {
    const s = loadState();
    delete s.hold;
    try {
      localStorage.setItem(KEY, JSON.stringify(s));
    } catch (_) {}
  }

  function getAuth() {
    const s = loadState();
    return s.auth && s.auth.token ? s.auth : null;
  }

  function setAuth(authData) {
    return saveState({ auth: authData });
  }

  function logout() {
    const s = loadState();
    delete s.auth;
    try {
      localStorage.setItem(KEY, JSON.stringify(s));
    } catch (_) {}
  }

  function pushTicketHistory(ticket) {
    if (!ticket || !ticket.code) return;
    const s = loadState();
    const list = Array.isArray(s.tickets) ? s.tickets.filter((x) => x.code !== ticket.code) : [];
    list.unshift(ticket);
    saveState({ last_ticket: ticket, tickets: list.slice(0, 20) });
  }

  async function req(path, opts) {
    const o = Object.assign({ headers: {} }, opts || {});
    const auth = getAuth();
    if (auth && auth.token && !o.headers["Authorization"]) {
      o.headers["Authorization"] = "Bearer " + auth.token;
    }
    if (o.json !== undefined) {
      o.headers["Content-Type"] = "application/json";
      o.body = JSON.stringify(o.json);
      delete o.json;
    }
    const r = await fetch(path, o);
    let body = null;
    try {
      body = await r.json();
    } catch (_) {}
    if (!r.ok) {
      if (r.status === 401 && auth) {
        logout();
      }
      const msg = (body && (body.detail || body.message)) || ("HTTP " + r.status);
      const err = new Error(msg);
      err.status = r.status;
      err.body = body;
      throw err;
    }
    return body;
  }

  function rupiah(n) {
    return "Rp" + Number(n || 0).toLocaleString("id-ID");
  }

  function niceDate(isoDate) {
    if (!isoDate) return "";
    const [y, m, d] = isoDate.split("-").map(Number);
    const months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
    const days = ["Min", "Sen", "Sel", "Rab", "Kam", "Jum", "Sab"];
    const dt = new Date(y, m - 1, d);
    return `${days[dt.getDay()]}, ${String(d).padStart(2, "0")} ${months[m - 1]} ${y}`;
  }

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  window.SeatAPI = {
    SERVICE_FEE,
    esc,
    loadState,
    saveState,
    clearHold,
    getAuth,
    setAuth,
    logout,
    pushTicketHistory,
    rupiah,
    niceDate,
    getMovies: (date) => req("/api/movies" + (date ? "?date=" + encodeURIComponent(date) : "")),
    getMovie: (id) => req("/api/movies/" + encodeURIComponent(id)),
    getPromos: () => req("/api/promos"),
    getShowtimeSeats: (id) => req("/api/showtimes/" + encodeURIComponent(id) + "/seats"),
    holdSeats: (showtimeId, seats) => req("/api/showtimes/" + encodeURIComponent(showtimeId) + "/hold", { method: "POST", json: { seats } }),
    getHold: (holdId, token) => req("/api/holds/" + encodeURIComponent(holdId) + "?token=" + encodeURIComponent(token || "")),
    applyPromo: (holdId, token, promoCode, payMethod) => req("/api/holds/" + encodeURIComponent(holdId) + "/promo", {
      method: "POST",
      json: { hold_token: token, promo_code: promoCode, pay_method: payMethod },
    }),
    releaseHold: (holdId, token) => req("/api/holds/" + encodeURIComponent(holdId), { method: "DELETE", headers: { "X-Hold-Token": token || "" } }),
    confirmBooking: (payload) => req("/api/bookings", { method: "POST", json: payload }),
    payBooking: (code, token, method, promoCode, serviceFee) => req("/api/bookings/" + encodeURIComponent(code) + "/pay", {
      method: "POST",
      json: { hold_token: token, pay_method: method, promo_code: promoCode, service_fee: serviceFee },
    }),
    getTicket: (code) => req("/api/bookings/" + encodeURIComponent(code)),
    register: (name, email, password) => req("/api/auth/register", { method: "POST", json: { name, email, password } }),
    login: (email, password) => req("/api/auth/login", { method: "POST", json: { email, password } }),
    demoLogin: () => req("/api/auth/demo", { method: "POST" }),
    getMe: () => req("/api/auth/me"),
    getMyTickets: () => req("/api/auth/me/tickets"),
  };
})();

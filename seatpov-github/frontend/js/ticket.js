/* Layar 4: Pembayaran (#/payment) + Promo + Layar 5: E-Tiket (#/ticket) sesuai Figma */
(function () {
  const $ = (id) => document.getElementById(id);
  let timerId = null;
  let selectedMethod = "DANA";

  function stopTimer() {
    if (timerId) { clearInterval(timerId); timerId = null; }
  }

  function startCountdown(expiresAt) {
    stopTimer();
    const el = $("pay-countdown");
    if (!el || !expiresAt) return;
    function tick() {
      const rem = Math.max(0, expiresAt - Math.floor(Date.now() / 1000));
      const m = String(Math.floor(rem / 60)).padStart(2, "0");
      const s = String(rem % 60).padStart(2, "0");
      el.textContent = `${m}:${s}`;
      if (rem <= 0) {
        stopTimer();
        $("payment-alert").innerHTML = '<div class="alert err">Waktu penahanan kursi habis. Silakan pilih kursi kembali.</div>';
      }
    }
    tick();
    timerId = setInterval(tick, 1000);
  }

  async function renderPayment() {
    stopTimer();
    const left = $("pay-left");
    const right = $("pay-right");
    const alertBox = $("payment-alert");
    if (!left) return;
    alertBox.innerHTML = "";

    const st = SeatAPI.loadState();
    if (!st.hold || !st.hold.hold_id || !st.hold.hold_token) {
      left.innerHTML = `
        <div class="card">
          <b>Belum ada kursi yang ditahan</b>
          <p class="muted" style="margin:6px 0 14px">Pilih film, jam tayang, dan kursi terlebih dahulu.</p>
          <button type="button" class="btn-lime" onclick="location.hash='#/browse'">Kembali ke Beranda →</button>
        </div>
      `;
      right.innerHTML = "";
      $("pay-bar-total").textContent = "Total pembayaran · Rp0";
      $("btn-pay-submit").disabled = true;
      return;
    }

    try {
      let info = await SeatAPI.getHold(st.hold.hold_id, st.hold.hold_token);
      if (info.status === "paid") {
        SeatAPI.clearHold();
        SeatAPI.pushTicketHistory(info);
        location.hash = "#/ticket?code=" + encodeURIComponent(info.code);
        return;
      }

      // Jika pengguna memilih promo dari halaman #/promo, coba terapkan otomatis
      if (st.pending_promo && !info.promo_code) {
        try {
          info = await SeatAPI.applyPromo(info.booking_id, st.hold.hold_token, st.pending_promo, selectedMethod);
        } catch (err) {
          alertBox.innerHTML = `<div class="alert err">Promo <b>${st.pending_promo}</b> belum memenuhi syarat untuk pesanan ini: ${err.message}</div>`;
        }
        SeatAPI.saveState({ pending_promo: null });
      }

      drawPaymentUI(info, st);
    } catch (e) {
      SeatAPI.clearHold();
      left.innerHTML = `<div class="alert err">${e.message}</div><button class="btn-lime" onclick="location.hash='#/seats'">Pilih Kursi Ulang</button>`;
      right.innerHTML = "";
    }
  }

  function drawPaymentUI(info, st) {
    const left = $("pay-left");
    const right = $("pay-right");
    const alertBox = $("payment-alert");
    const s = info.showtime || {};
    const fee = SeatAPI.SERVICE_FEE;
    const disc = info.discount || 0;
    const grandTotal = Math.max(0, info.total - disc) + fee;
    const auth = SeatAPI.getAuth();
    const esc = SeatAPI.esc;
    const typedName = $("pay-cust-name") ? $("pay-cust-name").value : null;
    const typedEmail = $("pay-cust-email") ? $("pay-cust-email").value : null;
    const defaultName = (typedName !== null ? typedName : null) ?? info.customer_name ?? (auth && auth.user && auth.user.name) ?? "Pecinta Film";
    const defaultEmail = (typedEmail !== null ? typedEmail : null) ?? info.customer_email ?? (auth && auth.user && auth.user.email) ?? "penonton@seatpov.id";

    left.innerHTML = `
      <div class="card" style="margin-bottom:16px">
        <div class="pay-movie-row">
          <div class="pay-thumb">${s.poster ? `<img src="${s.poster}" alt="${s.title}">` : ""}</div>
          <div>
            <b style="font-size:20px">${s.title || "-"}</b>
            <div class="muted" style="margin-top:4px;font-size:13.5px">${s.cinema || "Royal Plaza Surabaya"}</div>
            <div class="muted" style="font-size:13.5px">${s.studio || "Studio"} · ${s.ticket_type || "Regular 2D"}</div>
            <div class="muted" style="margin-top:6px;font-size:13.5px">${s.day_label || ""}, ${s.date_nice || s.date || ""} · ${s.time || ""}</div>
            <div style="margin-top:8px;color:var(--lime);font-weight:700">Kursi ${info.seats.join(", ")} · ${info.seats.length} tiket</div>
          </div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <b style="font-size:17px">Metode pembayaran</b>
        <div id="pay-methods-list">
          ${["DANA|Dompet digital", "QRIS|Scan instan (Simulasi)", "BCA VA|Virtual Account (Simulasi)"].map((raw) => {
            const [m, desc] = raw.split("|");
            const act = m === selectedMethod;
            return `
              <div class="method-option ${act ? "active" : ""}" data-method="${m}">
                <div><b>${m}</b> &nbsp; <span class="muted" style="font-size:13px">${desc}</span></div>
                <span style="color:var(--lime);font-weight:800">${act ? "✓" : ""}</span>
              </div>
            `;
          }).join("")}
        </div>
        <div class="muted" style="margin-top:12px;font-size:12px">Pembayaran aman · simulasi prototype (tidak memotong saldo nyata)</div>
      </div>

      <div class="card" style="margin-bottom:16px">
        <div class="row" style="margin-bottom:8px">
          <b style="font-size:16px">Kode promo</b>
          ${info.promo_code ? `<span class="eyebrow">AKTIF: ${info.promo_code} (-${SeatAPI.rupiah(disc)})</span>` : ""}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="promo-code-input" placeholder="Masukkan kode (mis. SEATBARU)" value="${info.promo_code || ""}" style="flex:1;min-width:180px;background:var(--surface-2);text-transform:uppercase">
          <button type="button" id="btn-apply-promo" class="btn-lime" style="padding:10px 18px">Pasang</button>
          ${info.promo_code ? '<button type="button" id="btn-clear-promo" class="pill-btn">Hapus</button>' : ""}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px">
          <button type="button" class="pill-btn promo-quick" data-code="SEATBARU" style="font-size:12px;padding:5px 10px">SEATBARU (-10rb, min 75rb)</button>
          <button type="button" class="pill-btn promo-quick" data-code="POVDANA" style="font-size:12px;padding:5px 10px">POVDANA (-15%, DANA min 100rb)</button>
          <button type="button" class="pill-btn promo-quick" data-code="WEEKPOV" style="font-size:12px;padding:5px 10px">WEEKPOV (-10rb, Sen-Kam 12-17)</button>
        </div>
      </div>

      <div class="card" style="margin-bottom:14px">
        <div class="row" style="margin-bottom:8px">
          <b style="font-size:15px">Data pemesan (untuk e-tiket)</b>
          ${auth ? `<span class="eyebrow">MASUK SEBAGAI ${esc(auth.user.name)}</span>` : '<button type="button" class="pill-btn" style="padding:4px 10px;font-size:12px" onclick="AppUI.openAuthModal()">Masuk akun</button>'}
        </div>
        <div class="pay-form-grid">
          <div class="form-row" style="margin:0">
            <label class="muted" for="pay-cust-name" style="font-size:12px">Nama</label>
            <input id="pay-cust-name" value="${esc(defaultName)}">
          </div>
          <div class="form-row" style="margin:0">
            <label class="muted" for="pay-cust-email" style="font-size:12px">Email</label>
            <input id="pay-cust-email" type="email" value="${esc(defaultEmail)}">
          </div>
        </div>
      </div>

      <div class="muted" style="font-size:12.5px">
        Dengan melanjutkan, kamu menyetujui syarat pemesanan. Tiket yang telah dibeli tidak dapat dibatalkan.
      </div>
    `;

    right.innerHTML = `
      <div class="card">
        <div class="row" style="margin-bottom:14px">
          <b style="font-size:18px">Ringkasan pembayaran</b>
          <span class="pill-btn" style="padding:4px 10px;font-size:12px">Ditahan <b id="pay-countdown" style="color:var(--lime)">--:--</b></span>
        </div>
        <div class="row" style="margin-bottom:10px;font-size:14px">
          <span class="muted">Tiket (${info.seats.length} × ${SeatAPI.rupiah(info.price)})</span>
          <span>${SeatAPI.rupiah(info.total)}</span>
        </div>
        <div class="row" style="margin-bottom:10px;font-size:14px">
          <span class="muted">Biaya layanan</span>
          <span>${SeatAPI.rupiah(fee)}</span>
        </div>
        ${disc > 0 ? `
          <div class="row" style="margin-bottom:10px;font-size:14px;color:var(--lime)">
            <span>Promo (${info.promo_code})</span>
            <b>-${SeatAPI.rupiah(disc)}</b>
          </div>
        ` : ""}
        <hr style="border:0;border-top:1px solid var(--border);margin:14px 0">
        <div class="row" style="align-items:baseline">
          <b style="font-size:16px">Total bayar</b>
          <b style="font-size:26px;color:var(--lime)">${SeatAPI.rupiah(grandTotal)}</b>
        </div>
        <div class="callout-box" style="background:var(--surface-2);margin-top:18px">
          <b style="font-size:14px">Cek sekali, nonton dengan tenang.</b>
          <div class="muted" style="font-size:12.5px;margin-top:5px">
            Kursi dikunci di database dan langsung dikonfirmasi setelah pembayaran. Prototype ini tidak melakukan transaksi nyata.
          </div>
        </div>
      </div>
    `;

    startCountdown(info.expires_at);

    async function applyPromoCode(codeVal) {
      alertBox.innerHTML = "";
      try {
        const updated = await SeatAPI.applyPromo(info.booking_id, st.hold.hold_token, codeVal, selectedMethod);
        drawPaymentUI(updated, st);
        if (updated.promo_code) {
          alertBox.innerHTML = `<div class="alert ok">Promo <b>${updated.promo_code}</b> dipasang! Hemat ${SeatAPI.rupiah(updated.discount)}.</div>`;
        }
      } catch (err) {
        alertBox.innerHTML = `<div class="alert err">${err.message}</div>`;
      }
    }

    $("btn-apply-promo").addEventListener("click", () => applyPromoCode($("promo-code-input").value));
    if ($("btn-clear-promo")) $("btn-clear-promo").addEventListener("click", () => applyPromoCode(""));
    left.querySelectorAll(".promo-quick").forEach((btn) => {
      btn.addEventListener("click", () => applyPromoCode(btn.dataset.code));
    });

    left.querySelectorAll(".method-option").forEach((opt) => {
      opt.addEventListener("click", async () => {
        selectedMethod = opt.dataset.method;
        if (info.promo_code === "POVDANA" && !selectedMethod.includes("DANA")) {
          await applyPromoCode("");
          alertBox.innerHTML = '<div class="alert err">Promo POVDANA dilepas karena metode pembayaran diganti selain DANA.</div>';
          return;
        }
        drawPaymentUI(info, st);
      });
    });

    $("pay-bar-total").textContent = `Total pembayaran · ${SeatAPI.rupiah(grandTotal)}`;
    const btnPay = $("btn-pay-submit");
    btnPay.disabled = false;
    btnPay.onclick = async () => {
      alertBox.innerHTML = "";
      btnPay.disabled = true;
      try {
        let code = info.code;
        const name = ($("pay-cust-name").value || "Pecinta Film").trim();
        const email = ($("pay-cust-email").value || "penonton@seatpov.id").trim();
        if (info.status === "held" || !code) {
          const confirmed = await SeatAPI.confirmBooking({
            hold_id: info.booking_id,
            hold_token: st.hold.hold_token,
            customer_name: name,
            customer_email: email,
            promo_code: info.promo_code || null,
            pay_method: selectedMethod,
            service_fee: fee,
          });
          info = confirmed;
          code = confirmed.code;
        }
        const paid = await SeatAPI.payBooking(code, st.hold.hold_token, selectedMethod, info.promo_code || null, fee);
        SeatAPI.clearHold();
        SeatAPI.saveState({ selected_seats: [] });
        SeatAPI.pushTicketHistory(paid);
        location.hash = "#/ticket?code=" + encodeURIComponent(paid.code);
      } catch (err) {
        btnPay.disabled = false;
        alertBox.innerHTML = `<div class="alert err">${err.message}</div>`;
      }
    };
  }

  async function renderTicket(codeParam) {
    stopTimer();
    const host = $("eticket-host");
    if (!host) return;
    const st = SeatAPI.loadState();
    const code = codeParam || (st.last_ticket && st.last_ticket.code);
    if (!code) {
      host.innerHTML = `
        <div class="card">
          <b>Belum ada tiket</b>
          <p class="muted">Pesan film terlebih dahulu untuk mendapatkan e-tiket.</p>
          <button class="btn-lime" onclick="location.hash='#/browse'">Jelajahi Film →</button>
        </div>
      `;
      return;
    }

    try {
      const t = await SeatAPI.getTicket(code);
      SeatAPI.pushTicketHistory(t);
      const s = t.showtime || {};
      host.innerHTML = `
        <div class="eticket-card">
          <div class="eticket-banner">✓ &nbsp; ${t.status === "paid" ? "PEMBAYARAN BERHASIL" : "MENUNGGU PEMBAYARAN"}</div>
          <div class="pay-movie-row" style="align-items:flex-start">
            <div class="pay-thumb" style="width:110px">${s.poster ? `<img src="${s.poster}" alt="${s.title}">` : ""}</div>
            <div style="flex:1">
              <b style="font-size:22px">${s.title || "-"}</b>
              <div class="muted" style="margin-top:4px;font-size:13.5px">${s.cinema || "Royal Plaza Surabaya"}</div>
              <div class="muted" style="font-size:13.5px">${s.studio || "Studio"} · ${s.ticket_type || "Regular 2D"}</div>
              <div class="row" style="margin-top:10px;font-size:13.5px">
                <span class="muted">${s.day_label || ""}, ${s.date_nice || s.date || ""}</span>
                <b>${s.time || ""} WIB</b>
              </div>
              <div style="margin-top:10px;color:var(--lime);font-weight:800;font-size:20px">
                Kursi ${t.seats.join(", ")} · ${t.seats.length} tiket
              </div>
              <div class="muted" style="margin-top:6px;font-size:12.5px">
                ${t.pay_method || "Simulasi"} · Total ${SeatAPI.rupiah(t.final_total || t.total)}
                ${t.promo_code ? ` (Promo ${t.promo_code} -${SeatAPI.rupiah(t.discount)})` : ""}
              </div>
            </div>
          </div>
          <hr style="border:0;border-top:1px solid var(--border);margin:20px 0">
          <div class="muted" style="font-size:11px;letter-spacing:0.08em">KODE BOOKING</div>
          <div class="eticket-code">${t.code}</div>
          <div class="muted" style="font-size:13px">
            Tunjukkan kode booking di loket bioskop. Datang 30 menit sebelum film dimulai.
          </div>
        </div>
        <div class="muted" style="margin-top:16px;font-size:12px">
          DEMO · Bukan tiket masuk yang sah. Tidak ada pembayaran nyata.
        </div>
      `;
    } catch (e) {
      host.innerHTML = `<div class="alert err">Tiket ${code} tidak ditemukan: ${e.message}</div>`;
    }
  }

  window.TicketView = { renderPayment, renderTicket };
})();

/* Public page behaviours: menu filters, checkout, tracking, lookup, reservations */
(function () {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const LABELS = {
    pending: 'Received', confirmed: 'Confirmed', preparing: 'Preparing', ready: 'Ready',
    out_for_delivery: 'Out for delivery', completed: 'Completed', cancelled: 'Cancelled',
  };
  const TYPE_ICON = { delivery: '🛵', pickup: '🥡', 'dine-in': '🍽️' };

  function formatTs(s) {
    try {
      const [d, t] = s.split(' ');
      const [, M, D] = d.split('-');
      let [h, m] = t.split(':').map(Number);
      const ap = h >= 12 ? 'PM' : 'AM';
      h = h % 12 || 12;
      const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      return `${+D} ${months[+M - 1]}, ${h}:${String(m).padStart(2, '0')} ${ap}`;
    } catch (e) { return s; }
  }

  /* ---------------- menu filters ---------------- */
  const search = $('#menuSearch');
  if (search) {
    const chips = $$('#catChips .chip');
    let cat = 'all';
    function apply() {
      const q = search.value.trim().toLowerCase();
      const vegOnly = $('#vegOnly').checked;
      let shown = 0;
      $$('.menu-card').forEach((card) => {
        const okCat = cat === 'all' || card.dataset.cat === cat;
        const okQ = !q || card.dataset.name.includes(q) || card.dataset.desc.includes(q);
        const okVeg = !vegOnly || card.dataset.veg === '1';
        const ok = okCat && okQ && okVeg;
        card.hidden = !ok;
        if (ok) shown++;
      });
      $('#menuEmpty').hidden = shown > 0;
    }
    search.addEventListener('input', apply);
    $('#vegOnly').addEventListener('change', apply);
    chips.forEach((ch) => ch.addEventListener('click', () => {
      chips.forEach((c) => c.classList.remove('active'));
      ch.classList.add('active');
      cat = ch.dataset.cat;
      apply();
    }));
  }

  /* ---------------- checkout ---------------- */
  const form = $('#checkoutForm');
  if (form) {
    const err = $('#checkoutError');
    let tablesLoaded = false;

    function currentType() { return form.querySelector('[name=order_type]:checked').value; }

    function syncType() {
      const t = currentType();
      $('#deliveryFields').hidden = t !== 'delivery';
      $('#tableFields').hidden = t !== 'dine-in';
      if (t === 'dine-in' && !tablesLoaded) loadTables();
      renderSummary();
    }
    form.querySelectorAll('[name=order_type]').forEach((r) => r.addEventListener('change', syncType));

    async function loadTables() {
      try {
        const res = await fetch('/api/tables/available');
        const data = await res.json();
        const sel = $('#tableSelect');
        if (data.ok && data.tables.length) {
          sel.innerHTML = '<option value="">Select a table…</option>' + data.tables.map((t) =>
            `<option value="${t.id}">Table ${t.number} · ${t.seats} seats · ${t.zone}</option>`).join('');
        } else {
          sel.innerHTML = '<option value="">No tables free right now — try pickup or delivery</option>';
        }
        tablesLoaded = true;
      } catch (e) {
        $('#tableSelect').innerHTML = '<option value="">Could not load tables — retry</option>';
      }
    }

    function renderSummary() {
      const box = $('#checkoutSummary');
      if (!box) return;
      const cart = SaffronCart.get();
      if (!cart.length) {
        box.innerHTML = '<p class="hint">Your cart is empty — head to the menu to add dishes.</p>';
        return;
      }
      const sub = SaffronCart.subtotal();
      const fee = currentType() === 'delivery' ? 40 : 0;
      const tax = Math.round(sub * 0.05 * 100) / 100;
      const total = sub + tax + fee;
      box.innerHTML =
        cart.map((x) => `
          <div class="sum-line">
            <span>${SaffronCart.esc(x.name)} <span class="q">× ${x.qty}</span></span>
            <span>${SaffronCart.money(x.price * x.qty)}</span>
          </div>`).join('') +
        `<div class="sum-totals">
          <div><span>Subtotal</span><span>${SaffronCart.money(sub)}</span></div>
          <div><span>GST (5%)</span><span>${SaffronCart.money(tax)}</span></div>
          <div><span>Delivery fee</span><span>${fee ? SaffronCart.money(fee) : '—'}</span></div>
          <div class="grand"><span>Total</span><strong>${SaffronCart.money(total)}</strong></div>
        </div>`;
    }
    document.addEventListener('cart-updated', renderSummary);
    renderSummary();

    function showError(m) {
      err.textContent = m;
      err.hidden = false;
      err.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      err.hidden = true;
      const cart = SaffronCart.get();
      if (!cart.length) { showError('Your cart is empty — add some dishes first.'); return; }
      const t = currentType();
      const payload = {
        name: $('#nameInput').value.trim(),
        phone: $('#phoneInput').value.trim(),
        email: $('#emailInput').value.trim(),
        address: $('#addrInput').value.trim(),
        notes: $('#notesInput').value.trim(),
        order_type: t,
        payment_method: form.querySelector('[name=payment_method]:checked').value,
        table_id: t === 'dine-in' ? (+$('#tableSelect').value || null) : null,
        cart: cart.map((x) => ({ id: x.id, qty: x.qty })),
      };
      const btn = $('#placeOrderBtn');
      btn.disabled = true;
      btn.textContent = 'Placing order…';
      try {
        const res = await fetch('/api/orders', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!data.ok) {
          showError(data.error || 'Something went wrong — please try again.');
          btn.disabled = false;
          btn.textContent = 'Place order';
          return;
        }
        SaffronCart.clear();
        location.href = '/order/' + data.order_id;
      } catch (ex) {
        showError('Network error — please try again.');
        btn.disabled = false;
        btn.textContent = 'Place order';
      }
    });
  }

  /* ---------------- live order tracking ---------------- */
  const trackArea = $('#trackArea');
  if (trackArea) {
    const id = trackArea.dataset.orderId;
    let settled = false;
    async function poll() {
      try {
        const res = await fetch('/api/orders/' + id);
        if (!res.ok) return;
        const d = await res.json();
        if (!d.ok) return;
        const pill = $('#statusPill');
        if (pill && pill.dataset.status !== d.status) {
          pill.dataset.status = d.status;
          pill.textContent = d.status_label;
          if (window.showToast) showToast('Status update: ' + d.status_label);
        }
        const upd = $('#updatedAt');
        if (upd) upd.textContent = 'Updated ' + formatTs(d.updated_at);
        const tl = $('#timeline');
        if (tl) {
          tl.innerHTML = d.steps.map((s) =>
            `<li class="step ${s.state}"><span class="step-dot"></span><span class="step-label">${s.label}</span></li>`).join('');
        }
        if (d.status === 'completed' || d.status === 'cancelled') {
          settled = true;
          setTimeout(() => location.reload(), 1800);
        }
      } catch (e) { /* ignore */ }
    }
    setInterval(() => { if (!settled) poll(); }, 5000);
  }

  /* ---------------- order lookup ---------------- */
  const trackForm = $('#trackForm');
  if (trackForm) {
    trackForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const err = $('#trackError');
      const box = $('#trackResults');
      err.hidden = true;
      box.innerHTML = '<p class="muted">Searching…</p>';
      try {
        const res = await fetch('/api/orders/lookup?phone=' + encodeURIComponent($('#trackPhone').value.trim()));
        const d = await res.json();
        if (!d.ok) { err.textContent = d.error; err.hidden = false; box.innerHTML = ''; return; }
        if (!d.orders.length) { box.innerHTML = '<p class="muted center" style="padding:1.5rem">No orders found for that number.</p>'; return; }
        box.innerHTML = d.orders.map((o) => `
          <a class="track-card" href="/order/${o.id}">
            <div>
              <h4>Order #${o.id} · ${SaffronCart.money(o.total)}</h4>
              <small>${TYPE_ICON[o.order_type] || ''} ${o.order_type} · ${formatTs(o.created_at)}</small>
            </div>
            <span class="status-pill" data-status="${o.status}">${LABELS[o.status] || o.status}</span>
          </a>`).join('');
      } catch (ex) {
        err.textContent = 'Could not reach the server — try again.';
        err.hidden = false;
        box.innerHTML = '';
      }
    });
  }

  /* ---------------- reservations ---------------- */
  const resForm = $('#resForm');
  if (resForm) {
    const dateInput = $('#resDate');
    const today = new Date();
    const iso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
    dateInput.min = iso;
    if (!dateInput.value) dateInput.value = iso;

    // If booking for today, default to the next available half-hour slot
    const timeSel = $('#resTime');
    if (timeSel) {
      const nowMin = today.getHours() * 60 + today.getMinutes() + 30;
      let best = null;
      Array.from(timeSel.options).forEach((op) => {
        const [h, m] = op.value.split(':').map(Number);
        const mins = h * 60 + m;
        if (mins >= nowMin && mins <= 22 * 60 + 30 && (!best || mins < best.mins)) best = { mins, value: op.value };
      });
      if (best && dateInput.value === iso) timeSel.value = best.value;
      dateInput.addEventListener('change', () => {
        if (dateInput.value === iso && best) timeSel.value = best.value;
      });
    }

    resForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const err = $('#resError');
      const ok = $('#resSuccess');
      err.hidden = true;
      ok.hidden = true;
      const btn = $('#resSubmit');
      btn.disabled = true;
      btn.textContent = 'Booking…';
      try {
        const res = await fetch('/api/reservations', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: $('#resName').value.trim(),
            phone: $('#resPhone').value.trim(),
            party_size: +$('#resParty').value,
            date: dateInput.value,
            time: $('#resTime').value,
            notes: $('#resNotes').value.trim(),
          }),
        });
        const data = await res.json();
        if (!data.ok) {
          err.textContent = data.error || 'Could not book — please check your details.';
          err.hidden = false;
        } else {
          ok.innerHTML = `<strong>Reservation requested ✓</strong>
            We've received your request for <b>${$('#resParty').value} guests</b> on
            <b>${dateInput.value}</b> at <b>${$('#resTime').value}</b>.
            ${data.table_number ? `Table ${data.table_number} is held for you.` : 'We are assigning you a table shortly.'}
            A confirmation will reach you by SMS.`;
          ok.hidden = false;
          $('#resNotes').value = '';
          if (window.showToast) showToast('Reservation requested 📅');
          ok.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      } catch (ex) {
        err.textContent = 'Network error — please try again.';
        err.hidden = false;
      } finally {
        btn.disabled = false;
        btn.textContent = 'Request reservation';
      }
    });

    const lookupBtn = $('#resLookupBtn');
    if (lookupBtn) {
      lookupBtn.addEventListener('click', async () => {
        const err = $('#resLookupError');
        const box = $('#resLookupResults');
        err.hidden = true;
        box.innerHTML = '<p class="muted">Searching…</p>';
        try {
          const res = await fetch('/api/reservations/lookup?phone=' + encodeURIComponent($('#resLookupPhone').value.trim()));
          const d = await res.json();
          if (!d.ok) { err.textContent = d.error; err.hidden = false; box.innerHTML = ''; return; }
          if (!d.reservations.length) { box.innerHTML = '<p class="muted">No reservations found for that number.</p>'; return; }
          box.innerHTML = d.reservations.map((r) => `
            <div class="res-line">
              <div>
                <strong>${r.party_size} guests</strong>
                <br><small class="muted">${r.when_h}${r.table_number ? ' · Table ' + r.table_number : ' · table pending'}</small>
              </div>
              <span class="pill-res pill-res-${r.status}">${r.status}</span>
            </div>`).join('');
        } catch (ex) {
          err.textContent = 'Could not reach the server — try again.';
          err.hidden = false;
          box.innerHTML = '';
        }
      });
      $('#resLookupPhone').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') { e.preventDefault(); lookupBtn.click(); }
      });
    }
  }
})();
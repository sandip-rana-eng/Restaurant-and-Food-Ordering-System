/* Admin console behaviours */
window.SaffronAdmin = (function () {
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (m) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  }
  function money(n) {
    return '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 });
  }
  function fmtTs(s) {
    if (!s) return '—';
    try {
      const [d, t] = s.split(' ');
      const [, M, D] = d.split('-');
      let [h, m] = t.split(':').map(Number);
      const ap = h >= 12 ? 'PM' : 'AM';
      h = h % 12 || 12;
      const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      return `${+D} ${months[+M - 1]} ${h}:${String(m).padStart(2, '0')} ${ap}`;
    } catch (e) { return s; }
  }

  let toastTimer;
  function toast(msg, isErr) {
    const t = $('#toast');
    if (!t) return;
    t.textContent = msg;
    t.hidden = false;
    t.classList.toggle('error', !!isErr);
    requestAnimationFrame(() => t.classList.add('show'));
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      t.classList.remove('show');
      setTimeout(() => { t.hidden = true; }, 300);
    }, 2600);
  }

  async function send(url, method, body) {
    try {
      const res = await fetch(url, {
        method: method || 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || data.ok === false) {
        toast(data.error || 'Request failed (' + res.status + ')', true);
        return null;
      }
      return data;
    } catch (e) {
      toast('Network error — please retry', true);
      return null;
    }
  }

  /* ---------- modal ---------- */
  function openModal(html) {
    $('#modalBody').innerHTML = html;
    $('#modalOverlay').hidden = false;
    document.body.style.overflow = 'hidden';
  }
  function closeModal() {
    $('#modalOverlay').hidden = true;
    $('#modalBody').innerHTML = '';
    document.body.style.overflow = '';
  }

  /* ---------- order detail ---------- */
  const STATUS_FLOW = ['pending', 'confirmed', 'preparing', 'ready', 'out_for_delivery', 'completed', 'cancelled'];
  const TYPE_ICON = { delivery: '🛵', pickup: '🥡', 'dine-in': '🍽️' };

  function orderHtml(d) {
    const o = d.order;
    const labels = d.status_labels || {};
    const items = (d.items || []).map((i) =>
      `<li><span>${i.quantity}× ${esc(i.name)}</span><strong>${money(i.price * i.quantity)}</strong></li>`).join('');
    const del = d.delivery;
    return `
      <h2>Order #${o.id} <span class="pill pill-${o.status}">${esc(labels[o.status] || o.status)}</span></h2>
      <div class="od-grid">
        <div class="od-box"><h4>Customer</h4>
          <strong>${esc(o.customer_name)}</strong><br>${esc(o.phone)}
          ${o.email ? '<br>' + esc(o.email) : ''}
        </div>
        <div class="od-box"><h4>${o.order_type === 'dine-in' ? 'Table' : o.order_type === 'delivery' ? 'Delivery' : 'Pickup'}</h4>
          ${o.order_type === 'dine-in' ? 'Table ' + esc(o.table_number || '—') :
            o.order_type === 'delivery' ? esc(o.delivery_address || '—') : 'Counter pickup'}
          <br><small class="muted">Placed ${fmtTs(o.created_at)} · updated ${fmtTs(o.updated_at)}</small>
        </div>
        <div class="od-box"><h4>Payment</h4>
          ${esc((o.payment_method || '').toUpperCase())} ·
          <span class="badge ${o.payment_status === 'paid' ? 'badge-green' : 'badge-amber'}">${esc(o.payment_status)}</span>
          <br><small class="muted">Total ${money(o.total)}</small>
        </div>
        <div class="od-box"><h4>${del ? 'Rider' : 'Kitchen notes'}</h4>
          ${del ? esc(del.driver_name) + '<br><small class="muted">' + esc(del.driver_phone || '') + ' · ' + esc(del.status) + '</small>'
            : (esc(o.notes) || '<span class="muted">none</span>')}
        </div>
      </div>
      <ul class="od-items">${items || '<li class="muted">No items</li>'}</ul>
      <div class="od-totals">
        <div><span>Subtotal</span><span>${money(o.subtotal)}</span></div>
        <div><span>GST (5%)</span><span>${money(o.tax)}</span></div>
        <div><span>Delivery fee</span><span>${o.delivery_fee ? money(o.delivery_fee) : '—'}</span></div>
        <div class="grand"><span>Total</span><span>${money(o.total)}</span></div>
      </div>
      <div class="od-status-row">
        ${STATUS_FLOW.map((s) => `<button class="btn btn-sm ${s === o.status ? 'btn-primary' : ''}"
            data-quick-status="${s}" data-order="${o.id}">${labels[s] || s}</button>`).join('')}
      </div>
      ${o.payment_status === 'unpaid' && o.status !== 'cancelled' ? `
        <div class="od-status-row">
          <button class="btn btn-green btn-sm" data-pay="${o.id}"
            data-url="/admin/api/orders/${o.id}/payment">Mark as paid</button>
        </div>` : ''}`;
  }

  async function loadOrder(id) {
    const d = await send('/admin/api/orders/' + id, 'GET');
    return d && d.ok ? d : null;
  }
  async function openOrderModal(id) {
    const d = await loadOrder(id);
    if (d) openModal(orderHtml(d));
  }
  async function renderOrderInto(el, id) {
    const d = await loadOrder(id);
    if (d) el.innerHTML = orderHtml(d);
    else el.innerHTML = '<p class="muted">Could not load this order.</p>';
  }

  /* ---------- forms in modals ---------- */
  function dishForm(item, categories) {
    const cats = categories.map((c) =>
      `<option value="${c.id}" ${item && item.category_id === c.id ? 'selected' : ''}>${esc(c.name)}</option>`).join('');
    return `
      <h2>${item ? 'Edit dish' : 'Add new dish'}</h2>
      <form id="dishForm" data-id="${item ? item.id : ''}">
        <label class="field"><span>Name *</span>
          <input name="name" required value="${item ? esc(item.name) : ''}" placeholder="Butter Chicken"></label>
        <div class="field-row">
          <label class="field"><span>Category *</span>
            <select name="category_id">${cats}</select></label>
          <label class="field"><span>Price ₹ *</span>
            <input name="price" type="number" step="1" min="1" required value="${item ? item.price : ''}"></label>
        </div>
        <label class="field"><span>Description</span>
          <textarea name="description" rows="2" placeholder="What makes it special…">${item ? esc(item.description) : ''}</textarea></label>
        <div class="field-row">
          <label class="field"><span>Prep time (min)</span>
            <input name="prep_time_min" type="number" min="1" max="120" value="${item ? item.prep_time_min : 15}"></label>
          <label class="field"><span>Image file (in /static/images)</span>
            <input name="image" value="${item && item.image ? esc(item.image) : ''}" placeholder="dish-biryani.jpg"></label>
        </div>
        <label class="field"><span><input type="checkbox" name="is_veg" ${!item || item.is_veg ? 'checked' : ''}> Vegetarian</span></label>
        <label class="field"><span><input type="checkbox" name="is_featured" ${item && item.is_featured ? 'checked' : ''}> Feature on homepage</span></label>
        <label class="field"><span><input type="checkbox" name="is_available" ${!item || item.is_available ? 'checked' : ''}> Available for ordering</span></label>
        <div class="form-actions">
          <button type="button" class="btn" data-modal-close>Cancel</button>
          <button type="submit" class="btn btn-primary">${item ? 'Save changes' : 'Create dish'}</button>
        </div>
      </form>`;
  }

  function invForm(item) {
    return `
      <h2>${item ? 'Edit ingredient' : 'Add ingredient'}</h2>
      <form id="invForm" data-id="${item ? item.id : ''}">
        <label class="field"><span>Name *</span>
          <input name="name" required value="${item ? esc(item.name) : ''}" placeholder="Paneer"></label>
        <div class="field-row">
          <label class="field"><span>Unit *</span>
            <input name="unit" required value="${item ? esc(item.unit) : 'kg'}"></label>
          <label class="field"><span>Quantity in stock *</span>
            <input name="quantity" type="number" step="0.1" min="0" required value="${item ? item.quantity : ''}"></label>
        </div>
        <div class="field-row">
          <label class="field"><span>Reorder level *</span>
            <input name="reorder_level" type="number" step="0.1" min="0" required value="${item ? item.reorder_level : ''}"></label>
          <label class="field"><span>Cost per unit ₹ *</span>
            <input name="cost_per_unit" type="number" step="0.01" min="0" required value="${item ? item.cost_per_unit : ''}"></label>
        </div>
        <label class="field"><span>Supplier</span>
          <input name="supplier" value="${item ? esc(item.supplier || '') : ''}" placeholder="Kolkata Dairy Co."></label>
        <div class="form-actions">
          <button type="button" class="btn" data-modal-close>Cancel</button>
          <button type="submit" class="btn btn-primary">${item ? 'Save' : 'Add item'}</button>
        </div>
      </form>`;
  }

  function resFormModal(tables) {
    const opts = tables.map((t) =>
      `<option value="${t.id}">Table ${t.number} · ${t.seats} seats · ${esc(t.zone)}</option>`).join('');
    const today = new Date();
    const iso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
    return `
      <h2>New reservation</h2>
      <form id="newResForm">
        <div class="field-row">
          <label class="field"><span>Guest name *</span><input name="name" required></label>
          <label class="field"><span>Phone *</span><input name="phone" required maxlength="12" placeholder="10-digit"></label>
        </div>
        <div class="field-row">
          <label class="field"><span>Party size *</span>
            <select name="party_size">${Array.from({ length: 20 }, (_, i) =>
              `<option value="${i + 1}" ${i + 1 === 2 ? 'selected' : ''}>${i + 1}</option>`).join('')}</select></label>
          <label class="field"><span>Table (optional)</span>
            <select name="table_id"><option value="">Auto-assign</option>${opts}</select></label>
        </div>
        <div class="field-row">
          <label class="field"><span>Date *</span><input type="date" name="date" required min="${iso}" value="${iso}"></label>
          <label class="field"><span>Time *</span>
            <select name="time">${Array.from({ length: 24 }, (_, i) => {
              const h = 11 + Math.floor(i / 2);
              if (h > 22) return '';
              const mm = i % 2 ? '30' : '00';
              const ap = h >= 12 ? 'PM' : 'AM';
              const hh = h > 12 ? h - 12 : h;
              return `<option value="${String(h).padStart(2, '0')}:${mm}">${hh}:${mm} ${ap}</option>`;
            }).join('')}</select></label>
        </div>
        <label class="field"><span>Notes</span><input name="notes" placeholder="Window table, birthday…"></label>
        <div class="form-actions">
          <button type="button" class="btn" data-modal-close>Cancel</button>
          <button type="submit" class="btn btn-primary">Create reservation</button>
        </div>
      </form>`;
  }

  function restockModal(item, url) {
    return `
      <h2>Restock · ${esc(item.name)}</h2>
      <form id="restockForm" data-url="${url}">
        <p class="muted">Current stock: <strong>${item.quantity} ${esc(item.unit)}</strong>
          · reorder level ${item.reorder_level} ${esc(item.unit)}</p>
        <label class="field"><span>Quantity to add (${esc(item.unit)}) *</span>
          <input name="amount" type="number" step="0.1" min="0.1" required value="${Math.max(1, item.reorder_level)}"></label>
        <div class="form-actions">
          <button type="button" class="btn" data-modal-close>Cancel</button>
          <button type="submit" class="btn btn-green">Add stock</button>
        </div>
      </form>`;
  }

  function customerHtml(d) {
    const c = d.customer;
    const labels = d.status_labels || {};
    return `
      <h2>${esc(c.name)}</h2>
      <div class="od-grid">
        <div class="od-box"><h4>Contact</h4>${esc(c.phone)}<br>${esc(c.email || 'no email')}</div>
        <div class="od-box"><h4>Address</h4>${esc(c.address || '—')}</div>
        <div class="od-box"><h4>Customer since</h4>${fmtTs(c.created_at)}</div>
        <div class="od-box"><h4>Total orders</h4>${(d.orders || []).length}</div>
      </div>
      <h4 style="margin:.9rem 0 .4rem;font-size:.8rem;text-transform:uppercase;color:var(--muted)">Order history</h4>
      <ul class="od-items">
        ${(d.orders || []).map((o) => `
          <li><span>#${o.id} · ${esc(labels[o.status] || o.status)} · <small class="muted">${fmtTs(o.created_at)}</small></span>
            <strong>${money(o.total)}</strong></li>`).join('') || '<li class="muted">No orders yet</li>'}
      </ul>
      <h4 style="margin:.9rem 0 .4rem;font-size:.8rem;text-transform:uppercase;color:var(--muted)">Reservations</h4>
      <ul class="od-items">
        ${(d.reservations || []).map((r) => `
          <li><span>${esc(r.when_h || r.reserved_at)} · ${r.party_size} pax</span>
            <strong>${esc(r.status)}</strong></li>`).join('') || '<li class="muted">No reservations</li>'}
      </ul>`;
  }

  /* ---------- delegated events ---------- */
  document.addEventListener('click', async (e) => {
    if (e.target.closest('[data-modal-close]') || e.target.id === 'modalOverlay') { closeModal(); return; }

    const openOrder = e.target.closest('[data-order-open]');
    if (openOrder) { openOrderModal(+openOrder.dataset.orderOpen); return; }

    const openCust = e.target.closest('[data-cust-open]');
    if (openCust) {
      const d = await send('/admin/api/customers/' + openCust.dataset.custOpen, 'GET');
      if (d && d.ok) openModal(customerHtml(d));
      return;
    }

    const pay = e.target.closest('[data-pay]');
    if (pay) {
      const d = await send(pay.dataset.url, 'POST', { payment_status: 'paid' });
      if (d && d.ok) {
        toast('Payment marked as paid ✓');
        if (!$('#modalOverlay').hidden) {
          const nd = await loadOrder(+pay.dataset.pay);
          if (nd) $('#modalBody').innerHTML = orderHtml(nd);
        } else setTimeout(() => location.reload(), 600);
      }
      return;
    }

    const quick = e.target.closest('[data-quick-status]');
    if (quick) {
      const d = await send('/admin/api/orders/' + quick.dataset.order + '/status', 'POST', { status: quick.dataset.quickStatus });
      if (d && d.ok) {
        toast('Status → ' + quick.dataset.quickStatus.replace('_', ' '));
        const id = quick.dataset.order;
        if ($('#modalOverlay').hidden === false) {
          const nd = await loadOrder(id);
          if (nd) $('#modalBody').innerHTML = orderHtml(nd);
        } else location.reload();
      }
      return;
    }

    const resBtn = e.target.closest('[data-res]');
    if (resBtn) {
      const d = await send(resBtn.dataset.url, 'POST', { status: resBtn.dataset.next });
      if (d && d.ok) { toast('Reservation ' + d.status); setTimeout(() => location.reload(), 500); }
      return;
    }

    const tblBtn = e.target.closest('[data-tbl]');
    if (tblBtn) {
      const d = await send(tblBtn.dataset.url, 'POST', { status: tblBtn.dataset.next });
      if (d && d.ok) { toast('Table updated'); setTimeout(() => location.reload(), 450); }
      return;
    }

    const delTbl = e.target.closest('[data-del-table]');
    if (delTbl) {
      if (!confirm('Delete this table?')) return;
      const d = await send(delTbl.dataset.url, 'DELETE');
      if (d && d.ok) { toast('Table deleted'); setTimeout(() => location.reload(), 450); }
      return;
    }

    const assign = e.target.closest('[data-assign]');
    if (assign) {
      const row = assign.closest('tr');
      const sel = $('.driver-select', row);
      const d = await send('/admin/api/deliveries/assign', 'POST', {
        order_id: +assign.dataset.assign, driver: sel.value,
      });
      if (d && d.ok) { toast('Rider assigned — order is out for delivery 🛵'); setTimeout(() => location.reload(), 600); }
      return;
    }

    const delStatus = e.target.closest('[data-del-status]');
    if (delStatus) {
      const d = await send(delStatus.dataset.url, 'POST', { status: delStatus.dataset.next });
      if (d && d.ok) {
        toast(d.status === 'delivered' ? 'Delivered — order completed ✓' : 'Updated: ' + d.status.replace('_', ' '));
        setTimeout(() => location.reload(), 600);
      }
      return;
    }

    const restock = e.target.closest('[data-restock]');
    if (restock) {
      const items = JSON.parse($('#invPage').dataset.items || '[]');
      const item = items.find((i) => i.id === +restock.dataset.restock);
      if (item) openModal(restockModal(item, restock.dataset.url));
      return;
    }

    const editInv = e.target.closest('[data-edit-inv]');
    if (editInv) {
      const items = JSON.parse($('#invPage').dataset.items || '[]');
      const item = items.find((i) => i.id === +editInv.dataset.editInv);
      if (item) openModal(invForm(item));
      return;
    }

    const delInv = e.target.closest('[data-del-inv]');
    if (delInv) {
      if (!confirm('Delete this ingredient?')) return;
      const d = await send(delInv.dataset.delInv, 'DELETE');
      if (d && d.ok) { toast('Ingredient deleted'); setTimeout(() => location.reload(), 450); }
      return;
    }

    const addDish = e.target.closest('#addDishBtn');
    if (addDish) {
      const cats = JSON.parse($('#menuPage').dataset.categories || '[]');
      openModal(dishForm(null, cats));
      return;
    }

    const editDish = e.target.closest('[data-edit-dish]');
    if (editDish) {
      const cats = JSON.parse($('#menuPage').dataset.categories || '[]');
      const items = JSON.parse($('#menuPage').dataset.items || '[]');
      const item = items.find((i) => i.id === +editDish.dataset.editDish);
      if (item) openModal(dishForm(item, cats));
      return;
    }

    const delDish = e.target.closest('[data-del-dish]');
    if (delDish) {
      if (!confirm('Delete this dish? (It will be archived if it has past orders.)')) return;
      const d = await send('/admin/api/menu/' + delDish.dataset.delDish, 'DELETE');
      if (d && d.ok) {
        toast(d.message || (d.archived ? 'Archived' : 'Dish deleted'));
        setTimeout(() => location.reload(), 700);
      }
      return;
    }

    const addRes = e.target.closest('#addResBtn');
    if (addRes) {
      openModal(resFormModal(JSON.parse(addRes.dataset.tables || '[]')));
      return;
    }

    const addInv = e.target.closest('#addInvBtn');
    if (addInv) { openModal(invForm(null)); return; }
  });

  /* ---------- change events ---------- */
  document.addEventListener('focus', (e) => {
    const s = e.target.closest && e.target.closest('.status-select');
    if (s) s.dataset.prev = s.value;
  }, true);

  document.addEventListener('change', async (e) => {
    const sel = e.target.closest('.status-select');
    if (sel) {
      const d = await send(sel.dataset.url, 'POST', { status: sel.value });
      if (d && d.ok) {
        toast('Order status → ' + sel.options[sel.selectedIndex].text);
        const row = sel.closest('tr');
        const pill = row && row.querySelector('.pill');
        if (pill) { pill.className = 'pill pill-' + sel.value; pill.textContent = sel.options[sel.selectedIndex].text; }
      } else if (sel.dataset.prev) sel.value = sel.dataset.prev;
      return;
    }
    const toggle = e.target.closest('.avail-toggle');
    if (toggle) {
      const d = await send(toggle.dataset.url, 'POST');
      if (d && d.ok) {
        const card = toggle.closest('.item-card');
        if (card) card.classList.toggle('off', !d.is_available);
        toast(d.is_available ? 'Dish is available ✓' : 'Dish marked unavailable');
      } else {
        toggle.checked = !toggle.checked;
      }
    }
  });

  /* ---------- form submissions ---------- */
  document.addEventListener('submit', async (e) => {
    const f = e.target;

    if (f.id === 'addTableForm') {
      e.preventDefault();
      const fd = new FormData(f);
      const d = await send('/admin/api/tables', 'POST', {
        number: +fd.get('number'), seats: +fd.get('seats'), zone: fd.get('zone'),
      });
      if (d && d.ok) { toast('Table added'); setTimeout(() => location.reload(), 450); }
      return;
    }

    if (f.id === 'dishForm') {
      e.preventDefault();
      const fd = new FormData(f);
      const id = f.dataset.id;
      const body = {
        name: fd.get('name'), category_id: +fd.get('category_id'), price: +fd.get('price'),
        description: fd.get('description'), prep_time_min: +fd.get('prep_time_min') || 15,
        image: fd.get('image'), is_veg: fd.has('is_veg'), is_featured: fd.has('is_featured'),
        is_available: fd.has('is_available'),
      };
      const d = id ? await send('/admin/api/menu/' + id, 'PUT', body) : await send('/admin/api/menu', 'POST', body);
      if (d && d.ok) { toast(id ? 'Dish updated ✓' : 'Dish created ✓'); closeModal(); setTimeout(() => location.reload(), 500); }
      return;
    }

    if (f.id === 'invForm') {
      e.preventDefault();
      const fd = new FormData(f);
      const id = f.dataset.id;
      const body = {
        name: fd.get('name'), unit: fd.get('unit'), quantity: +fd.get('quantity'),
        reorder_level: +fd.get('reorder_level'), cost_per_unit: +fd.get('cost_per_unit'),
        supplier: fd.get('supplier'),
      };
      const d = id ? await send('/admin/api/inventory/' + id, 'PUT', body) : await send('/admin/api/inventory', 'POST', body);
      if (d && d.ok) { toast(id ? 'Ingredient updated ✓' : 'Ingredient added ✓'); closeModal(); setTimeout(() => location.reload(), 500); }
      return;
    }

    if (f.id === 'restockForm') {
      e.preventDefault();
      const fd = new FormData(f);
      const d = await send(f.dataset.url, 'POST', { amount: +fd.get('amount') });
      if (d && d.ok) { toast('Stock updated → ' + d.quantity); closeModal(); setTimeout(() => location.reload(), 500); }
      return;
    }

    if (f.id === 'newResForm') {
      e.preventDefault();
      const fd = new FormData(f);
      const d = await send('/admin/api/reservations', 'POST', {
        name: fd.get('name'), phone: fd.get('phone'), party_size: +fd.get('party_size'),
        date: fd.get('date'), time: fd.get('time'),
        table_id: fd.get('table_id') || null, notes: fd.get('notes'),
      });
      if (d && d.ok) { toast('Reservation created ✓'); closeModal(); setTimeout(() => location.reload(), 500); }
      return;
    }
  });

  /* ---------- sidebar ---------- */
  const sideToggle = $('#sideToggle');
  if (sideToggle) sideToggle.addEventListener('click', () => $('#sidebar').classList.toggle('open'));

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !$('#modalOverlay').hidden) closeModal();
  });

  return { toast, openOrderModal, renderOrderInto, esc, money, fmtTs };
})();
/* Cart state + drawer + toast for The Saffron Table */
(function () {
  const KEY = 'saffron_cart';
  const $ = (s) => document.querySelector(s);

  function get() { try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch (e) { return []; } }
  function save(c) {
    localStorage.setItem(KEY, JSON.stringify(c));
    document.dispatchEvent(new CustomEvent('cart-updated'));
    render();
  }
  function money(n) {
    return '₹' + Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 });
  }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
  }
  function add(item) {
    const c = get();
    const ex = c.find((x) => x.id === item.id);
    if (ex) ex.qty = Math.min(20, ex.qty + 1);
    else c.push(Object.assign({}, item, { qty: 1 }));
    save(c);
    showToast(esc(item.name) + ' added to cart 🛒');
  }
  function setQty(id, q) {
    const c = get();
    const it = c.find((x) => x.id === id);
    if (!it) return;
    it.qty = q;
    save(c.filter((x) => x.qty > 0));
  }
  function removeItem(id) { save(get().filter((x) => x.id !== id)); }
  function clear() { save([]); }
  function subtotal() { return get().reduce((s, x) => s + x.price * x.qty, 0); }
  function count() { return get().reduce((s, x) => s + x.qty, 0); }

  function render() {
    const c = get();
    const badge = $('#cartCount');
    if (badge) {
      badge.textContent = count();
      badge.style.display = count() ? 'grid' : 'none';
    }
    const list = $('#cartItems');
    if (!list) return;
    if (!c.length) {
      list.innerHTML = '<div class="cart-empty">Your cart is empty.<br><br>🌿<br><br>Browse the menu and add something delicious.</div>';
    } else {
      list.innerHTML = c.map((x) => `
        <div class="cart-line">
          <span class="cart-line-name">${esc(x.name)}</span>
          <span class="cart-line-price">${money(x.price * x.qty)}</span>
          <div class="qty-ctrl">
            <button type="button" data-dec="${x.id}" aria-label="Decrease">−</button>
            <span>${x.qty}</span>
            <button type="button" data-inc="${x.id}" aria-label="Increase">+</button>
          </div>
          <button class="rm" type="button" data-rm="${x.id}">remove</button>
        </div>`).join('');
    }
    const st = $('#cartSubtotal');
    if (st) st.textContent = money(subtotal());
  }

  function openDrawer(on) {
    const d = $('#cartDrawer'), o = $('#drawerOverlay');
    if (!d) return;
    d.classList.toggle('open', on);
    d.setAttribute('aria-hidden', on ? 'false' : 'true');
    o.hidden = !on;
  }

  let toastTimer;
  function showToast(msg, isErr) {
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

  document.addEventListener('click', (e) => {
    const addBtn = e.target.closest('[data-add]');
    if (addBtn) {
      add({
        id: +addBtn.dataset.id,
        name: addBtn.dataset.name,
        price: +addBtn.dataset.price,
        veg: addBtn.dataset.veg === '1',
        img: addBtn.dataset.img || null,
      });
      return;
    }
    const inc = e.target.closest('[data-inc]');
    if (inc) { const it = get().find((x) => x.id === +inc.dataset.inc); if (it) setQty(it.id, it.qty + 1); return; }
    const dec = e.target.closest('[data-dec]');
    if (dec) { const it = get().find((x) => x.id === +dec.dataset.dec); if (it) setQty(it.id, it.qty - 1); return; }
    const rm = e.target.closest('[data-rm]');
    if (rm) { removeItem(+rm.dataset.rm); return; }
    if (e.target.closest('#cartBtn')) { openDrawer(true); return; }
    if (e.target.closest('#cartClose') || e.target.closest('#drawerOverlay')) { openDrawer(false); return; }
  });

  const navToggle = $('#navToggle');
  if (navToggle) navToggle.addEventListener('click', () => $('#mainNav').classList.toggle('open'));

  window.SaffronCart = { get, save, add, setQty, remove: removeItem, clear, subtotal, count, money, esc };
  window.showToast = showToast;
  render();
})();
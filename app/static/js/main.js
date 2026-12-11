// ============================================================================
// SHOEX Client-Side Interactive Engine (Zero API Keys stored in client JS)
// Handles:
//  1. Sticky header scroll elevation
//  2. Mobile navigation & filter drawer toggle
//  3. PDP Interactive Image Gallery thumbnail switching
//  4. PDP Interactive Size & Color Variant Pill selector + stock validation
//  5. Quantity Stepper (+/-) controls
//  6. Admin Quick Search table filtering
// ============================================================================

document.addEventListener("DOMContentLoaded", () => {
  // 1. Sticky Header Scroll Elevation
  const header = document.querySelector(".store-header");
  if (header) {
    const onScroll = () => {
      if (window.scrollY > 12) {
        header.classList.add("is-scrolled");
      } else {
        header.classList.remove("is-scrolled");
      }
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  // 2. Mobile Navigation Drawer
  const mobileBtn = document.getElementById("mobile-menu-toggle");
  const mobileDrawer = document.getElementById("mobile-nav-drawer");
  if (mobileBtn && mobileDrawer) {
    mobileBtn.addEventListener("click", () => {
      const expanded = mobileDrawer.classList.toggle("is-open");
      mobileBtn.setAttribute("aria-expanded", String(expanded));
    });
  }

  // 3. PDP Image Gallery Switcher
  const mainImg = document.getElementById("pdp-main-image");
  const thumbBtns = document.querySelectorAll(".pdp-thumb-btn");
  if (mainImg && thumbBtns.length > 0) {
    thumbBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const src = btn.getAttribute("data-src");
        if (src) {
          mainImg.src = src;
          thumbBtns.forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
        }
      });
    });
  }

  // 4. PDP Interactive Variant Pills + Hidden Select Synchronization
  const variantSelect = document.getElementById("variant-select");
  const variantPills = document.querySelectorAll(".variant-pill");
  const stockDisplay = document.getElementById("variant-stock-display");
  const priceDisplay = document.getElementById("variant-price-display");
  const skuDisplay = document.getElementById("variant-sku-display");
  const qtyInput = document.getElementById("pdp-qty-input");

  const syncVariantUI = (variantId) => {
    if (!variantSelect) return;
    if (variantId) {
      variantSelect.value = variantId;
    }
    const opt = variantSelect.options[variantSelect.selectedIndex];
    if (!opt) return;

    const stock = parseInt(opt.getAttribute("data-stock") || "0", 10);
    const price = opt.getAttribute("data-price");
    const vsku = opt.getAttribute("data-vsku");

    if (stockDisplay) {
      stockDisplay.textContent = stock > 0 ? `Còn ${stock} đôi sẵn sàng giao ngay` : "Tạm hết hàng";
      stockDisplay.style.color = stock > 0 ? "var(--success)" : "var(--danger)";
    }
    if (priceDisplay && price) {
      priceDisplay.textContent = price;
    }
    if (skuDisplay && vsku) {
      skuDisplay.textContent = vsku;
    }
    if (qtyInput && stock > 0) {
      qtyInput.max = String(stock);
      if (parseInt(qtyInput.value, 10) > stock) {
        qtyInput.value = String(stock);
      }
    }

    variantPills.forEach((pill) => {
      if (pill.getAttribute("data-variant-id") === variantSelect.value) {
        pill.classList.add("is-selected");
      } else {
        pill.classList.remove("is-selected");
      }
    });
  };

  if (variantPills.length > 0 && variantSelect) {
    variantPills.forEach((pill) => {
      pill.addEventListener("click", () => {
        if (pill.disabled) return;
        const vid = pill.getAttribute("data-variant-id");
        syncVariantUI(vid);
      });
    });
    variantSelect.addEventListener("change", () => syncVariantUI(variantSelect.value));
    syncVariantUI(variantSelect.value);
  }

  // 5. Quantity Stepper Buttons (+/-)
  document.querySelectorAll("[data-qty-step]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-target") || "pdp-qty-input";
      const input = document.getElementById(targetId);
      if (!input) return;
      const step = parseInt(btn.getAttribute("data-qty-step") || "0", 10);
      const min = parseInt(input.min || "1", 10);
      const max = parseInt(input.max || "99", 10);
      const current = parseInt(input.value || "1", 10);
      const next = Math.max(min, Math.min(max, current + step));
      input.value = String(next);
    });
  });

  // 6. Client-side Quick Search Filter for Admin Tables & Cards
  const tableSearchInput = document.getElementById("admin-table-search");
  if (tableSearchInput) {
    tableSearchInput.addEventListener("input", () => {
      const query = tableSearchInput.value.trim().toLowerCase();
      document.querySelectorAll("[data-searchable]").forEach((row) => {
        const text = (row.textContent || "").toLowerCase();
        row.style.display = !query || text.includes(query) ? "" : "none";
      });
    });
  }

  // 7. Safe POST Form Loading Feedback (prevents accidental double-submit while preserving submitter name=value)
  document.querySelectorAll('form[method="post"], form[method="POST"]').forEach((form) => {
    form.addEventListener("submit", (event) => {
      const submitter = event.submitter;
      if (!submitter || submitter.disabled) return;
      // Delay disable by one tick so browser serializes submitter name/value (e.g. buy_now=1, reclassify=1)
      window.setTimeout(() => {
        if (event.defaultPrevented) return;
        submitter.disabled = true;
        submitter.setAttribute("aria-busy", "true");
        submitter.style.opacity = "0.75";
        if (!submitter.dataset.origText) {
          submitter.dataset.origText = submitter.textContent || "";
        }
        submitter.textContent = "Đang xử lý...";
      }, 0);
    });
  });
});

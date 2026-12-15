// ============================================================================
// SHOEX Client-Side Interactive Engine (Zero API Keys stored in client JS)
// Handles:
//  1. Sticky header scroll elevation
//  2. Mobile navigation & filter drawer toggle
//  3. PDP Interactive Image Gallery thumbnail switching
//  4. PDP Interactive Size & Color Variant Pill selector + stock validation
//  5. Quantity Stepper (+/-) controls
//  6. Admin Quick Search table filtering
//  7. Scroll reveal, dismissible flashes, back-to-top (UI v2 "Electric Street")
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

  // 2b. Scroll Reveal Animations (progressive enhancement; content stays visible without JS)
  const revealEls = document.querySelectorAll(".reveal");
  if (revealEls.length > 0) {
    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-visible");
              io.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
      );
      revealEls.forEach((el) => io.observe(el));
    } else {
      revealEls.forEach((el) => el.classList.add("is-visible"));
    }
  }

  // 2c. Dismissible Flash Messages (auto-hide success toasts after 6s)
  document.querySelectorAll(".flash").forEach((flash) => {
    const close = document.createElement("button");
    close.type = "button";
    close.className = "flash-close";
    close.setAttribute("aria-label", "Đóng thông báo");
    close.textContent = "×";
    const dismiss = () => {
      flash.classList.add("is-leaving");
      window.setTimeout(() => flash.remove(), 300);
    };
    close.addEventListener("click", dismiss);
    flash.appendChild(close);
    if (flash.classList.contains("success")) {
      window.setTimeout(dismiss, 6000);
    }
  });

  // 2d. Back-to-top Button
  const backTop = document.querySelector(".back-to-top");
  if (backTop) {
    const toggleBackTop = () => backTop.classList.toggle("is-visible", window.scrollY > 600);
    window.addEventListener("scroll", toggleBackTop, { passive: true });
    toggleBackTop();
    backTop.addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
  }

  // 3. PDP Image Gallery Switcher (with fade transition) — thumbnails are rebuilt per color
  const mainImg = document.getElementById("pdp-main-image");
  const thumbsWrap = document.getElementById("pdp-thumbs");

  const swapMainImage = (src) => {
    if (!mainImg || !src || src === mainImg.getAttribute("src")) return;
    mainImg.classList.add("is-swapping");
    window.setTimeout(() => {
      mainImg.src = src;
      mainImg.classList.remove("is-swapping");
    }, 180);
  };

  if (mainImg && thumbsWrap) {
    thumbsWrap.addEventListener("click", (e) => {
      const btn = e.target.closest(".pdp-thumb-btn");
      if (!btn) return;
      swapMainImage(btn.getAttribute("data-src"));
      thumbsWrap.querySelectorAll(".pdp-thumb-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
    });
  }

  // 4. PDP separate Color + Size pickers -> hidden variant_id
  const variantDataEl = document.getElementById("pdp-variant-data");
  if (variantDataEl) {
    let data = { variants: [], gallery: {} };
    try {
      data = JSON.parse(variantDataEl.textContent || "{}");
    } catch (err) {
      data = { variants: [], gallery: {} };
    }
    const variants = data.variants || [];
    const gallery = data.gallery || {};
    const form = variantDataEl.closest("form");
    const variantInput = document.getElementById("pdp-variant-id");
    const swatches = document.querySelectorAll(".color-swatch");
    const sizePills = document.querySelectorAll(".size-pill");
    const colorName = document.getElementById("pdp-color-name");
    const colorTag = document.getElementById("pdp-color-tag");
    const sizeName = document.getElementById("pdp-size-name");
    const sizeError = document.getElementById("pdp-size-error");
    const stockDisplay = document.getElementById("variant-stock-display");
    const priceDisplay = document.getElementById("variant-price-display");
    const skuDisplay = document.getElementById("variant-sku-display");
    const qtyInput = document.getElementById("pdp-qty-input");
    const defaultPrice = priceDisplay ? priceDisplay.textContent.trim() : "";
    const defaultSku = skuDisplay ? skuDisplay.textContent.trim() : "";

    const firstSelected = document.querySelector(".color-swatch.is-selected") || swatches[0];
    let selectedColor = firstSelected ? firstSelected.getAttribute("data-color") : null;
    let selectedSize = null;

    const findVariant = (color, size) =>
      variants.find((v) => v.color === color && v.size === size) || null;

    const renderGallery = (color) => {
      const urls = gallery[color];
      if (!urls || !urls.length || !thumbsWrap) return;
      swapMainImage(urls[0]);
      if (mainImg) mainImg.alt = mainImg.alt.replace(/ - màu .*$/, "") + " - màu " + color;
      thumbsWrap.innerHTML = "";
      urls.forEach((url, i) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "pdp-thumb-btn" + (i === 0 ? " active" : "");
        btn.setAttribute("data-src", url);
        btn.setAttribute("aria-label", "Xem góc chụp " + (i + 1));
        const img = document.createElement("img");
        img.src = url;
        img.alt = color + " góc " + (i + 1);
        btn.appendChild(img);
        thumbsWrap.appendChild(btn);
      });
    };

    const render = () => {
      swatches.forEach((sw) => {
        const on = sw.getAttribute("data-color") === selectedColor;
        sw.classList.toggle("is-selected", on);
        sw.setAttribute("aria-checked", on ? "true" : "false");
      });
      if (colorName) colorName.textContent = selectedColor || "";
      if (colorTag) colorTag.textContent = selectedColor || "";

      sizePills.forEach((pill) => {
        const v = findVariant(selectedColor, pill.getAttribute("data-size"));
        const available = Boolean(v && v.stock > 0);
        pill.disabled = !available;
        pill.classList.toggle("is-out", !available);
        pill.title = !v ? "Màu này không có size " + pill.getAttribute("data-size") : (v.stock > 0 ? "Còn " + v.stock + " đôi" : "Size này tạm hết hàng");
        const on = available && pill.getAttribute("data-size") === selectedSize;
        pill.classList.toggle("is-selected", on);
        pill.setAttribute("aria-checked", on ? "true" : "false");
      });

      const v = selectedSize ? findVariant(selectedColor, selectedSize) : null;
      const valid = Boolean(v && v.stock > 0);
      if (variantInput) variantInput.value = valid ? String(v.id) : "";
      if (sizeName) sizeName.textContent = valid ? selectedSize : "Chưa chọn";
      if (priceDisplay) priceDisplay.textContent = valid ? v.price : defaultPrice;
      const mbbPrice = document.getElementById("mbb-price");
      const mbbSize = document.getElementById("mbb-size");
      if (mbbPrice) mbbPrice.textContent = valid ? v.price : defaultPrice;
      if (mbbSize) mbbSize.textContent = valid ? "Size " + selectedSize + " · " + selectedColor : "Chưa chọn size";
      if (skuDisplay) skuDisplay.textContent = valid ? v.sku : defaultSku;

      if (stockDisplay) {
        if (valid) {
          stockDisplay.textContent = v.stock <= 3 ? "Chỉ còn " + v.stock + " đôi!" : "Còn " + v.stock + " đôi";
          stockDisplay.style.color = v.stock <= 3 ? "var(--danger)" : "var(--success)";
        } else {
          const colorStock = variants.filter((x) => x.color === selectedColor).reduce((n, x) => n + Math.max(0, x.stock), 0);
          stockDisplay.textContent = colorStock > 0 ? "Màu này còn " + colorStock + " đôi" : "Màu này tạm hết hàng";
          stockDisplay.style.color = colorStock > 0 ? "var(--success)" : "var(--danger)";
        }
      }
      if (qtyInput && valid) {
        qtyInput.max = String(v.stock);
        if (parseInt(qtyInput.value, 10) > v.stock) qtyInput.value = String(v.stock);
      }
    };

    swatches.forEach((sw) => {
      sw.addEventListener("click", () => {
        const color = sw.getAttribute("data-color");
        if (color === selectedColor) return;
        selectedColor = color;
        // Keep the chosen size if the new color has it in stock, otherwise ask again
        const v = selectedSize ? findVariant(selectedColor, selectedSize) : null;
        if (!v || v.stock <= 0) selectedSize = null;
        renderGallery(color);
        render();
      });
    });

    sizePills.forEach((pill) => {
      pill.addEventListener("click", () => {
        if (pill.disabled) return;
        selectedSize = pill.getAttribute("data-size");
        if (sizeError) sizeError.hidden = true;
        render();
      });
    });

    // Auto-pick the size when the selected color has exactly one size in stock
    const inStockForColor = variants.filter((x) => x.color === selectedColor && x.stock > 0);
    if (inStockForColor.length === 1) selectedSize = inStockForColor[0].size;

    if (form) {
      form.addEventListener("submit", (e) => {
        if (variantInput && !variantInput.value) {
          e.preventDefault();
          if (sizeError) sizeError.hidden = false;
          const grid = document.querySelector(".size-pill-grid");
          if (grid) grid.scrollIntoView({ behavior: "smooth", block: "center" });
          if (grid) {
            grid.classList.remove("shake");
            void grid.offsetWidth;
            grid.classList.add("shake");
          }
        }
      });
    }

    render();

    // 4c. Size advisor: foot length + width + how this shoe fits (from buyers' reviews) -> suggested size
    const advisorBtn = document.getElementById("size-advisor-btn");
    const advisorResult = document.getElementById("size-advisor-result");
    const footLength = document.getElementById("foot-length");
    const footWidth = document.getElementById("foot-width");
    const fit = data.fit || { fit_adjust: 0, fit_reason: "", is_running: false };
    // upper bound of foot length (cm) for each EU size, from the size table on the page
    const SIZE_TABLE = [["38", 24.0], ["39", 24.5], ["40", 25.0], ["41", 26.0], ["42", 26.5], ["43", 27.5], ["44", 28.0]];
    if (advisorBtn && footLength && advisorResult) {
      const suggest = () => {
        const len = parseFloat(String(footLength.value).replace(",", "."));
        if (!len || len < 21 || len > 31) {
          advisorResult.hidden = false;
          advisorResult.className = "size-advisor-result is-error";
          advisorResult.textContent = "Nhập chiều dài bàn chân từ 21 đến 31 cm (đo từ gót tới đầu ngón dài nhất).";
          return;
        }
        let effective = len;
        const notes = [];
        if (fit.is_running) { effective += 0.4; notes.push("giày chạy bộ nên dư ~0.5 cm ở mũi"); }
        const width = parseInt(footWidth ? footWidth.value : "0", 10);
        if (width === 1) { effective += 0.3; notes.push("chân bè nên nới thêm"); }
        if (width === -1) { effective -= 0.2; }
        if (fit.fit_adjust === 1) { effective += 0.4; notes.push(fit.fit_reason); }
        if (fit.fit_adjust === -1) { effective -= 0.4; notes.push(fit.fit_reason); }
        if (len < 23.0 || effective > 28.6) {
          advisorResult.hidden = false;
          advisorResult.className = "size-advisor-result is-error";
          advisorResult.textContent = len < 23.0
            ? "Bàn chân " + len + " cm nhỏ hơn size nhỏ nhất (38 ≈ 23.5–24 cm) của mẫu này. Hãy gọi 1900 6868 để được tư vấn."
            : "Bàn chân " + len + " cm lớn hơn size lớn nhất (44 ≈ 27.6–28 cm) của mẫu này. Hãy gọi 1900 6868 để được tư vấn.";
          return;
        }
        let idx = SIZE_TABLE.findIndex(([, max]) => effective <= max);
        if (idx === -1) idx = SIZE_TABLE.length - 1;
        const size = SIZE_TABLE[idx][0];
        const nearEdge = SIZE_TABLE[idx][1] - effective < 0.15 && idx < SIZE_TABLE.length - 1;
        const alt = nearEdge ? SIZE_TABLE[idx + 1][0] : null;
        const v = findVariant(selectedColor, size);
        const inStock = Boolean(v && v.stock > 0);
        advisorResult.hidden = false;
        advisorResult.className = "size-advisor-result";
        advisorResult.innerHTML = "";
        const head = document.createElement("b");
        head.textContent = "Size phù hợp: " + size + (alt ? " (hoặc " + alt + ")" : "");
        advisorResult.appendChild(head);
        const detail = document.createElement("span");
        detail.textContent = (notes.length ? " — " + notes.join("; ") + ". " : " ") +
          (inStock ? "Đã chọn sẵn size " + size + " cho màu " + selectedColor + "." : "Màu " + selectedColor + " tạm hết size " + size + ", hãy thử màu khác.");
        advisorResult.appendChild(detail);
        if (inStock) {
          selectedSize = size;
          if (sizeError) sizeError.hidden = true;
          render();
        }
      };
      advisorBtn.addEventListener("click", suggest);
      footLength.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); suggest(); }
      });
    }
  }

  // 4b. Character counter for review comments (max 250)
  document.querySelectorAll("textarea[data-char-counter]").forEach((ta) => {
    const max = parseInt(ta.getAttribute("maxlength") || "0", 10);
    if (!max) return;
    const counter = document.createElement("small");
    counter.className = "char-counter";
    ta.insertAdjacentElement("afterend", counter);
    const update = () => {
      counter.textContent = ta.value.length + "/" + max;
      counter.classList.toggle("is-near", ta.value.length > max - 20);
    };
    ta.addEventListener("input", update);
    update();
  });

  // 4g. Review photo: client-side size check + preview before upload
  document.querySelectorAll("input[data-photo-preview]").forEach((inputEl) => {
    inputEl.addEventListener("change", () => {
      const file = inputEl.files && inputEl.files[0];
      let preview = inputEl.parentElement.querySelector(".review-photo-preview");
      if (!file) {
        if (preview) preview.remove();
        return;
      }
      if (file.size > 5 * 1024 * 1024) {
        alert("Ảnh tối đa 5 MB. Vui lòng chọn ảnh nhỏ hơn.");
        inputEl.value = "";
        if (preview) preview.remove();
        return;
      }
      if (!preview) {
        preview = document.createElement("img");
        preview.className = "review-photo-preview";
        preview.alt = "Xem trước ảnh";
        inputEl.insertAdjacentElement("afterend", preview);
      }
      preview.src = URL.createObjectURL(file);
    });
  });

  // 4f. Support chat widget (answers are rendered as text, never as HTML)
  const chatFab = document.querySelector(".chat-fab");
  const chatPanel = document.getElementById("chat-panel");
  if (chatFab && chatPanel) {
    const log = document.getElementById("chat-log");
    const form = document.getElementById("chat-form");
    const input = document.getElementById("chat-input");
    const suggestionsBox = document.getElementById("chat-suggestions");
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const STORE_KEY = "shoex-chat-v1";
    let history = [];
    try {
      history = JSON.parse(sessionStorage.getItem(STORE_KEY) || "[]");
    } catch (err) {
      history = [];
    }

    const el = (tag, cls, text) => {
      const node = document.createElement(tag);
      if (cls) node.className = cls;
      if (text != null) node.textContent = text;
      return node;
    };
    const scroll = () => { log.scrollTop = log.scrollHeight; };
    const save = () => sessionStorage.setItem(STORE_KEY, JSON.stringify(history.slice(-20)));

    const renderBot = (data) => {
      log.appendChild(el("div", "chat-msg bot", data.reply || ""));
      if (Array.isArray(data.products) && data.products.length) {
        const cards = el("div", "chat-cards");
        data.products.slice(0, 4).forEach((p) => {
          if (!p || typeof p.url !== "string" || !p.url.startsWith("/")) return;
          const a = el("a", "chat-card");
          a.href = p.url;
          const img = document.createElement("img");
          img.src = typeof p.image === "string" ? p.image : "";
          img.alt = "";
          img.loading = "lazy";
          const info = el("div");
          info.appendChild(el("b", null, p.name));
          info.appendChild(el("em", null, p.price));
          if (Array.isArray(p.sizes) && p.sizes.length) info.appendChild(el("span", null, " · Size " + p.sizes.join(", ")));
          a.appendChild(img);
          a.appendChild(info);
          cards.appendChild(a);
        });
        log.appendChild(cards);
      }
      if (Array.isArray(data.links) && data.links.length) {
        const links = el("div", "chat-links");
        data.links.forEach((l) => {
          if (!l || typeof l.url !== "string" || !l.url.startsWith("/")) return;
          const a = el("a", null, l.label);
          a.href = l.url;
          links.appendChild(a);
        });
        log.appendChild(links);
      }
      if (Number.isInteger(data.cart_count)) {
        document.querySelectorAll(".cart-badge").forEach((b) => { b.textContent = String(data.cart_count); });
      }
      renderSuggestions(data.suggestions);
      scroll();
    };

    const renderSuggestions = (items) => {
      suggestionsBox.innerHTML = "";
      (Array.isArray(items) ? items : []).slice(0, 4).forEach((text) => {
        const b = el("button", null, text);
        b.type = "button";
        b.addEventListener("click", () => send(text));
        suggestionsBox.appendChild(b);
      });
    };

    const restore = () => {
      log.innerHTML = "";
      if (!history.length) {
        renderBot({ reply: "Chào bạn 👋 Mình là trợ lý SHOEX. Bạn cần tìm giày, tư vấn size hay kiểm tra đơn hàng?",
          suggestions: ["Giày chạy bộ dưới 4 triệu", "Tư vấn size cho chân 25.5 cm", "Kiểm tra đơn hàng của tôi", "Mua Nike Vomero 17 size 42"] });
        return;
      }
      history.forEach((m) => {
        if (m.role === "user") log.appendChild(el("div", "chat-msg user", m.content));
        else renderBot(m.data || { reply: m.content });
      });
      renderSuggestions([]);
      scroll();
    };

    let busy = false;
    const send = async (text) => {
      const message = (text || "").trim().slice(0, 500);
      if (!message || busy) return;
      busy = true;
      log.appendChild(el("div", "chat-msg user", message));
      const typing = el("div", "chat-msg bot typing", "Đang trả lời…");
      log.appendChild(typing);
      renderSuggestions([]);
      scroll();
      const prior = history.slice(-8).map((m) => ({ role: m.role, content: m.content }));
      history.push({ role: "user", content: message });
      try {
        const resp = await fetch("/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrfMeta ? csrfMeta.content : "" },
          body: JSON.stringify({ message, history: prior }),
          credentials: "same-origin",
        });
        const data = await resp.json().catch(() => ({ reply: "Xin lỗi, có lỗi kết nối. Bạn thử lại nhé." }));
        typing.remove();
        renderBot(data);
        history.push({ role: "assistant", content: data.reply || "", data });
        save();
      } catch (err) {
        typing.remove();
        renderBot({ reply: "Không kết nối được tới SHOEX. Bạn kiểm tra mạng rồi thử lại nhé." });
      } finally {
        busy = false;
      }
    };

    chatFab.addEventListener("click", () => {
      const open = chatPanel.hidden;
      chatPanel.hidden = !open;
      chatFab.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) {
        if (!log.childElementCount) restore();
        input.focus();
      }
    });
    chatPanel.querySelector(".chat-close").addEventListener("click", () => {
      chatPanel.hidden = true;
      chatFab.setAttribute("aria-expanded", "false");
      chatFab.focus();
    });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const text = input.value;
      input.value = "";
      send(text);
    });
  }

  // 4e. Mobile: collapsible admin menu
  const adminToggle = document.querySelector(".admin-menu-toggle");
  const adminSidebar = document.getElementById("admin-sidebar");
  if (adminToggle && adminSidebar) {
    adminToggle.addEventListener("click", () => {
      const open = adminSidebar.classList.toggle("is-open");
      adminToggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // 4d. Mobile: collapsible catalogue filters
  const filterToggle = document.querySelector(".filter-toggle");
  const filterPanel = document.getElementById("catalog-filters");
  if (filterToggle && filterPanel) {
    filterToggle.addEventListener("click", () => {
      const open = filterPanel.classList.toggle("is-open");
      filterToggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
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

  // 8. Compare up to 3 shoes (kept in localStorage; the /compare page is rendered by the server)
  const COMPARE_KEY = "shoex-compare-v1";
  const COMPARE_MAX = 3;
  const readCompare = () => {
    try {
      const raw = JSON.parse(window.localStorage.getItem(COMPARE_KEY) || "[]");
      return Array.isArray(raw) ? raw.filter((x) => x && Number.isInteger(x.id)).slice(0, COMPARE_MAX) : [];
    } catch (_e) {
      return [];
    }
  };
  const writeCompare = (list) => {
    try { window.localStorage.setItem(COMPARE_KEY, JSON.stringify(list)); } catch (_e) { /* private mode */ }
  };
  const compareBar = document.getElementById("compare-bar");
  const renderCompareBar = () => {
    if (!compareBar) return;
    const list = readCompare();
    const path = window.location.pathname;
    const busyPage = path === "/compare" || path === "/cart" || path === "/checkout" || path.startsWith("/my-orders") || path.startsWith("/payment");
    compareBar.hidden = list.length === 0 || busyPage; // never cover the order / pay buttons
    const count = document.getElementById("compare-count");
    if (count) count.textContent = String(list.length);
    const go = document.getElementById("compare-go");
    if (go) go.setAttribute("href", "/compare?ids=" + list.map((x) => x.id).join(","));
  };
  document.querySelectorAll("[data-compare-add]").forEach((btn) => {
    const id = Number.parseInt(btn.getAttribute("data-compare-add") || "", 10);
    if (!Number.isInteger(id)) return;
    const sync = () => {
      const on = readCompare().some((x) => x.id === id);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.textContent = on ? "✓ Đang so sánh" : "⇄ So sánh";
    };
    sync();
    btn.addEventListener("click", () => {
      let list = readCompare();
      if (list.some((x) => x.id === id)) {
        list = list.filter((x) => x.id !== id);
      } else {
        if (list.length >= COMPARE_MAX) list = list.slice(1); // drop the oldest
        list.push({ id, name: (btn.getAttribute("data-compare-name") || "").slice(0, 80) });
      }
      writeCompare(list);
      sync();
      renderCompareBar();
    });
  });
  document.querySelectorAll("[data-compare-clear]").forEach((btn) => {
    btn.addEventListener("click", () => {
      writeCompare([]);
      renderCompareBar();
      if (window.location.pathname === "/compare") window.location.href = "/compare";
    });
  });
  renderCompareBar();

  // 9. Flash sale countdown (server renders the end time; the band simply hides when it is over)
  document.querySelectorAll("[data-countdown-to]").forEach((box) => {
    const end = new Date(box.getAttribute("data-countdown-to") || "").getTime();
    if (Number.isNaN(end)) return;
    const pad = (n) => String(n).padStart(2, "0");
    const tick = () => {
      const left = Math.max(0, Math.floor((end - Date.now()) / 1000));
      const parts = { d: Math.floor(left / 86400), h: Math.floor((left % 86400) / 3600), m: Math.floor((left % 3600) / 60), s: left % 60 };
      Object.entries(parts).forEach(([unit, value]) => {
        const el = box.querySelector(`[data-unit="${unit}"]`);
        if (el) el.textContent = unit === "d" ? String(value) : pad(value);
      });
      if (left === 0) {
        const band = box.closest(".flash-sale-band");
        if (band) band.hidden = true;
        return;
      }
      window.setTimeout(tick, 1000);
    };
    tick();
  });

  // 10. Live order status: poll the order's JSON status while the tab is visible; refresh the stepper on change
  const liveOrder = document.querySelector("[data-live-order]");
  if (liveOrder && window.fetch) {
    const orderId = liveOrder.getAttribute("data-live-order");
    let known = liveOrder.getAttribute("data-live-status");
    const note = liveOrder.querySelector(".live-status-note");
    const formDirty = () => Array.from(document.querySelectorAll("form textarea, form input[type=file]"))
      .some((el) => (el.value || "").length > 0) || (document.activeElement && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName));
    const poll = async () => {
      if (document.visibilityState !== "visible") return;
      try {
        const res = await fetch(`/my-orders/${encodeURIComponent(orderId)}/status`, { headers: { Accept: "application/json" }, credentials: "same-origin" });
        if (!res.ok) return;
        const data = await res.json();
        if (data.status && data.status !== known) {
          known = data.status;
          if (note) {
            note.hidden = false;
            note.textContent = `🔔 Đơn #${data.order_id} vừa cập nhật: ${data.status_label}`;
          }
          if (!formDirty()) window.setTimeout(() => window.location.reload(), 1500);
        }
      } catch (_e) { /* offline: try again next round */ }
    };
    window.setInterval(poll, 10000);
    document.addEventListener("visibilitychange", poll);
  }
});

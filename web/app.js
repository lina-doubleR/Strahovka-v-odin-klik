(() => {
  "use strict";

  const views = {
    catalog: document.getElementById("view-catalog"),
    policy: document.getElementById("view-policy"),
    myPolicies: document.getElementById("view-my-policies"),
    claim: document.getElementById("view-claim"),
    decision: document.getElementById("view-decision"),
  };

  const state = {
    products: [],
    store: { policies: [], claims: [] },
    currentPolicy: null,
    currentProduct: null,
    currentClaimPolicy: null,
    pendingClarifications: null,
  };

  const DEMO_SCENARIOS = {
    A: {
      covered: { damage: 20000, description: "Ноутбук случайно упал со стола, на экране появилась трещина." },
      sudden: { damage: 12000, description: "Потух экран ноутбука, он больше не включается и не реагирует на кнопки." },
      liquid: { damage: 15000, description: "Пролил чай на клавиатуру ноутбука, он перестал включаться." },
      need_info: { damage: 10000, description: "Ноутбук перестал работать после обычного использования дома." },
    },
    B: {
      covered: { damage: 12000, description: "Велосипед был повреждён при падении, погнулось колесо и поцарапана рама." },
      sudden: { damage: 12000, description: "Велосипед попал в ДТП: погнулось колесо и повредилась рама." },
      liquid: { damage: 8000, description: "Велосипед оставили у подъезда без присмотра, и его украли. В полицию я не обращался." },
      need_info: { damage: 10000, description: "С велосипедом что-то случилось на улице, он повреждён." },
    },
    C: {
      covered: { damage: 12000, description: "Смартфон случайно упал с кармана на асфальт, на экране появилась трещина." },
      sudden: { damage: 12000, description: "Потух экран смартфона, он не включается и не реагирует на кнопки." },
      liquid: { damage: 9000, description: "Попал под дождь, вода зашла в корпус смартфона, и он выключился." },
      need_info: { damage: 7000, description: "Смартфон перестал заряжаться после обычного использования." },
    },
    D: {
      covered: { damage: 4000, description: "Наушники случайно упали с полки, треснул корпус одной чаши." },
      sudden: { damage: 3500, description: "Пропал звук в наушниках: они не включаются сами по себе, без падения и влаги." },
      liquid: { damage: 3500, description: "Наушники намокли под дождём, после этого пропал звук в одном из них." },
      need_info: { damage: 2500, description: "Один наушник перестал воспроизводить звук без видимых повреждений." },
    },
    E: {
      covered: { damage: 12000, description: "Электросамокат случайно упал на бок, повредилось колесо и поцарапалась рама." },
      sudden: { damage: 9000, description: "Электросамокат перестал ехать: мотор не работает без внешних повреждений и влаги." },
      liquid: { damage: 9000, description: "Попал под сильный дождь, вода попала в электронный блок самоката." },
      need_info: { damage: 8000, description: "Самокат перестал ехать после обычной поездки по городу." },
    },
  };

  // ---------- Utilities ----------
  function fmtMoney(amount) {
    const n = Number(amount);
    if (!Number.isFinite(n)) return "—";
    return n.toLocaleString("ru-RU").replace(/\u00A0/g, " ") + " ₽";
  }

  function animateMoney(id, amount) {
    const el = document.getElementById(id);
    const target = Number(amount);
    if (!el || !Number.isFinite(target)) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      el.textContent = fmtMoney(target);
      return;
    }
    const duration = 650;
    const started = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - started) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = fmtMoney(Math.round(target * eased));
      if (t < 1) requestAnimationFrame(step);
    };
    el.textContent = fmtMoney(0);
    requestAnimationFrame(step);
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    const m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return String(iso);
    return `${m[3]}.${m[2]}.${m[1]}`;
  }

  function todayISO() {
    const d = new Date();
    const pad = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  }

  function daysBetween(isoA, isoB) {
    const a = new Date(isoA + "T00:00:00");
    const b = new Date(isoB + "T00:00:00");
    return Math.round((b - a) / 86400000);
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function setText(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  function showToast(message) {
    const el = document.getElementById("toast");
    el.textContent = message;
    el.classList.add("is-visible");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => el.classList.remove("is-visible"), 2600);
  }

  async function api(path, options = {}) {
    const opts = {
      headers: { "Accept": "application/json" },
      ...options,
    };
    if (opts.body && typeof opts.body !== "string") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    let res;
    try {
      res = await fetch(path, opts);
    } catch (e) {
      throw new Error("Не удалось связаться с сервером. Проверьте, что сервер запущен, и попробуйте ещё раз.");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || "Произошла ошибка. Попробуйте ещё раз.");
    }
    return data;
  }

  function showView(name) {
    Object.entries(views).forEach(([key, el]) => {
      if (key !== name) el.classList.remove("is-entering");
      el.hidden = key !== name;
    });
    const active = views[name];
    if (active) {
      // Повторный вход в тот же экран (например, другой полис) тоже анимируем.
      active.classList.remove("is-entering");
      void active.offsetWidth;
      active.classList.add("is-entering");
    }
    document.querySelectorAll(".nav-link[data-route]").forEach((link) => {
      const route = link.getAttribute("data-route");
      const active = (name === "catalog" && route === "catalog") ||
        ((name === "myPolicies" || name === "claim" || name === "decision") && route === "my-policies");
      link.classList.toggle("is-active", active);
    });
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  function verdictMeta(decision) {
    const map = {
      covered: { title: "Выплата возможна", className: "covered" },
      not_covered: { title: "В выплате отказано", className: "not_covered" },
      need_info: { title: "Нужны сведения", className: "need_info" },
      manual: { title: "Требуется ручная проверка", className: "manual" },
    };
    return map[decision] || { title: "Решение", className: "manual" };
  }

  function statusTitle(decision) {
    const map = {
      covered: "Выплата возможна",
      not_covered: "В выплате отказано",
      need_info: "Нужны сведения",
      manual: "Требуется ручная проверка",
    };
    return map[decision] || "Статус неизвестен";
  }
  // ---------- Catalog ----------
  async function loadCatalog() {
    showView("catalog");
    const list = document.getElementById("catalog-list");
    list.innerHTML = '<p class="loading-line">Загрузка товаров...</p>';
    try {
      const data = await api("/api/products");
      state.products = data.products || [];
      renderCatalog();
    } catch (e) {
      list.innerHTML = `<div class="empty-state"><p class="empty-title">Не удалось загрузить каталог</p><p>${escapeHtml(e.message)}</p></div>`;
      setText("catalog-subtitle", "Попробуйте обновить страницу.");
    }
  }

  function renderCatalog() {
    const list = document.getElementById("catalog-list");
    const products = state.products;
    const protectedCount = products.filter((p) => p.policy).length;
    setText("catalog-subtitle", `Доступна защита для ${protectedCount} ${pluralProducts(protectedCount)}`);

    list.innerHTML = products.map((p) => {
      const hasPolicy = !!p.policy;
      const badge = hasPolicy
        ? `<div class="product-badge"><span class="product-badge-dot"></span>Защита за ${fmtMoney(p.policy.price)}</div>`
        : `<div class="product-badge is-muted"><span class="product-badge-dot"></span>Полиса пока нет</div>`;
      const priceLine = hasPolicy
        ? `<p class="product-price"><span class="price-value">${fmtMoney(p.price)}</span></p>`
        : `<p class="product-price"><span class="price-value">${fmtMoney(p.price)}</span> <span class="product-note">· Полиса пока нет</span></p>`;
      const action = hasPolicy
        ? `<a class="btn btn-secondary" href="#/policy/${encodeURIComponent(p.policy.id)}/${encodeURIComponent(p.id)}">Посмотреть полис</a>`
        : `<button class="btn btn-secondary" type="button" disabled>Недоступно</button>`;
      return `
        <article class="product-card">
          <div class="product-main">
            ${badge}
            <h2 class="product-name">${escapeHtml(p.name)}</h2>
            ${priceLine}
          </div>
          <div class="product-action">${action}</div>
        </article>`;
    }).join("");
  }

  function pluralProducts(n) {
    const mod10 = n % 10;
    const mod100 = n % 100;
    if (mod10 === 1 && mod100 !== 11) return "товара";
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return "товаров";
    return "товаров";
  }

  // ---------- Policy detail ----------
  async function loadPolicy(policyId, productId) {
    showView("policy");
    resetWhatIf();
    setText("policy-title", "Загрузка...");
    setText("policy-product-name", "");
    setText("policy-product-line", "");
    document.getElementById("coverage-list").innerHTML = "";
    document.getElementById("exclusion-list").innerHTML = "";
    document.getElementById("clauses-list").innerHTML = "";
    document.getElementById("policy-explanation").innerHTML = '<p class="muted">Загружаем объяснение...</p>';
    document.getElementById("policy-explanation-fallback").hidden = true;
    setText("buy-price", "—");
    setText("buy-term", "—");
    setText("buy-limit", "—");
    setText("buy-deductible", "—");
    document.getElementById("issue-error").textContent = "";
    const issueBtn = document.getElementById("issue-btn");
    issueBtn.disabled = false;
    issueBtn.textContent = "Оформить демо-полис";

    try {
      const data = await api(`/api/policy?policy_id=${encodeURIComponent(policyId)}&product_id=${encodeURIComponent(productId)}`);
      state.currentPolicy = data.policy;
      state.currentProduct = data.product;
      renderPolicy(data.policy, data.product);
      loadExplanation(policyId);
    } catch (e) {
      document.getElementById("policy-explanation").innerHTML =
        `<div class="empty-state"><p class="empty-title">Не удалось загрузить полис</p><p>${escapeHtml(e.message)}</p></div>`;
    }
  }

  function renderPolicy(policy, product) {
    setText("policy-title", policy.name);
    const compatibleTypes = (policy.product_type_labels || []).join(", ");
    setText("policy-product-name", compatibleTypes ? `Подходит для: ${compatibleTypes}` : "Товар");
    setText("policy-product-line", product ? `${product.name} · ${fmtMoney(product.price)}` : "");
    setText("buy-price", fmtMoney(policy.price));
    setText("buy-term", `${policy.term_months} месяцев`);
    setText("buy-limit", fmtMoney(policy.limit));
    setText("buy-deductible", fmtMoney(policy.deductible));

    const coverages = policy.clauses.filter((c) => c.type === "coverage");
    const exclusions = policy.clauses.filter((c) => c.type === "exclusion");

    document.getElementById("coverage-list").innerHTML = coverages.map((c) => `<li>${escapeHtml(c.text)}</li>`).join("") || '<li class="muted">Нет данных</li>';
    document.getElementById("exclusion-list").innerHTML = exclusions.map((c) => `<li>${escapeHtml(c.text)}</li>`).join("") || '<li class="muted">Нет данных</li>';

    const typeLabels = { coverage: "покрытие", exclusion: "исключение", condition: "условие", limit: "лимит", term: "срок" };
    document.getElementById("clauses-list").innerHTML = policy.clauses.map((c) => `
      <li class="clause-item">
        <span class="clause-id">${escapeHtml(c.id)}</span>
        <span class="clause-text">${escapeHtml(c.text)} <span class="clause-type">${escapeHtml(typeLabels[c.type] || c.type)}</span></span>
      </li>
    `).join("");

    document.getElementById("full-terms").open = false;
  }

  async function loadExplanation(policyId) {
    const box = document.getElementById("policy-explanation");
    const fallback = document.getElementById("policy-explanation-fallback");
    try {
      const data = await api(`/api/explanation?policy_id=${encodeURIComponent(policyId)}`);
      if (data.explanation) {
        box.innerHTML = `<p>${escapeHtml(data.explanation)}</p>`;
        fallback.hidden = true;
      } else {
        box.innerHTML = `<p class="muted">Короткое объяснение недоступно.</p>`;
        fallback.hidden = false;
      }
    } catch (e) {
      box.innerHTML = `<p class="muted">Короткое объяснение сейчас недоступно.</p>`;
      fallback.hidden = false;
    }
  }
  // ---------- What-if ----------
  function resetWhatIf() {
    const form = document.getElementById("whatif-form");
    form.reset();
    document.getElementById("whatif-error").textContent = "";
    document.getElementById("whatif-result").innerHTML = "";
  }

  function renderVerdictCard(verdict) {
    const meta = verdictMeta(verdict.decision);
    const questions = (verdict.questions || []).filter(Boolean);
    const clause = verdict.clause_id && verdict.quote
      ? `<div class="verdict-clause">
           <p class="verdict-clause-meta">Пункт ${escapeHtml(verdict.clause_id)}</p>
           <p class="verdict-quote">«${escapeHtml(verdict.quote)}»</p>
         </div>`
      : "";
    const questionsHtml = questions.length
      ? `<ul class="verdict-questions">${questions.map((q) => `<li>${escapeHtml(q)}</li>`).join("")}</ul>`
      : "";
    return `
      <div class="verdict-card verdict-${meta.className}">
        <p class="verdict-title">${escapeHtml(meta.title)}</p>
        ${verdict.explanation ? `<p class="verdict-explanation">${escapeHtml(verdict.explanation)}</p>` : ""}
        ${clause}
        ${questionsHtml}
      </div>`;
  }

  async function handleWhatIfSubmit(e) {
    e.preventDefault();
    const input = document.getElementById("whatif-input");
    const errorEl = document.getElementById("whatif-error");
    const resultEl = document.getElementById("whatif-result");
    const btn = document.getElementById("whatif-submit");
    errorEl.textContent = "";
    resultEl.innerHTML = "";

    const situation = input.value.trim();
    if (situation.length < 10) {
      errorEl.textContent = "Опишите ситуацию подробнее (минимум 10 символов).";
      input.focus();
      return;
    }
    if (!state.currentPolicy) {
      errorEl.textContent = "Полис не загружен. Обновите страницу.";
      return;
    }

    btn.disabled = true;
    btn.textContent = "Проверяем...";
    try {
      const data = await api("/api/what-if", {
        method: "POST",
        body: { policy_id: state.currentPolicy.id, situation },
      });
      resultEl.innerHTML = renderVerdictCard(data.verdict);
    } catch (err) {
      errorEl.textContent = err.message;
    } finally {
      btn.disabled = false;
      btn.textContent = "Проверить ситуацию";
    }
  }

  // ---------- Demo payment and issue policy ----------
  function openPaymentModal() {
    if (!state.currentProduct || !state.currentPolicy) return;
    const modal = document.getElementById("payment-modal");
    setText("payment-product-name", `${state.currentProduct.name} · ${state.currentPolicy.name}`);
    setText("payment-total", fmtMoney(state.currentPolicy.price));
    document.getElementById("payment-error").textContent = "";
    document.getElementById("sbp-error").textContent = "";
    document.getElementById("payment-success").hidden = true;
    document.getElementById("card-payment-form").hidden = false;
    document.getElementById("sbp-payment-panel").hidden = true;
    document.getElementById("card-payment-form").reset();
    setPaymentMethod("card");
    modal.hidden = false;
    document.body.classList.add("payment-open");
    document.getElementById("demo-card-number").focus();
  }

  function closePaymentModal() {
    document.getElementById("payment-modal").hidden = true;
    document.body.classList.remove("payment-open");
  }

  function setPaymentMethod(method) {
    const cardSelected = method === "card";
    document.getElementById("pay-card-tab").classList.toggle("is-active", cardSelected);
    document.getElementById("pay-sbp-tab").classList.toggle("is-active", !cardSelected);
    document.getElementById("pay-card-tab").setAttribute("aria-selected", String(cardSelected));
    document.getElementById("pay-sbp-tab").setAttribute("aria-selected", String(!cardSelected));
    document.getElementById("card-payment-form").hidden = !cardSelected;
    document.getElementById("sbp-payment-panel").hidden = cardSelected;
  }

  async function completeDemoPayment() {
    if (!state.currentProduct) return;
    const cardForm = document.getElementById("card-payment-form");
    const sbpPanel = document.getElementById("sbp-payment-panel");
    const activeError = cardForm.hidden
      ? document.getElementById("sbp-error")
      : document.getElementById("payment-error");
    const submit = cardForm.hidden
      ? document.getElementById("sbp-pay-submit")
      : document.getElementById("card-pay-submit");
    activeError.textContent = "";
    submit.disabled = true;
    submit.textContent = "Обрабатываем демо-платёж...";
    try {
      // Данные карты остаются только в браузере и никогда не отправляются серверу.
      const data = await api("/api/issue", {
        method: "POST",
        body: { product_id: state.currentProduct.id },
      });
      document.getElementById("card-payment-form").hidden = true;
      sbpPanel.hidden = true;
      document.querySelector(".payment-methods").hidden = true;
      document.getElementById("payment-success").hidden = false;
      const number = data.policy_record && data.policy_record.number;
      setTimeout(() => {
        closePaymentModal();
        document.querySelector(".payment-methods").hidden = false;
        location.hash = `#/my-policies?issued=${encodeURIComponent(number || "")}`;
      }, 1100);
    } catch (err) {
      activeError.textContent = err.message;
      submit.disabled = false;
      submit.textContent = cardForm.hidden ? "Имитировать оплату через СБП" : "Оплатить демо-платёж";
    }
  }

  function handleIssue() {
    const errorEl = document.getElementById("issue-error");
    errorEl.textContent = "";
    if (!state.currentProduct || !state.currentPolicy) {
      errorEl.textContent = "Полис или товар не загружен. Обновите страницу.";
      return;
    }
    openPaymentModal();
  }

  function handleCardPaymentSubmit(event) {
    event.preventDefault();
    const number = document.getElementById("demo-card-number").value.replace(/\D/g, "");
    const name = document.getElementById("demo-card-name").value.trim();
    const expiry = document.getElementById("demo-card-expiry").value.trim();
    const cvc = document.getElementById("demo-card-cvc").value.trim();
    const error = document.getElementById("payment-error");
    error.textContent = "";
    if (!/^\d{16}$/.test(number)) {
      error.textContent = "Введите 16 цифр демонстрационного номера карты.";
      return;
    }
    if (name.length < 3) {
      error.textContent = "Введите имя владельца карты.";
      return;
    }
    if (!/^(0[1-9]|1[0-2])\/\d{2}$/.test(expiry)) {
      error.textContent = "Введите срок действия в формате ММ/ГГ.";
      return;
    }
    if (!/^\d{3}$/.test(cvc)) {
      error.textContent = "Введите 3 цифры CVC.";
      return;
    }
    completeDemoPayment();
  }

  function formatCardNumber(input) {
    const digits = input.value.replace(/\D/g, "").slice(0, 16);
    input.value = digits.replace(/(\d{4})(?=\d)/g, "$1 ");
  }

  function formatExpiry(input) {
    const digits = input.value.replace(/\D/g, "").slice(0, 4);
    input.value = digits.length > 2 ? `${digits.slice(0, 2)}/${digits.slice(2)}` : digits;
  }

  // ---------- My policies ----------
  async function loadMyPolicies(params) {
    showView("myPolicies");
    const list = document.getElementById("my-policies-list");
    const claimsList = document.getElementById("my-claims-list");
    const success = document.getElementById("issue-success");
    success.hidden = true;
    success.innerHTML = "";
    list.innerHTML = '<p class="loading-line">Загрузка...</p>';
    claimsList.innerHTML = "";

    try {
      const data = await api("/api/store");
      state.store = data;
      renderMyPolicies(data, params);
    } catch (e) {
      list.innerHTML = `<div class="empty-state"><p class="empty-title">Не удалось загрузить данные</p><p>${escapeHtml(e.message)}</p></div>`;
    }
  }

  function renderMyPolicies(data, params) {
    const list = document.getElementById("my-policies-list");
    const claimsList = document.getElementById("my-claims-list");
    const success = document.getElementById("issue-success");
    const policies = data.policies || [];
    const claims = data.claims || [];

    const issued = params && params.get("issued");
    if (issued) {
      const record = policies.find((p) => p.number === issued);
      if (record) {
        success.hidden = false;
        success.innerHTML = `<span class="banner-title">Полис ${escapeHtml(record.number)} оформлен</span> <span style="color:#4E6B5E">Действует до ${escapeHtml(fmtDate(record.end_date))}</span>`;
      }
    }

    if (!policies.length) {
      list.innerHTML = `
        <div class="empty-state">
          <p class="empty-title">У вас пока нет полисов</p>
          <p>Выберите товар в каталоге и оформите демо-полис.</p>
          <p style="margin-top:14px"><a class="btn btn-primary" href="#/catalog">Перейти в каталог</a></p>
        </div>`;
    } else {
      list.innerHTML = policies.slice().reverse().map((p) => `
        <article class="card policy-record-card">
          <div class="policy-record-main">
            <p class="policy-record-number">Полис ${escapeHtml(p.number)}</p>
            <h2 class="policy-record-title">${escapeHtml(p.product_name)}</h2>
            <p class="policy-record-meta">${escapeHtml(p.policy_name)} · до ${escapeHtml(fmtDate(p.end_date))}</p>
          </div>
          <div class="policy-record-actions">
            <a class="btn btn-secondary" href="#/claim/${encodeURIComponent(p.number)}">Подать заявление</a>
          </div>
        </article>
      `).join("");
    }

    if (!claims.length) {
      claimsList.innerHTML = `
        <div class="empty-state">
          <p>У вас пока нет заявлений.</p>
        </div>`;
    } else {
      claimsList.innerHTML = claims.slice().reverse().map((c) => {
        const v = c.verdict || {};
        const meta = verdictMeta(v.decision);
        const payout = c.payout ? ` · выплата ${fmtMoney(c.payout.payout)}` : "";
        return `
          <article class="card claim-record-card" data-claim-number="${escapeHtml(c.number)}" role="link" tabindex="0">
            <div class="claim-record-main">
              <p class="claim-record-title">Заявление ${escapeHtml(c.number)}</p>
              <p class="claim-record-meta">Полис ${escapeHtml(c.policy_number)} · ${escapeHtml(fmtDate(c.event_date))}${escapeHtml(payout)}</p>
            </div>
            <span class="claim-status status-${meta.className}">${escapeHtml(statusTitle(v.decision))}</span>
          </article>`;
      }).join("");

      claimsList.querySelectorAll("[data-claim-number]").forEach((el) => {
        const go = () => { location.hash = `#/decision/${encodeURIComponent(el.getAttribute("data-claim-number"))}`; };
        el.addEventListener("click", go);
        el.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); go(); } });
      });
    }
  }
  // ---------- Claim form ----------
  async function loadClaimForm(policyNumber) {
    showView("claim");
    clearClaimForm();
    setText("claim-policy-label", `Полис ${policyNumber}`);
    setText("claim-product-line", "Загрузка...");

    try {
      const data = await api("/api/store");
      state.store = data;
      const record = (data.policies || []).find((p) => p.number === policyNumber);
      if (!record) {
        setText("claim-product-line", "Полис не найден.");
        document.getElementById("claim-error").textContent = "Полис не найден. Вернитесь к списку полисов.";
        document.getElementById("claim-submit").disabled = true;
        return;
      }
      state.currentClaimPolicy = record;
      setText("claim-policy-label", `Полис ${record.number} · ${record.product_name}`);
      setText("claim-product-line", `${record.policy_name}`);
      document.getElementById("claim-submit").disabled = false;

      // Hints based on policy
      const docsHint = document.getElementById("claim-docs-hint");
      const deadlineHint = document.getElementById("claim-deadline-hint");
      if (record.policy_id === "B") {
        docsHint.textContent = "Фото повреждения, чек о покупке и подтверждение стоимости ремонта или суммы ущерба. Для кражи — справка из полиции.";
        deadlineHint.textContent = "Срок подачи — 30 календарных дней с момента события.";
      } else {
        docsHint.textContent = "Фото повреждения, чек о покупке и подтверждение стоимости ремонта или суммы ущерба.";
        deadlineHint.textContent = "Срок подачи — 30 календарных дней с момента обнаружения поломки.";
      }

      // default event date to today
      const eventDate = document.getElementById("claim-event-date");
      if (!eventDate.value) eventDate.value = todayISO();
      updateDiscoveryVisibility();
    } catch (e) {
      setText("claim-product-line", "");
      document.getElementById("claim-error").textContent = e.message;
    }
  }

  function clearClaimForm() {
    const form = document.getElementById("claim-form");
    form.reset();
    document.getElementById("claim-error").textContent = "";
    document.getElementById("claim-clarifications").hidden = true;
    document.getElementById("claim-clarifications").innerHTML = "";
    document.getElementById("discovery-date-field").hidden = true;
    state.pendingClarifications = null;
    const submit = document.getElementById("claim-submit");
    submit.disabled = false;
    submit.textContent = "Отправить заявление";
  }

  function updateDiscoveryVisibility() {
    const record = state.currentClaimPolicy;
    const field = document.getElementById("discovery-date-field");
    // У велосипеда срок считается с события, у остальных полисов — с обнаружения поломки.
    if (!record || record.policy_id === "B") {
      field.hidden = true;
      return;
    }
    const eventDate = document.getElementById("claim-event-date").value;
    if (!eventDate) {
      field.hidden = true;
      return;
    }
    const days = daysBetween(eventDate, todayISO());
    field.hidden = !(days > 30);
  }

  function fillDemoExample() {
    const record = state.currentClaimPolicy;
    const eventDate = document.getElementById("claim-event-date");
    const damage = document.getElementById("claim-damage");
    const description = document.getElementById("claim-description");
    const docs = document.getElementById("claim-docs-confirmed");
    const scenario = (document.getElementById("demo-scenario") || {}).value || "covered";
    const demo = DEMO_SCENARIOS[(record && record.policy_id) || "A"][scenario] || DEMO_SCENARIOS.A.covered;

    eventDate.value = todayISO();
    damage.value = String(demo.damage);
    description.value = demo.description;
    docs.checked = true;

    document.getElementById("claim-error").textContent = "";
    state.pendingClarifications = null;
    document.getElementById("claim-clarifications").hidden = true;
    document.getElementById("claim-clarifications").innerHTML = "";
    document.getElementById("claim-discovery-date").value = "";
    updateDiscoveryVisibility();
    showToast("Форма заполнена демо-примером.");
  }

  function renderClarifications(questions) {
    const box = document.getElementById("claim-clarifications");
    const qs = (questions && questions.length) ? questions : ["Опишите подробнее, что произошло."];
    box.hidden = false;
    box.innerHTML = `
      <p class="clarifications-title">Нужны уточнения</p>
      <p class="clarifications-text">Ответьте на вопросы, чтобы продолжить рассмотрение заявления.</p>
      ${qs.map((q, i) => `
        <label class="field clarification-item">
          <span class="field-label">${escapeHtml(q)}</span>
          <textarea class="input textarea" rows="3" data-clarification-index="${i}" data-clarification-question="${escapeHtml(q)}" placeholder="Ваш ответ"></textarea>
        </label>
      `).join("")}
    `;
    state.pendingClarifications = qs;
  }

  function collectClarifications() {
    const box = document.getElementById("claim-clarifications");
    if (box.hidden) return [];
    const fields = box.querySelectorAll("[data-clarification-question]");
    return Array.from(fields).map((el) => ({
      question: el.getAttribute("data-clarification-question") || "",
      answer: el.value.trim(),
    })).filter((item) => item.answer);
  }

  async function handleClaimSubmit(e) {
    e.preventDefault();
    const errorEl = document.getElementById("claim-error");
    const submit = document.getElementById("claim-submit");
    errorEl.textContent = "";

    const record = state.currentClaimPolicy;
    if (!record) {
      errorEl.textContent = "Полис не выбран. Вернитесь к списку полисов.";
      return;
    }

    const eventDate = document.getElementById("claim-event-date").value;
    const damageRaw = document.getElementById("claim-damage").value;
    const description = document.getElementById("claim-description").value.trim();
    const docsConfirmed = document.getElementById("claim-docs-confirmed").checked;
    const discoveryDate = document.getElementById("claim-discovery-date").value;

    if (!eventDate) { errorEl.textContent = "Укажите дату события."; return; }
    if (damageRaw === "" || Number(damageRaw) < 0) { errorEl.textContent = "Укажите сумму ущерба."; return; }
    if (description.length < 20) { errorEl.textContent = "Опишите ситуацию подробнее (не меньше 20 символов)."; return; }
    if (!docsConfirmed) { errorEl.textContent = "Подтвердите наличие документов для подачи заявления."; return; }

    // If clarifications are shown, require at least one answer
    const clarifications = collectClarifications();
    const clarificationsVisible = !document.getElementById("claim-clarifications").hidden;
    if (clarificationsVisible && clarifications.length === 0) {
      errorEl.textContent = "Ответьте на уточняющие вопросы или добавьте подробности.";
      return;
    }

    submit.disabled = true;
    submit.textContent = "Отправляем...";
    try {
      const payload = {
        policy_number: record.number,
        event_date: eventDate,
        damage: Number(damageRaw),
        description,
        documents_confirmed: docsConfirmed,
        discovery_date: discoveryDate || null,
        clarifications,
      };
      const data = await api("/api/claims", { method: "POST", body: payload });

      if (data.needs_clarification && data.verdict) {
        renderClarifications(data.verdict.questions || []);
        if (data.verdict.explanation) {
          errorEl.textContent = "";
        }
        showToast("Нужны уточнения по заявлению.");
        submit.disabled = false;
        submit.textContent = "Отправить заявление";
        // scroll clarifications into view
        document.getElementById("claim-clarifications").scrollIntoView({ behavior: "smooth", block: "center" });
        return;
      }

      if (data.claim && data.claim.number) {
        location.hash = `#/decision/${encodeURIComponent(data.claim.number)}`;
        return;
      }

      // fallback
      errorEl.textContent = "Не удалось получить результат. Попробуйте ещё раз.";
      submit.disabled = false;
      submit.textContent = "Отправить заявление";
    } catch (err) {
      errorEl.textContent = err.message;
      submit.disabled = false;
      submit.textContent = "Отправить заявление";
    }
  }
  // ---------- Decision ----------
  async function loadDecision(claimNumber) {
    showView("decision");
    setText("decision-title", "Загрузка...");
    setText("decision-subtitle", "");
    setText("decision-explanation", "");
    document.getElementById("decision-clause").hidden = true;
    document.getElementById("decision-questions").hidden = true;
    document.getElementById("payout-card").hidden = true;
    document.getElementById("no-payout-card").hidden = true;

    try {
      const data = await api("/api/store");
      state.store = data;
      const claim = (data.claims || []).find((c) => c.number === claimNumber);
      if (!claim) {
        setText("decision-title", "Заявление не найдено");
        setText("decision-explanation", "Проверьте ссылку или вернитесь к списку полисов.");
        document.getElementById("no-payout-card").hidden = false;
        setText("no-payout-text", "Данные не найдены.");
        return;
      }
      renderDecision(claim);
    } catch (e) {
      setText("decision-title", "Не удалось загрузить решение");
      setText("decision-explanation", e.message);
    }
  }

  function renderDecision(claim) {
    const v = claim.verdict || {};
    const meta = verdictMeta(v.decision);
    setText("decision-title", meta.title);
    setText("decision-subtitle", `Заявление ${claim.number} · полис ${claim.policy_number}`);
    setText("decision-explanation", v.explanation || "Пояснение отсутствует.");

    const clauseBlock = document.getElementById("decision-clause");
    if (v.clause_id && v.quote) {
      clauseBlock.hidden = false;
      const policy = (state.store.policies || []).find((p) => p.number === claim.policy_number);
      const version = policy ? policy.conditions_version : "";
      setText("decision-clause-meta", `Пункт ${v.clause_id}${version ? ` · версия ${version}` : ""}`);
      setText("decision-clause-quote", `«${v.quote}»`);
    } else {
      clauseBlock.hidden = true;
    }

    const questionsBlock = document.getElementById("decision-questions");
    const questions = (v.questions || []).filter(Boolean);
    if (questions.length) {
      questionsBlock.hidden = false;
      questionsBlock.innerHTML = `
        <p class="questions-title">Что нужно уточнить</p>
        <ul class="questions-list">${questions.map((q) => `<li>${escapeHtml(q)}</li>`).join("")}</ul>
      `;
    } else {
      questionsBlock.hidden = true;
      questionsBlock.innerHTML = "";
    }

    const payoutCard = document.getElementById("payout-card");
    const noPayoutCard = document.getElementById("no-payout-card");
    if (claim.payout) {
      payoutCard.hidden = false;
      noPayoutCard.hidden = true;
      animateMoney("payout-amount", claim.payout.payout);
      setText("payout-damage", fmtMoney(claim.payout.damage));
      setText("payout-deductible", fmtMoney(claim.payout.deductible));
      setText("payout-cap-label", "Лимит по п. 4.1");
      setText("payout-cap", fmtMoney(claim.payout.cap));
    } else {
      payoutCard.hidden = true;
      noPayoutCard.hidden = false;
      const msg = {
        covered: "Выплата рассчитана.",
        not_covered: "По этому заявлению выплата не предусмотрена.",
        need_info: "Расчёт будет доступен после уточнения сведений.",
        manual: "Расчёт будет доступен после ручной проверки.",
      }[v.decision] || "Расчёт выплаты не требуется.";
      setText("no-payout-text", msg);
    }
  }

  // ---------- Routing ----------
  function parseHash() {
    const raw = location.hash.replace(/^#/, "") || "/catalog";
    const [pathPart, queryPart] = raw.split("?");
    const parts = pathPart.split("/").filter(Boolean);
    const params = new URLSearchParams(queryPart || "");
    return { parts, params };
  }

  async function route() {
    const { parts, params } = parseHash();
    const [root, a, b] = parts;

    if (!root || root === "catalog") {
      await loadCatalog();
      return;
    }
    if (root === "policy" && a && b) {
      await loadPolicy(decodeURIComponent(a), decodeURIComponent(b));
      return;
    }
    if (root === "my-policies") {
      await loadMyPolicies(params);
      return;
    }
    if (root === "claim" && a) {
      await loadClaimForm(decodeURIComponent(a));
      return;
    }
    if (root === "decision" && a) {
      await loadDecision(decodeURIComponent(a));
      return;
    }

    location.hash = "#/catalog";
  }

  function bindEvents() {
    document.getElementById("whatif-form").addEventListener("submit", handleWhatIfSubmit);
    document.getElementById("issue-btn").addEventListener("click", handleIssue);
    document.getElementById("payment-close").addEventListener("click", closePaymentModal);
    document.getElementById("payment-modal").addEventListener("click", (event) => {
      if (event.target.id === "payment-modal") closePaymentModal();
    });
    document.getElementById("pay-card-tab").addEventListener("click", () => setPaymentMethod("card"));
    document.getElementById("pay-sbp-tab").addEventListener("click", () => setPaymentMethod("sbp"));
    document.getElementById("card-payment-form").addEventListener("submit", handleCardPaymentSubmit);
    document.getElementById("sbp-pay-submit").addEventListener("click", completeDemoPayment);
    document.getElementById("demo-card-number").addEventListener("input", (event) => formatCardNumber(event.target));
    document.getElementById("demo-card-expiry").addEventListener("input", (event) => formatExpiry(event.target));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !document.getElementById("payment-modal").hidden) closePaymentModal();
    });
    document.getElementById("claim-form").addEventListener("submit", handleClaimSubmit);
    document.getElementById("demo-fill-btn").addEventListener("click", fillDemoExample);
    document.getElementById("claim-event-date").addEventListener("change", updateDiscoveryVisibility);
    window.addEventListener("hashchange", route);
  }

  bindEvents();
  route();
})();

"use strict";
// Translation engines: API keys, models and addresses saved in the app folder.
// Uses `$` from app.js, `api` and `errorText` from capture.js, `engineInfo`/`fillProviderSelect` from profiles.js.

function engineMessage(text, kind) {
  const el = $("engine-message");
  el.textContent = text || "";
  el.className = "message" + (kind ? " " + kind : "");
}

function input(type, value, placeholder) {
  const el = document.createElement("input");
  el.type = type;
  el.value = value || "";
  el.placeholder = placeholder || "";
  el.autocomplete = "off";
  return el;
}

function engineRow(t) {
  const row = document.createElement("tr");
  const name = document.createElement("td");
  name.textContent = t.name + (t.local ? " (máy chủ cục bộ)" : "");
  const badge = document.createElement("td");
  const b = document.createElement("span");
  b.className = "badge" + (t.configured ? " ok" : "");
  b.textContent = t.configured ? "Đã cấu hình" : "Chưa cấu hình";
  badge.append(b);

  const key = input("password", "", t.local ? "không cần" : t.has_key ? "đã lưu (để trống = giữ)" : "dán khóa API");
  const model = input("text", t.model, t.default_model || "tên model");
  const url = input("text", t.base_url === t.default_base_url ? "" : t.base_url, t.default_base_url || "http://…/v1");

  const save = document.createElement("button");
  save.textContent = "Lưu";
  save.addEventListener("click", async () => {
    const body = { model: model.value.trim() === t.default_model ? "" : model.value.trim(), base_url: url.value.trim() };
    if (key.value) body.api_key = key.value.trim();
    const response = await api("/api/engines/" + t.name, { method: "PUT", body });
    if (!response.ok) return engineMessage(await errorText(response, "Không lưu được."));
    const data = await response.json();
    await loadEngines();
    engineMessage(data.warning ? "Đã lưu, nhưng: " + data.warning : "Đã lưu " + t.name + ".", data.warning ? "" : "ok");
  });

  const test = document.createElement("button");
  test.textContent = "Thử";
  test.title = "Dịch thử một câu ngắn (tốn một lượt gọi)";
  test.addEventListener("click", async () => {
    test.disabled = true;
    engineMessage("Đang thử " + t.name + "…");
    const result = await (await api("/api/engines/" + t.name + "/test", { method: "POST", body: {} })).json();
    test.disabled = false;
    engineMessage(result.ok ? t.name + ": “" + result.text + "” (" + result.ms + " ms)" : t.name + ": " + result.error, result.ok ? "ok" : "");
  });

  const remove = document.createElement("button");
  remove.textContent = "Xóa";
  remove.addEventListener("click", async () => {
    if (!confirm("Xóa cấu hình " + t.name + " (kể cả khóa API đã lưu)?")) return;
    const response = await api("/api/engines/" + t.name, { method: "DELETE" });
    if (!response.ok) return engineMessage(await errorText(response, "Không xóa được."));
    const data = await response.json();
    await loadEngines();
    engineMessage(data.warning ? "Đã xóa, nhưng: " + data.warning : "Đã xóa.", data.warning ? "" : "ok");
  });

  const actions = document.createElement("td");
  actions.className = "engine-actions";
  actions.append(save, test, remove);
  const wrap = (el) => { const td = document.createElement("td"); td.append(el); return td; };
  row.append(name, badge, wrap(key), wrap(model), wrap(url), actions);
  return row;
}

function fillDefaultSelects() {
  const chain = (engineInfo.default_provider || "").split(",").filter(Boolean);
  for (const [id, current] of [["default-primary", chain[0] || ""], ["default-fallback", chain[1] || ""]]) {
    const select = $(id);
    select.replaceChildren(new Option("(không)", ""));
    for (const t of engineInfo.translators) if (t.configured) select.add(new Option(t.name, t.name));
    select.value = current;
  }
}

async function saveDefaults() {
  const chain = [$("default-primary").value, $("default-fallback").value].filter(Boolean);
  if (chain.length === 2 && chain[0] === chain[1]) return engineMessage("Chính và dự phòng phải khác nhau.");
  const response = await api("/api/engines", { method: "PUT", body: { default_provider: chain.join(",") } });
  if (!response.ok) return engineMessage(await errorText(response, "Không lưu được."));
  await loadEngines();
  engineMessage("Đã lưu mặc định.", "ok");
}

function renderUnusedEngine(unused) {
  const select = $("engine-add");
  const chosen = select.value;
  select.replaceChildren(...unused.map((t) => new Option(t.name + (t.local ? " (máy chủ trên máy này)" : ""), t.name)));
  if (unused.some((t) => t.name === chosen)) select.value = chosen;
  const show = () => $("engine-table-more").tBodies[0].replaceChildren(...unused.filter((t) => t.name === select.value).map(engineRow));
  select.onchange = show;
  show();
}

async function loadEngines() {
  const response = await api("/api/engines");
  if (!response.ok) return engineMessage(await errorText(response, "Không đọc được danh sách engine."));
  engineInfo = await response.json();
  const shown = engineInfo.translators.filter((t) => t.name !== "local");  // "local" has its own card
  const used = shown.filter((t) => t.configured);
  const unused = shown.filter((t) => !t.configured);
  $("engine-table").hidden = used.length === 0;
  $("engine-table").tBodies[0].replaceChildren(...used.map(engineRow));
  renderUnusedEngine(unused);
  $("engine-more-title").textContent = used.length ? "Thêm engine khác (" + unused.length + ")" : "Chọn engine dịch (" + unused.length + ")";
  $("engine-more").open = used.length === 0;
  fillDefaultSelects();
  if (activeProfile) fillProviderSelect(activeProfile.translator_provider);
}

$("default-save").addEventListener("click", saveDefaults);

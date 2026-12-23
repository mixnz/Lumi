"use strict";
// Translators: every saved API key or server address, and every model of this PC, is one row with its
// own "translate" and "cache" ticks. Uses `$` from app.js, `api` and `errorText` from capture.js,
// `engineInfo`/`fillProviderSelect` from profiles.js.

const LOCAL_STATE_TEXT = { stopped: "Đang tắt", starting: "Đang nạp…", running: "Đang chạy", failed: "Lỗi" };

function engineMessage(text, kind) {
  const el = $("engine-message");
  el.textContent = text || "";
  el.className = "message" + (kind ? " " + kind : "");
}

function input(type, value, placeholder, label) {
  const el = document.createElement("input");
  el.type = type;
  el.value = value || "";
  el.placeholder = placeholder || "";
  el.autocomplete = "off";
  if (label) el.setAttribute("aria-label", label);
  return el;
}

function cell(...items) {
  const td = document.createElement("td");
  td.append(...items);
  return td;
}

function button(text, onclick, title) {
  const el = document.createElement("button");
  el.textContent = text;
  if (title) el.title = title;
  el.addEventListener("click", onclick);
  return el;
}

async function afterChange(response, done, failed) {
  if (!response.ok) return engineMessage(await errorText(response, failed));
  const data = await response.json();
  await loadEngines();
  engineMessage(data.warning ? done + ", nhưng: " + data.warning : done + ".", data.warning ? "" : "ok");
}

function patchEntry(entry, body, done) {
  return api("/api/engines/entries/" + encodeURIComponent(entry.id), { method: "PUT", body }).then((r) => afterChange(r, done, "Không lưu được."));
}

function tickCell(entry, field, title) {
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = entry[field];
  box.title = title;
  box.setAttribute("aria-label", title + ": " + entry.label);
  box.addEventListener("change", () => patchEntry(entry, { [field]: box.checked }, "Đã lưu"));
  return cell(box);
}

async function testEntry(entry, trigger) {
  trigger.disabled = true;
  engineMessage("Đang thử " + entry.label + "…");
  const result = await (await api("/api/engines/entries/" + encodeURIComponent(entry.id) + "/test", { method: "POST", body: {} })).json();
  trigger.disabled = false;
  engineMessage(result.ok ? entry.label + ": “" + result.text + "” (" + result.ms + " ms)" : entry.label + ": " + result.error, result.ok ? "ok" : "");
}

function providerInfo(name) {
  return engineInfo.translators.find((t) => t.name === name) || {};
}

function cloudRow(entry) {
  const info = providerInfo(entry.provider);
  const label = input("text", entry.label, "tên gọi", "Tên");
  const model = input("text", entry.model, info.default_model || "tên model", "Model");
  const key = input("password", "", entry.has_key ? "đã lưu " + entry.key_hint : info.local ? "không cần" : "dán khóa API", "Khóa API");
  key.disabled = !!info.local;
  const url = input("text", entry.base_url, info.default_base_url || "http://…/v1", "Địa chỉ");
  const test = button("Thử", () => testEntry(entry, test), "Dịch thử một câu ngắn bằng dòng này (tốn một lượt gọi)");
  const save = button("Lưu", () => {
    const body = { label: label.value, model: model.value, base_url: url.value };
    if (key.value.trim()) body.api_key = key.value.trim();
    patchEntry(entry, body, "Đã lưu " + entry.label);
  });
  const remove = button("Xóa", async () => {
    if (!confirm("Xóa “" + entry.label + "” (kể cả khóa API đã lưu)?")) return;
    afterChange(await api("/api/engines/entries/" + encodeURIComponent(entry.id), { method: "DELETE" }), "Đã xóa", "Không xóa được.");
  });
  const actions = cell(save, test, remove);
  actions.className = "engine-actions";
  const row = document.createElement("tr");
  row.append(tickCell(entry, "enabled", "Dùng để dịch"), tickCell(entry, "cache", "Nhớ bản dịch"), cell(label), cell(entry.provider), cell(model), cell(key), cell(url), actions);
  return row;
}

function localRow(entry) {
  const state = document.createElement("span");
  state.dataset.localState = entry.model;
  const toggle = button("", () => toggleLocal(entry.model), "Bật hoặc tắt máy chủ của mô hình này");
  toggle.dataset.localToggle = entry.model;
  showLocalState(state, toggle, entry);
  const test = button("Thử", () => testEntry(entry, test), "Dịch thử một câu ngắn (mô hình phải đang chạy)");
  const actions = cell(test);
  actions.className = "engine-actions";
  const row = document.createElement("tr");
  row.append(
    tickCell(entry, "enabled", "Dùng để dịch"), tickCell(entry, "cache", "Nhớ bản dịch"), cell(entry.label),
    cell("trên máy này"), cell(entry.model), cell(state, " ", toggle), cell("—"), actions,
  );
  return row;
}

function showLocalState(badge, toggle, model) {
  badge.textContent = LOCAL_STATE_TEXT[model.state] || model.state;
  badge.className = "badge" + (model.state === "running" ? " ok" : model.state === "failed" ? " bad" : "");
  badge.title = model.error || "";
  toggle.textContent = model.state === "running" || model.state === "starting" ? "Tắt" : "Bật";
}

function localEntry(modelId) {
  return (engineInfo.entries || []).find((e) => e.kind === "local" && e.model === modelId);
}

async function toggleLocal(modelId) {
  const entry = localEntry(modelId);
  const running = entry && ["running", "starting"].includes(entry.state);
  const url = "/api/local-llm/" + encodeURIComponent(modelId);
  const response = await (running ? fetch(url, { method: "DELETE" }) : api(url, { body: {} }));
  if (!response.ok) return engineMessage(await errorText(response, "Không bật được."));
  await loadEngines();
}

async function refreshLocalStates() {
  const response = await api("/api/local-llm");
  if (!response.ok) return;
  const { models } = await response.json();
  for (const model of models) {
    const entry = localEntry(model.id);
    if (entry) Object.assign(entry, { state: model.state, error: model.error });
    const badge = document.querySelector('[data-local-state="' + model.id + '"]');
    const toggle = document.querySelector('[data-local-toggle="' + model.id + '"]');
    if (badge && toggle) showLocalState(badge, toggle, model);
  }
}

function renderAdd() {
  const select = $("entry-provider");
  const chosen = select.value;
  select.replaceChildren(...engineInfo.translators.map((t) => new Option(t.name + (t.local ? " (máy chủ)" : ""), t.name)));
  if (engineInfo.translators.some((t) => t.name === chosen)) select.value = chosen;
  const info = providerInfo(select.value);
  $("entry-model").placeholder = info.default_model ? "mặc định: " + info.default_model : "tên model";
  $("entry-url").placeholder = info.default_base_url || "http://…/v1";
  $("entry-key").placeholder = info.local ? "không cần khóa" : "dán khóa API";
  $("entry-key").disabled = !!info.local;
}

async function addEntry() {
  const body = {
    provider: $("entry-provider").value, label: $("entry-label").value, api_key: $("entry-key").value.trim(),
    model: $("entry-model").value, base_url: $("entry-url").value,
  };
  const response = await api("/api/engines/entries", { body });
  if (response.ok) for (const id of ["entry-label", "entry-key", "entry-model", "entry-url"]) $(id).value = "";
  afterChange(response, "Đã thêm. Tick “Dịch” ở dòng đó để dùng", "Không thêm được.");
}

function renderSummary() {
  const on = (engineInfo.entries || []).filter((e) => e.enabled).length;
  $("entry-hint").textContent = on > 1
    ? on + " dòng đang dịch: các câu lần lượt dùng từng dòng, hết vòng thì quay lại từ đầu."
    : on === 1 ? "1 dòng đang dịch." : "Chưa tick dòng nào để dịch: các câu sẽ báo thiếu engine dịch.";
}

async function loadEngines() {
  const response = await api("/api/engines");
  if (!response.ok) return engineMessage(await errorText(response, "Không đọc được danh sách engine."));
  engineInfo = await response.json();
  const entries = engineInfo.entries;
  $("entry-table").hidden = entries.length === 0;
  $("entry-table").tBodies[0].replaceChildren(...entries.map((e) => (e.kind === "local" ? localRow(e) : cloudRow(e))));
  renderAdd();
  renderSummary();
  if (activeProfile) fillProviderSelect(activeProfile.translator_provider);
}

$("entry-provider").addEventListener("change", renderAdd);
$("entry-add").addEventListener("click", addEntry);
setInterval(refreshLocalStates, 2000);

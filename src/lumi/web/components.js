"use strict";
// Optional components (OCR model, speech runtime) that are downloaded after install.
// Uses `$` from app.js, `api` and `errorText` from capture.js, `loadSources` from capture.js.

let componentTimer = null;

function componentMessage(text, kind) {
  const el = $("component-message");
  el.textContent = text || "";
  el.className = "message" + (kind ? " " + kind : "");
}

const COMPONENT_STATE = { missing: "Chưa cài", installing: "Đang tải…", ready: "Đã cài", failed: "Lỗi" };

function componentRow(item) {
  const row = document.createElement("tr");
  const name = document.createElement("td");
  const title = document.createElement("strong");
  title.textContent = item.title;
  const detail = document.createElement("div");
  detail.className = "hint-line";
  detail.textContent = item.description;
  name.append(title, detail);

  const size = document.createElement("td");
  size.textContent = item.size_mb >= 1024 ? (item.size_mb / 1024).toFixed(1) + " GB" : item.size_mb + " MB";

  const state = document.createElement("td");
  const badge = document.createElement("span");
  badge.className = "badge" + (item.state === "ready" ? " ok" : "");
  badge.textContent = COMPONENT_STATE[item.state] + (item.state === "installing" ? " " + Math.round(item.progress * 100) + "%" : "");
  state.append(badge);
  if (item.error) {
    const error = document.createElement("div");
    error.className = "hint-line";
    error.textContent = item.error;
    state.append(error);
  }

  const action = document.createElement("td");
  const button = document.createElement("button");
  if (item.state === "ready") {
    button.textContent = "Gỡ";
    button.addEventListener("click", async () => {
      if (!confirm("Gỡ “" + item.title + "”? Gói đã nạp chỉ biến mất sau khi khởi động lại Lumi.")) return;
      const response = await api("/api/components/" + item.id, { method: "DELETE" });
      if (!response.ok) return componentMessage(await errorText(response, "Không gỡ được."));
      await loadComponents();
      await loadSources();
    });
  } else {
    button.textContent = item.state === "failed" ? "Thử lại" : "Tải về và cài";
    button.disabled = item.state === "installing";
    button.addEventListener("click", async () => {
      const response = await api("/api/components/" + item.id + "/install", { method: "POST", body: {} });
      if (!response.ok) return componentMessage(await errorText(response, "Không bắt đầu được."));
      componentMessage("Đang tải " + item.title + "…");
      await loadComponents();
    });
  }
  action.append(button);
  row.append(name, size, state, action);
  return row;
}

async function loadComponents() {
  clearTimeout(componentTimer);
  const response = await api("/api/components");
  if (!response.ok) return componentMessage(await errorText(response, "Không đọc được danh sách thành phần."));
  const items = (await response.json()).components;
  $("component-table").tBodies[0].replaceChildren(...items.map(componentRow));
  $("components").hidden = items.length === 0;
  if (items.some((item) => item.state === "installing")) {
    componentTimer = setTimeout(loadComponents, 1000);
  } else if (componentTimer !== null) {
    componentTimer = null;
    await loadSources(); // the OCR engine list may have changed
    const failed = items.find((item) => item.state === "failed");
    componentMessage(failed ? failed.title + ": " + failed.error : "Đã cài xong.", failed ? "" : "ok");
  }
}

loadComponents();

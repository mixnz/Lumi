"use strict";
// Speech server (another machine that speaks for this PC): find it, pair with its code, show its state.
// Uses `$`, `showMessage`, `setBadge` from app.js and `api`, `errorText` from capture.js.
// Names and addresses come from the network, so they are only ever put in with textContent.

const SERVER_STATE_TEXT = { loading: "Đang nạp giọng…", ready: "Sẵn sàng", failed: "Giọng lỗi" };

function serverMessage(text, kind) {
  showMessage($("ss-message"), text, kind);
}

function showServerStatus(status) {
  if (!status.reachable) return setBadge($("ss-state"), "Không kết nối được", "bad");
  const text = SERVER_STATE_TEXT[status.state] || status.state;
  setBadge($("ss-state"), text, status.state === "ready" ? "ok" : status.state === "failed" ? "bad" : "");
  if (status.error) serverMessage("Máy chủ báo lỗi: " + status.error);
}

async function checkServer() {
  setBadge($("ss-state"), "Đang kiểm tra…", "");
  showServerStatus(await (await api("/api/speech-server/status")).json());
}

function showServer(view) {
  $("ss-paired").hidden = !view.paired;
  $("ss-unpaired").hidden = view.paired;
  if (view.paired) {
    $("ss-name").textContent = view.name;
    $("ss-url").textContent = view.url + (view.active ? " · đang dùng" : "");
    checkServer();
  }
}

async function loadServer() {
  showServer(await (await api("/api/speech-server")).json());
}

async function findServers() {
  const trigger = $("ss-find");
  trigger.disabled = true;
  serverMessage("Đang tìm máy chủ trong mạng…");
  const list = await (await api("/api/speech-server/discover")).json();
  trigger.disabled = false;
  const box = $("ss-found");
  box.replaceChildren();
  for (const item of list) {
    const pick = document.createElement("button");
    pick.textContent = item.name + " (" + item.address + ")";
    pick.title = item.profile ? "Giọng: " + item.profile : "";
    pick.addEventListener("click", () => {
      $("ss-address").value = item.address;
      $("ss-code").focus();
    });
    box.append(pick, " ");
  }
  serverMessage(list.length ? "Chọn một máy rồi nhập mã 6 số hiện trên cửa sổ của nó." : "Không thấy máy chủ nào. Nhập địa chỉ bằng tay.", list.length ? "ok" : "");
}

async function pairServer() {
  const address = $("ss-address").value.trim();
  const code = $("ss-code").value.trim();
  if (!address || !code) return serverMessage("Nhập địa chỉ máy chủ và mã 6 số.");
  $("ss-pair").disabled = true;
  serverMessage("Đang ghép cặp…");
  const response = await api("/api/speech-server/pair", { body: { address, code } });
  $("ss-pair").disabled = false;
  if (!response.ok) return serverMessage(await errorText(response, "Không ghép cặp được."));
  $("ss-code").value = "";
  showServer(await response.json());
  serverMessage("Đã ghép cặp. Chọn “Máy chủ giọng nói” ở danh sách giọng rồi bấm “Nạp giọng”.", "ok");
}

async function unpairServer() {
  const response = await api("/api/speech-server", { method: "DELETE" });
  if (!response.ok) return serverMessage(await errorText(response, "Không bỏ ghép cặp được."));
  showServer(await response.json());
  serverMessage("Đã bỏ ghép cặp.", "ok");
}

$("ss-find").addEventListener("click", findServers);
$("ss-pair").addEventListener("click", pairServer);
$("ss-unpair").addEventListener("click", unpairServer);
$("ss-check").addEventListener("click", checkServer);
$("ss-code").addEventListener("keydown", (e) => {
  if (e.key === "Enter") pairServer();
});
loadServer();

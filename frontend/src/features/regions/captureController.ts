import { api, errorMessage } from "../../lib/api";
import { setPageState } from "../../lib/pageState";
import { saveProfileFields, saveProfileSource } from "../profile/profileApi";
import { nextRegionName } from "./geometry";
import type { Box } from "./geometry";
import { findSavedSource, sourceKey } from "./types";
import type { CaptureStatus, EngineAvailability, InputKind, Recognizer, OcrResult, Region, Source } from "./types";

export interface CaptureState {
  sources: Source[];
  engines: EngineAvailability;
  sourceId: string;
  /** The Start button's capture (not the temporary one of "Chụp thêm ảnh"). */
  capturing: boolean;
  live: boolean;
  hasFrame: boolean;
  /** "" while there is no picture. */
  pictureUrl: string;
  regions: Region[];
  selected: number;
  /** The region removed last, while it can still be put back. */
  removed: { region: Region; index: number } | null;
  ocr: Record<string, OcrResult>;
  message: string;
  snapshotBusy: boolean;
  /** What the profile reads; with "audio" nothing is captured from the screen. */
  input: InputKind;
  skipBacklog: boolean;
  /** Sound only: show the English as it is heard, without translating or speaking. */
  captionsOnly: boolean;
  /** Sound only: which speech recognizer hears it. */
  recognizer: Recognizer;
}

export const MAX_REGIONS = 10; // the server's limit
const LIVE_GAP_MS = 120;
const FRAME_WAIT_ROUNDS = 20;
const FRAME_WAIT_MS = 200;

type Listener = () => void;

/**
 * The source picker, the still picture, the regions and the Start button's work (capture the source, then read it).
 * One instance serves the whole page; components read it through ``useCapture``.
 */
export class CaptureController {
  private state: CaptureState = {
    sources: [],
    engines: { windows: true, rapidocr: true },
    sourceId: "",
    capturing: false,
    live: false,
    hasFrame: false,
    pictureUrl: "",
    regions: [],
    selected: -1,
    removed: null,
    ocr: {},
    message: "",
    snapshotBusy: false,
    input: "screen",
    skipBacklog: false,
    captionsOnly: false,
    recognizer: "parakeet",
  };
  private listeners = new Set<Listener>();
  private visible = false;
  private pictureSource = "";
  private wanted = ""; // the saved key of the source this profile uses ("" = none yet)
  private liveTimer: ReturnType<typeof setTimeout> | undefined;
  private liveOwnsCapture = false;

  getState = (): CaptureState => this.state;

  subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  /** Replaces part of the state (public for tests). */
  set(patch: Partial<CaptureState>): void {
    this.state = { ...this.state, ...patch };
    this.listeners.forEach((listener) => listener());
  }

  private say(text: string): void {
    this.set({ message: text });
  }

  /* ---------- sources and capture ---------- */

  /** The active profile was loaded: what it reads. Call before selecting its source. */
  setProfileInput(input: InputKind, skipBacklog: boolean, captionsOnly = false, recognizer: Recognizer = "parakeet"): void {
    this.set({ input, skipBacklog, captionsOnly, recognizer });
    setPageState("input", input);
  }

  /** The sources the profile can use: only a window has a sound of its own. */
  offered(): Source[] {
    const { sources, input } = this.state;
    return input === "audio" ? sources.filter((source) => source.kind === "window") : sources;
  }

  /** The "Đọc từ" picker changed. */
  async chooseInput(input: InputKind): Promise<void> {
    await this.stopLive();
    if (this.state.capturing) await this.stopCapture();
    this.say("");
    try {
      await saveProfileFields({ input });
    } catch (error) {
      this.say(errorMessage(error, "Không lưu được profile."));
      return;
    }
    this.setProfileInput(input, this.state.skipBacklog, this.state.captionsOnly, this.state.recognizer);
    this.pictureSource = "";
    this.pickSource();
    this.ensurePicture();
  }

  async setSkipBacklog(skipBacklog: boolean): Promise<void> {
    this.set({ skipBacklog });
    try {
      await saveProfileFields({ skip_backlog: skipBacklog });
    } catch (error) {
      this.set({ skipBacklog: !skipBacklog });
      this.say(errorMessage(error, "Không lưu được profile."));
    }
  }

  async setCaptionsOnly(captionsOnly: boolean): Promise<void> {
    this.set({ captionsOnly });
    try {
      await saveProfileFields({ captions_only: captionsOnly });
    } catch (error) {
      this.set({ captionsOnly: !captionsOnly });
      this.say(errorMessage(error, "Không lưu được profile."));
    }
  }

  async setRecognizer(recognizer: Recognizer): Promise<void> {
    const before = this.state.recognizer;
    this.set({ recognizer });
    try {
      await saveProfileFields({ recognizer });
    } catch (error) {
      this.set({ recognizer: before });
      this.say(errorMessage(error, "Không lưu được profile."));
    }
  }

  async loadSources(): Promise<void> {
    try {
      const data = await api<{ sources: Source[]; engines: EngineAvailability }>("/api/sources");
      this.set({ sources: data.sources, engines: data.engines });
      const keep = data.sources.some((source) => source.id === this.state.sourceId);
      if (!keep) this.pickSource();
    } catch (error) {
      this.say(errorMessage(error, "Không lấy được danh sách nguồn."));
    }
  }

  selectSavedSource(saved: string): void {
    this.wanted = saved;
    this.pickSource();
  }

  /**
   * Selects the profile's source. A saved window that is not listed leaves nothing selected: taking another
   * source in its place would end up saved over it.
   */
  private pickSource(): void {
    const { sourceId, input } = this.state;
    const sources = this.offered();
    // A profile that reads sound never takes a window by itself, and a saved screen means none for it.
    if (!this.wanted || (input === "audio" && !this.wanted.startsWith("window:"))) {
      const keep = sources.some((source) => source.id === sourceId);
      this.set({ sourceId: keep ? sourceId : input === "audio" ? "" : (sources[0]?.id ?? "") });
      return;
    }
    const found = findSavedSource(sources, this.wanted);
    this.set({ sourceId: found?.id ?? "" });
    if (!found) this.say(`Không thấy “${this.wanted.replace(/^\w+:/, "")}”. Mở game rồi bấm ↻ hoặc Bắt đầu, hoặc chọn nguồn khác.`);
  }

  /** The picker changed: take a still picture of the new source. */
  async chooseSource(id: string): Promise<void> {
    const chosen = this.state.sources.find((source) => source.id === id);
    if (chosen) this.wanted = sourceKey(chosen);
    this.set({ sourceId: id });
    if (this.state.input === "audio") return this.rememberSource(id);
    await this.takeSnapshot();
  }

  private showCaptureStatus(status: CaptureStatus, keepBadge = false): void {
    this.set({ capturing: status.running, hasFrame: !!status.frame, ...(status.frame ? {} : { pictureUrl: "" }) });
    // The badge belongs to the Start button: it only says whether the source is being captured to be read.
    if (!keepBadge) setPageState("capture", { running: status.running, frame: status.frame ? { width: status.frame.width, height: status.frame.height } : null });
  }

  /** The picture is fetched on demand only: nothing streams while the app reads the screen. */
  private showPicture(): void {
    this.set({ pictureUrl: "/api/capture/preview?t=" + Date.now() });
  }

  private async rememberSource(id: string): Promise<void> {
    const chosen = this.state.sources.find((source) => source.id === id);
    if (chosen) await saveProfileSource(sourceKey(chosen));
  }

  /** Starts capturing the source (the app reads it from now on) and remembers it in the profile. */
  async startCapture(): Promise<void> {
    this.say("");
    try {
      this.showCaptureStatus(await api<CaptureStatus>("/api/capture", { method: "POST", body: { source_id: this.state.sourceId } }));
    } catch (error) {
      this.say(errorMessage(error, "Không bắt đầu chụp được."));
      return;
    }
    await this.rememberSource(this.state.sourceId);
  }

  async stopCapture(): Promise<void> {
    this.showCaptureStatus(await api<CaptureStatus>("/api/capture", { method: "DELETE" }));
  }

  /** One still picture of the chosen source, for drawing regions and testing OCR. */
  async takeSnapshot(): Promise<void> {
    const id = this.state.sourceId;
    if (!id) return;
    this.set({ message: "", snapshotBusy: true });
    try {
      const status = await api<CaptureStatus>("/api/capture/snapshot", { method: "POST", body: { source_id: id } });
      this.set({ snapshotBusy: false });
      this.pictureSource = id;
      this.showCaptureStatus(status);
      this.showPicture();
      await this.rememberSource(id);
    } catch (error) {
      this.set({ snapshotBusy: false });
      this.showCaptureStatus(await api<CaptureStatus>("/api/capture"));
      this.say(errorMessage(error, "Không chụp được ảnh."));
    }
  }

  /* ---------- "Chụp thêm ảnh": the picture runs until a drag ends ---------- */

  private async liveFrame(): Promise<void> {
    if (!this.state.live) return;
    try {
      const response = await fetch("/api/capture/preview?t=" + Date.now());
      if (response.ok && this.state.live) {
        const old = this.state.pictureUrl;
        this.set({ pictureUrl: URL.createObjectURL(await response.blob()), hasFrame: true });
        if (old.startsWith("blob:")) URL.revokeObjectURL(old);
      }
    } catch {
      // the next round tries again
    }
    if (this.state.live) this.liveTimer = setTimeout(() => void this.liveFrame(), LIVE_GAP_MS);
  }

  async startLive(): Promise<void> {
    const id = this.state.sourceId;
    if (!id) return;
    this.say("");
    this.liveOwnsCapture = false;
    if (!this.state.capturing) {
      try {
        this.showCaptureStatus(await api<CaptureStatus>("/api/capture", { method: "POST", body: { source_id: id } }), true);
      } catch (error) {
        this.say(errorMessage(error, "Không chụp được."));
        return;
      }
      this.liveOwnsCapture = true;
    }
    this.pictureSource = id;
    this.set({ live: true });
    void this.liveFrame();
  }

  async stopLive(): Promise<void> {
    if (!this.state.live) return;
    this.set({ live: false });
    clearTimeout(this.liveTimer);
    if (!this.liveOwnsCapture) return;
    this.liveOwnsCapture = false;
    const { watching } = await api<{ watching: boolean }>("/api/watch");
    if (!watching) this.showCaptureStatus(await api<CaptureStatus>("/api/capture", { method: "DELETE" }), true); // the last frame stays as the picture
  }

  toggleLive(): Promise<void> {
    return this.state.live ? this.stopLive() : this.startLive();
  }

  /** Called when the region editor appears or disappears from the screen. */
  setVisible(visible: boolean): void {
    this.visible = visible;
    this.ensurePicture();
  }

  /** Takes the picture by itself when the region editor is on screen and shows another source (or none). */
  ensurePicture(): void {
    if (!this.visible || this.state.input === "audio") {
      void this.stopLive();
      return;
    }
    if (this.state.sourceId && this.pictureSource !== this.state.sourceId && !this.state.capturing) void this.takeSnapshot();
  }

  /** While reading, notices a capture that ended by itself (the window was closed): no pictures are fetched. */
  async refreshCaptureStatus(): Promise<void> {
    if (!this.state.capturing) return;
    const status = await api<CaptureStatus>("/api/capture");
    if (!status.running) this.showCaptureStatus(status);
  }

  async loadCaptureStatus(): Promise<void> {
    const status = await api<CaptureStatus>("/api/capture");
    this.showCaptureStatus(status);
    if (status.frame) this.showPicture();
  }

  /* ---------- regions ---------- */

  async loadRegions(): Promise<void> {
    try {
      const regions = await api<Region[]>("/api/regions");
      this.set({ regions, selected: regions.length ? 0 : -1, removed: null });
    } catch {
      // keeps the list it has
    }
  }

  /** Saves the list; the server's answer (names fixed, boxes limited) replaces it. On a refusal the saved list comes back. */
  async saveRegions(regions: Region[], selected = this.state.selected): Promise<boolean> {
    this.set({ regions, selected });
    try {
      this.set({ regions: await api<Region[]>("/api/regions", { method: "PUT", body: regions }), message: "" });
      return true;
    } catch (error) {
      this.say(errorMessage(error, "Không lưu được các vùng."));
      await this.loadRegions();
      return false;
    }
  }

  select(index: number): void {
    this.set({ selected: index });
  }

  addRegion(box: Box): Promise<boolean> {
    const engine = this.state.engines.rapidocr ? "rapidocr" : "windows";
    const region: Region = { ...box, name: nextRegionName(this.state.regions.map((r) => r.name)), action: "speak", engine };
    return this.saveRegions([...this.state.regions, region], this.state.regions.length);
  }

  updateRegion(index: number, patch: Partial<Region> | Box): Promise<boolean> {
    return this.saveRegions(this.state.regions.map((region, i) => (i === index ? { ...region, ...patch } : region)));
  }

  async removeRegion(index: number): Promise<boolean> {
    const region = this.state.regions[index];
    if (!region) return false;
    const rest = this.state.regions.filter((_, i) => i !== index);
    this.set({ removed: { region, index } });
    const saved = await this.saveRegions(rest, -1); // nothing selected: a second Delete must not take another
    if (!saved) this.set({ removed: null });
    return saved;
  }

  /** Puts the removed region back in its place; a name taken meanwhile gets the next free one. */
  async undoRemove(): Promise<void> {
    const { removed, regions } = this.state;
    if (!removed || regions.length >= MAX_REGIONS) return;
    this.set({ removed: null });
    const names = regions.map((r) => r.name);
    const clash = names.some((name) => name.toLowerCase() === removed.region.name.toLowerCase());
    const region = clash ? { ...removed.region, name: nextRegionName(names) } : removed.region;
    const index = Math.min(removed.index, regions.length);
    await this.saveRegions([...regions.slice(0, index), region, ...regions.slice(index)], index);
  }

  dismissUndo(): void {
    this.set({ removed: null });
  }

  async testOcr(index: number): Promise<void> {
    const region = this.state.regions[index];
    if (!region) return;
    const set = (result: OcrResult) => this.set({ ocr: { ...this.state.ocr, [region.name]: result } });
    set({ text: "Đang đọc…", bad: false });
    try {
      const data = await api<{ text: string; ms: number }>("/api/ocr-test", { method: "POST", body: { region } });
      set({ text: (data.text || "(không thấy chữ)") + "  · " + data.ms + " ms", bad: !data.text });
    } catch (error) {
      set({ text: errorMessage(error, "Không đọc được."), bad: true });
    }
  }

  /* ---------- the Start / Stop button ---------- */

  private async listen(): Promise<void> {
    this.say("");
    if (this.wanted.startsWith("window:")) await this.loadSources(); // an app opened again has a new window
    const id = this.state.sourceId;
    if (!id) {
      if (!this.state.message) this.say("Chọn cửa sổ cần nghe rồi bấm Bắt đầu.");
      return;
    }
    try {
      await this.rememberSource(id);
      await api("/api/watch", { method: "POST", body: { source_id: id } });
    } catch (error) {
      this.say(errorMessage(error, "Không bắt đầu nghe được."));
    }
  }

  /** Stops reading and releases the source. */
  async stopRun(): Promise<void> {
    const { watching } = await api<{ watching: boolean }>("/api/watch");
    if (watching) await api("/api/watch", { method: "DELETE" });
    if (this.state.capturing) await this.stopCapture();
  }

  /** One button: capture the profile's source, then read it. Stopping ends both. */
  async runToggle(showProfile: () => void): Promise<void> {
    const { watching } = await api<{ watching: boolean }>("/api/watch");
    if (watching) return this.stopRun();
    showProfile();
    await this.stopLive();
    if (this.state.input === "audio") return this.listen();
    if (!this.state.capturing) {
      if (this.wanted.startsWith("window:")) await this.loadSources(); // a game opened again has a new window
      if (!this.state.sourceId) return; // the message says what is missing
      await this.startCapture();
      for (let i = 0; i < FRAME_WAIT_ROUNDS && this.state.capturing; i++) {
        // wait for the first frame (up to 4 s)
        const state = await api<CaptureStatus>("/api/capture");
        if (state.frame) break;
        await new Promise((resolve) => setTimeout(resolve, FRAME_WAIT_MS));
      }
    }
    if (!this.state.capturing) return;
    this.showPicture();
    if (this.state.regions.length === 0) {
      await this.stopCapture(); // nothing to read yet: release the source, keep the picture for drawing
      this.say("Kéo chuột trên ảnh để vẽ ít nhất một vùng chứa chữ, rồi bấm Bắt đầu.");
      return;
    }
    try {
      await api("/api/watch", { method: "POST" });
    } catch (error) {
      await this.stopCapture();
      this.say(errorMessage(error, "Không bắt đầu đọc được."));
    }
  }
}

export const capture = new CaptureController();

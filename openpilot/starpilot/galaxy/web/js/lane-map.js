import { GxState } from "./state.js"
import { GxNotice } from "./notice.js"
import { requestJson } from "./startup.js"
import { RasterMap, metersPerPixelInverse } from "./navigation-map.js"
import { SettingsPage } from "./settings.js"
import { markRaw } from "../vendor/vue/vue.esm-browser.js"

// Below this zoom only where lanes were plotted is drawn (each segment's coarse path); from it, the lane lines.
export const DETAIL_ZOOM = 15
const MAX_LOADED = 80          // segments kept in memory with full geometry
const MAX_ALIGNED_TILES = 192  // aligned map tiles kept in memory (LRU); a map of no more is loaded whole (preload)
const PRELOAD_PARALLEL = 3     // of MAX_PARALLEL: what comes into view does not wait for the rest of the map
const MAX_PARALLEL = 4
const POLL_MS = 10000
const MORE_MS = 100            // until the next poll while the device is still reading its plotted segments
const TILE_TIMEOUT_MS = 30000
const RETRY_MS = 15000         // a segment or tile that failed to load is tried again this much later
const SEGMENT = /^(?:[0-9a-f]{8}--[0-9a-f]{10}|\d{4}-\d{2}-\d{2}--\d{2}-\d{2}-\d{2})--\d{1,6}$/
const TILE = /^-?\d{1,4}_-?\d{1,4}$/

const COLORS = {
  dark: { path: "rgba(120, 190, 255, 0.55)", lane: "rgba(124, 196, 255, 0.16)", coverage: "#7cc4ff", glow: "rgba(124, 196, 255, 0.35)", line: "#f4f6fb", edge: "#ffb547",
    aligned: "#c08bff", outer: "rgba(244, 246, 251, 0.6)", casing: "rgba(8, 12, 20, 0.65)", selected: "#ffffff" },
  light: { path: "rgba(26, 115, 232, 0.45)", lane: "rgba(26, 115, 232, 0.12)", coverage: "#1a73e8", glow: "rgba(26, 115, 232, 0.25)", line: "#27303d", edge: "#d97a00",
    aligned: "#7b3fe4", outer: "rgba(39, 48, 61, 0.55)", casing: "rgba(255, 255, 255, 0.8)", selected: "#0b3d91" },
}
// Lane lines of the shared map whose paint a drive's video shows: col is "y" or "w", t "d" (dashed) or "s" (solid).
const PAINT = { dark: { y: "#ffd21f", w: "#f4f6fb" }, light: { y: "#d99a00", w: "#4a5563" } }
const DASH = [3, 4.5]          // m painted and not; the real gap is 9 m, too long to read as one line
// Ground widths (m) of what is drawn at lane level, each never thinner than its minimum in pixels.
const WIDTH = { line: [0.15, 1.25], edge: [0.25, 1.75], aligned: [0.15, 1.25], lane: 3.0 }
const DIMMED = 0.35            // opacity of the other drives while one is selected
// opacity of a shared-map line by the drives behind it (n, capped at 3); per-drive tiles have no n and draw solid
export const supportAlpha = (n) => [0.45, 0.45, 0.75, 1][Math.max(0, Math.min(3, n))]

const point = ([latitude, longitude]) => ({ latitude, longitude })
const number = (value) => typeof value === "number" && Number.isFinite(value)

export function validStatus(value) {
  return value && typeof value.plotting === "boolean" && typeof value.upload === "boolean" && Array.isArray(value.segments) &&
    value.segments.every((s) => SEGMENT.test(s?.name) && Array.isArray(s.bbox) && s.bbox.length === 4 && s.bbox.every(number) &&
      Array.isArray(s.path))
}

export function intersects(bbox, view) {
  if (bbox[0] > view[2] || bbox[2] < view[0]) return false
  if (view[1] <= view[3]) return bbox[1] <= view[3] && bbox[3] >= view[1]
  // Viewport wraps across the antimeridian (view[1] > view[3])
  return bbox[1] <= 180 && bbox[3] >= view[1] || bbox[1] <= view[3] && bbox[3] >= -180
}

// Lines of one route, as drawn: grouped so a drive can be framed or listed as a whole.
export function routes(segments) {
  const byRoute = new Map()
  for (const s of segments) {
    const r = byRoute.get(s.route) || { route: s.route, segments: [], km: 0, time: null, uploaded: 0, hosts: {}, bbox: [...s.bbox] }
    r.segments.push(s)
    r.km += s.km || 0
    r.uploaded += s.uploaded ? 1 : 0
    for (const h of s.hosts || []) r.hosts[h] = (r.hosts[h] || 0) + 1
    if (s.time && (!r.time || s.time < r.time)) r.time = s.time
    r.bbox = [Math.min(r.bbox[0], s.bbox[0]), Math.min(r.bbox[1], s.bbox[1]), Math.max(r.bbox[2], s.bbox[2]), Math.max(r.bbox[3], s.bbox[3])]
    byRoute.set(s.route, r)
  }
  return [...byRoute.values()].sort((a, b) => (b.time || 0) - (a.time || 0))
}

export class LaneLayers {
  constructor({ fetcher = requestJson, redraw = () => {}, preload = false } = {}) {
    this.preload = preload      // load the tiles out of view too, once those in view are there
    this.fetcher = fetcher
    this.redraw = redraw
    this.segments = []
    this.detail = new Map()     // segment name -> features
    this.loading = new Set()
    this.failed = new Map()     // key -> time it failed
    this.aligned = new Map()    // tile key -> features
    this.alignedIndex = null
    this.show = { device: true, aligned: true }
    this.selected = null        // route drawn above the rest, the others dimmed
    this.closed = false
  }
  setStatus(status) {
    this.segments = status.segments
    const index = status.aligned
    if (index?.version !== this.alignedIndex?.version || index?.host !== this.alignedIndex?.host) {
      this.aligned.clear()
      this.failed.clear()
    }
    this.alignedIndex = index && Array.isArray(index.tiles) ? index : null
  }
  view(map) {
    const w = map.canvas.clientWidth, h = map.canvas.clientHeight
    const world = 512 * 2 ** map.zoom
    const a = map.pointAt(0, h), b = map.pointAt(w, 0)
    if (w >= world) return [a.latitude, -180, b.latitude, 180]
    return [a.latitude, a.longitude, b.latitude, b.longitude]
  }
  close() {
    this.closed = true
    if (this.retryTimer) { clearTimeout(this.retryTimer); this.retryTimer = null }
  }
  async load(name) {
    this.loading.add(name)
    try {
      const data = await this.fetcher(`./api/lane-map/segment/${encodeURIComponent(name)}`)
      if (this.closed) return
      this.detail.set(name, Array.isArray(data?.features) ? data.features : [])
      // least recently drawn first, and never below what is on screen, or the evicted would be fetched again at once
      const cap = Math.max(MAX_LOADED, this.inView || 0)
      while (this.detail.size > cap) this.detail.delete(this.detail.keys().next().value)
    } catch {
      this.failed.set(name, Date.now())
    } finally {
      this.loading.delete(name)
      if (!this.closed) this.redraw()
    }
  }
  async loadTile(key) {
    this.loading.add("tile:" + key)
    const version = this.alignedIndex?.version
    try {
      const data = await this.fetcher(`./api/lane-map/aligned/${key}.json`)
      if (this.closed || version !== this.alignedIndex?.version) return   // the shared map changed while it loaded
      this.aligned.set(key, Array.isArray(data?.features) ? data.features : [])
      while (this.aligned.size > MAX_ALIGNED_TILES) this.aligned.delete(this.aligned.keys().next().value)
    } catch {
      this.failed.set("tile:" + key, Date.now())
    } finally {
      this.loading.delete("tile:" + key)
      if (!this.closed) this.redraw()
    }
  }
  wanted(key) {
    if (this.loading.has(key) || this.loading.size >= MAX_PARALLEL) return false
    const failed = this.failed.get(key)
    if (failed === undefined) return true
    if (Date.now() - failed < RETRY_MS - 100) {
      if (!this.retryTimer) this.retryTimer = setTimeout(() => { this.retryTimer = null; if (!this.closed) this.redraw() }, RETRY_MS)
      return false
    }
    this.failed.delete(key)
    return true
  }
  // The next tiles that are not in memory yet, the nearest to the middle of the view first.
  loadRest(view) {
    const index = this.alignedIndex
    if (!this.preload || !this.show.aligned || !index?.tile_deg || index.tiles.length > MAX_ALIGNED_TILES || this.loading.size >= PRELOAD_PARALLEL) return
    const lat = (view[0] + view[2]) / 2 / index.tile_deg - 0.5, lon = (view[1] + view[3]) / 2 / index.tile_deg - 0.5
    const away = (key) => { const [i, j] = key.split("_").map(Number); return Math.hypot(i - lat, j - lon) }
    const rest = index.tiles.filter((key) => !this.aligned.has(key) && !this.loading.has("tile:" + key)).sort((a, b) => away(a) - away(b))
    for (const key of rest) {
      if (this.loading.size >= PRELOAD_PARALLEL) break
      if (this.wanted("tile:" + key)) this.loadTile(key)
    }
  }
  // Called from RasterMap.draw after the imagery.
  draw(map, ctx, pixel) {
    const palette = COLORS[map.theme] || COLORS.dark
    const view = this.view(map)
    const detailed = map.zoom >= DETAIL_ZOOM
    const pxPerM = metersPerPixelInverse((view[0] + view[2]) / 2, map.zoom)
    const width = ([metres, min]) => Math.max(min, metres * pxPerM)
    const trace = (points) => {
      ctx.beginPath()
      points.forEach((p, i) => { const xy = pixel(point(p)); i ? ctx.lineTo(...xy) : ctx.moveTo(...xy) })
    }
    const stroke = (points, color, w, dash = [], cap = "round") => {
      if (points.length < 2) return
      trace(points)
      ctx.setLineDash(dash); ctx.strokeStyle = color; ctx.lineWidth = w; ctx.lineJoin = "round"; ctx.lineCap = cap; ctx.stroke()
    }
    // Lines over imagery: a dark (light-theme: white) casing first, under every line, then the lines themselves.
    const cased = (items) => {
      for (const [p, , w] of items) stroke(p, palette.casing, w + 2)
      for (const [p, color, w, dash] of items) stroke(p, color, w, dash, dash ? "butt" : "round")
    }
    const alpha = (route) => (this.selected && route !== this.selected ? DIMMED : 1)
    ctx.save()
    const visible = this.segments.filter((s) => intersects(s.bbox, view))
    // the selected drive last, so it is on top
    visible.sort((a, b) => (a.route === this.selected) - (b.route === this.selected))
    if (this.show.device) {
      if (!detailed) {
        // Where lanes were plotted: a soft glow under a crisp trace.
        for (const s of visible) { ctx.globalAlpha = alpha(s.route); for (const p of s.path) stroke(p, palette.glow, 9) }
        for (const s of visible) {
          ctx.globalAlpha = alpha(s.route)
          const sel = this.selected && s.route === this.selected
          for (const p of s.path) stroke(p, sel ? palette.selected : palette.coverage, sel ? 4 : 3)
        }
      } else {
        const lane = WIDTH.lane * pxPerM
        this.inView = visible.length
        for (const s of visible) {
          ctx.globalAlpha = alpha(s.route)
          const features = this.detail.get(s.name)
          if (features) { this.detail.delete(s.name); this.detail.set(s.name, features) }   // most recently drawn last
          else {
            for (const p of s.path) stroke(p, palette.glow, 6)
            if (this.wanted(s.name)) this.load(s.name)
            continue
          }
          // the car's path: a lane-wide ribbon once a lane is wide enough to see, a dashed trace before that
          for (const f of features) {
            if (f.k !== "path") continue
            if (lane >= 8) stroke(f.p, palette.lane, lane)
            else stroke(f.p, palette.path, 2, [3, 6])
          }
          cased([
            ...features.filter((f) => f.k === "edge").map((f) => [f.p, palette.edge, width(WIDTH.edge)]),
            ...features.filter((f) => f.k === "line").map((f) => [f.p, f.i === 1 || f.i === 2 ? palette.line : palette.outer, width(WIDTH.line)]),
          ])
        }
      }
    }
    ctx.globalAlpha = 1
    if (this.show.aligned && this.alignedIndex && map.zoom >= 12) {
      const deg = this.alignedIndex.tile_deg
      // as painted, from lane level on, unless this device's lines are drawn too: those are white, so next to them the shared map keeps
      // to its one color
      const paint = !detailed || (this.show.device && this.segments.length) ? null : PAINT[map.theme] || PAINT.dark
      const dash = DASH.map((metres) => Math.max(4, metres * pxPerM))
      for (const key of this.alignedIndex.tiles) {
        const [i, j] = key.split("_").map(Number)
        if (!intersects([i * deg, j * deg, (i + 1) * deg, (j + 1) * deg], view)) continue
        const features = this.aligned.get(key)
        if (!features) {
          if (this.wanted("tile:" + key)) this.loadTile(key)
          continue
        }
        this.aligned.delete(key); this.aligned.set(key, features)   // LRU refresh
        if (this.show.paths !== false) {
          for (const f of features) if (f.k === "path") stroke(f.p, palette.aligned, 1.5, [4, 6])
        }
        // merged lines carry n, the drives behind them: one drive's line is drawn fainter than a line several agree on.
        // 'road' features (the road axis with its attributes, for the planner) are not drawn.
        if (this.show.lanes !== false) {
          for (const n of [0, 1, 2, 3]) {
            ctx.globalAlpha = supportAlpha(n)
            cased(features.filter((f) => (f.k === "line" || f.k === "edge") && Math.min(3, Math.max(0, number(f.n) ? f.n : 3)) === n)
              .map((f) => [f.p, paint?.[f.col] || palette.aligned, width(WIDTH.aligned) * (f.k === "edge" ? 1.4 : 1), paint && f.t === "d" ? dash : undefined]))
          }
        }
        ctx.globalAlpha = 1
      }
    }
    ctx.restore()
    this.loadRest(view)
  }
}

// Each tile is asked for by its content's hash, so the browser fetches it again only when a new map changed it.
export function tileFetcher(index, request = requestJson) {
  return (path) => {
    const key = path.match(/\/aligned\/(.+)\.json$/)?.[1]
    if (!key) return request(path)
    const version = index()?.shas?.[key] || index()?.version || ""
    return request(`${path}?v=${encodeURIComponent(version)}`, { timeout: TILE_TIMEOUT_MS, request: { cache: "default" } })
  }
}

export const LaneMapPage = {
  components: { GxState, GxNotice, SettingsPage },
  props: { mode: { type: String, required: true }, unauthorized: { type: Function, required: true } },
  data() {
    return { tab: "map", status: null, error: "", loaded: false, selected: null, show: { device: true, aligned: true }, zoom: 2,
      hostDraft: "", hostEdited: false, hostBusy: false, hostResult: null, hostError: "", tsBusy: false, tsError: "" }
  },
  computed: {
    drives() { return this.status ? routes(this.status.segments) : [] },
    daemon() { return this.status?.daemon || null },
    hostLabel() {
      if (!this.status) return ""
      if (!this.status.upload) return "Uploads off"
      if (!this.status.host) return "No lane-map host set"
      try { return new URL(this.status.host).host } catch { return this.status.host }
    },
    activity() {
      const d = this.daemon
      if (!d) return this.status?.plotting || this.status?.upload ? "Waiting for the device to park" : "Off"
      if (d.state === "plotting") return `Plotting ${d.current || ""}`
      if (d.state === "replotting") return `Redrawing ${d.current || ""}`
      if (d.state === "uploading") return `Uploading ${d.current || ""}`
      if (d.state === "starting") return "Starting"
      return d.replot_pending ? `Idle · ${d.replot_pending} to redraw` : "Idle"
    },
    detailed() { return this.zoom >= DETAIL_ZOOM },
    tailscale() { return this.status?.tailscale || null },
    // https only: the link comes from tailscaled's status and is opened in a new tab
    tsLoginUrl() {
      const url = this.tailscale?.auth_url
      try { return url && new URL(url).protocol === "https:" ? url : "" } catch { return "" }
    },
    tsSummary() {
      const t = this.tailscale
      if (!t?.enabled) return "Off"
      switch (t.state) {
        case "connected": return `Connected${t.tailnet ? " to " + t.tailnet : ""}${t.ips?.length ? " as " + t.ips[0] : ""}`
        case "needs_login": return "Waiting for you to log in"
        case "needs_approval": return "Waiting for approval in the Tailscale admin console"
        case "installing": return `Downloading Tailscale ${t.version}${t.downloaded ? ` (${Math.round(t.downloaded / 1048576)}${t.total ? ` of ${Math.round(t.total / 1048576)}` : ""} MB)` : ""}`
        case "error": if (t.downloaded && t.total) return `${t.message || "Tailscale ran into a problem"} (${Math.round(t.downloaded / 1048576)} of ${Math.round(t.total / 1048576)} MB kept; it picks up from there)`
          return t.message || "Tailscale ran into a problem"
        case "waiting_network": return "Waiting for Wi-Fi to download Tailscale (38 MB)"
        case undefined: return t.offroad ? "Turned on, but tailnetd hasn't started. If this stays for a minute, reboot the device." : "Starts when the car is parked"
        case "stopped": return "Starts when the car is parked"
        default: return t.message || "Starting"
      }
    },
  },
  mounted() {
    if (this.mode !== "local") return
    // not over Bluetooth, which is too slow for all of it, nor where memory is short
    const preload = !globalThis.StarPilotApp?.bluetooth?.() && !(navigator.deviceMemory < 4)
    this.layers = markRaw(new LaneLayers({ redraw: () => this.map?.requestDraw(), preload, fetcher: tileFetcher(() => this.layers?.alignedIndex) }))
    this._onVis = () => { if (!document.hidden && !this.closed) { clearTimeout(this.timer); this.poll() } }
    document.addEventListener("visibilitychange", this._onVis)
    this.poll()
  },
  beforeUnmount() {
    clearTimeout(this.timer)
    if (this._onVis) document.removeEventListener("visibilitychange", this._onVis)
    this.closed = true
    this.layers?.close()
    this.map?.close()
  },
  methods: {
    // which hosts have this drive's segments, e.g. "192.168.2.250:8790 (14/14)"
    hostsText(drive) {
      return Object.entries(drive.hosts).map(([h, n]) => {
        let label = h
        try { label = new URL(h).host } catch {}
        return `${label} (${n}/${drive.segments.length})`
      }).join(", ")
    },
    ensureMap() {
      if (this.map || !this.$refs.canvas) return
      this.map = markRaw(new RasterMap(this.$refs.canvas, (error) => {
        if (error) this.error = error
        this.zoom = this.map?.zoom ?? this.zoom
      }))
      this.map.follow = false
      this.map.afterTiles = (ctx, pixel) => { this.zoom = this.map.zoom; this.layers.draw(this.map, ctx, pixel) }
      if (this.fitAll()) this.needsFit = false
    },
    async poll() {
      try {
        const status = await requestJson("./api/lane-map/status")
        if (this.closed) return
        if (!validStatus(status)) throw new Error("The lane map status could not be read")
        const first = !this.loaded
        this.status = status
        if (!this.hostEdited) this.hostDraft = status.custom_host ? status.host || "" : ""
        this.error = ""
        this.loaded = true
        this.layers.setStatus(status)
        await this.$nextTick()
        if (this.closed) return
        this.ensureMap()
        if (first || this.needsFit) this.needsFit = !this.fitAll()
        this.map?.requestDraw()
      } catch (error) {
        if (error?.status === 401) { this.unauthorized(); return }
        this.error = error?.message || "Lane map is unavailable"
        this.loaded = true
      }
      if (!this.closed) this.timer = setTimeout(() => this.poll(), document.hidden ? POLL_MS * 6 : !this.error && this.status?.complete === false ? MORE_MS : POLL_MS)
    },
    frame(bboxes) {
      if (!this.map || !bboxes.length) return false
      const pts = bboxes.flatMap((b) => [{ latitude: b[0], longitude: b[1] }, { latitude: b[2], longitude: b[3] }])
      if (this.map.fit(pts)) { this.map.draw(); return true }
      return false
    },
    fitAll() {
      const segs = (this.status?.segments || []).map((s) => s.bbox)
      if (segs.length) return this.frame(segs)
      const a = this.status?.aligned
      if (a?.tile_deg && a.tiles?.length) {
        const d = a.tile_deg
        return this.frame(a.tiles.map((k) => { const [i, j] = k.split("_").map(Number); return [i * d, j * d, (i + 1) * d, (j + 1) * d] }))
      }
      return false
    },
    focus(drive) {
      // a second tap on the selected drive clears the selection
      this.selected = this.selected === drive.route ? null : drive.route
      this.layers.selected = this.selected
      if (this.selected) this.frame([drive.bbox])
      else this.map?.draw()
    },
    zoomTo(level) { if (this.map) { this.map.zoom = level; this.map.draw() } },
    toggle(layer) {
      this.show[layer] = !this.show[layer]
      this.layers.show[layer] = this.show[layer]
      this.map?.draw()
    },
    async saveHost(value = this.hostDraft) {
      this.hostBusy = true
      this.hostError = ""
      this.hostResult = null
      try {
        this.hostResult = await requestJson("./api/lane-map/host", { timeout: 20000, request: {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ host: value.trim() }),
        } })
        this.hostDraft = this.hostResult.custom ? this.hostResult.host : ""
        this.hostEdited = false
        if (this.status) Object.assign(this.status, { host: this.hostResult.host, custom_host: this.hostResult.custom, aligned: null })
        this.layers?.aligned.clear()
        clearTimeout(this.timer)
        this.poll()
      } catch (error) {
        if (error?.status === 401) { this.unauthorized(); return }
        this.hostError = error?.message || "The lane-map host could not be saved"
      } finally {
        this.hostBusy = false
      }
    },
    async tailscaleAction(action) {
      if (action === "logout" && !window.confirm("Log this device out of your tailnet? It will need a new login to reconnect.")) return
      this.tsBusy = true
      this.tsError = ""
      try {
        const result = await requestJson("./api/lane-map/tailscale", { timeout: 20000, request: {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action }),
        } })
        if (this.status) this.status.tailscale = result
      } catch (error) {
        if (error?.status === 401) { this.unauthorized(); return }
        this.tsError = error?.message || "Tailscale could not be changed"
      } finally {
        this.tsBusy = false
      }
    },
    when(seconds) {
      if (!seconds) return "Unknown time"
      return new Date(seconds * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })
    },
    distance(km) { return `${(km || 0).toFixed(1)} km` },
  },
  template: `
    <div class="gx-view gx-lane-map">
      <header class="gx-settings__header gx-page-header"><div><h2>Lane Map</h2>
        <p>Lane lines and road edges this device plotted from your drives, and the shared aligned map.</p></div></header>
      <GxState v-if="mode !== 'local'">Lane Map is available on your connected device.</GxState>
      <template v-else>
        <div class="gx-tabs gx-actions" role="group" aria-label="Lane map views">
          <button type="button" class="gx-btn" :class="tab === 'map' ? '' : 'gx-btn--tonal'" :aria-pressed="tab === 'map'" @click="tab = 'map'">Map</button>
          <button type="button" class="gx-btn" :class="tab === 'settings' ? '' : 'gx-btn--tonal'" :aria-pressed="tab === 'settings'" @click="tab = 'settings'">Plotting & Uploads</button>
        </div>
        <div v-show="tab === 'map'">
          <GxState v-if="!loaded" loading>Loading the lane map…</GxState>
          <GxNotice v-if="error" tone="danger">{{ error }}</GxNotice>
          <template v-if="status">
            <div class="gx-lane-map__stats" role="list">
              <div class="gx-card gx-lane-map__stat" role="listitem"><span>Plotted</span><strong>{{ distance(status.km) }}</strong><small>{{ status.segments.length }} segments · {{ drives.length }} drives</small></div>
              <div class="gx-card gx-lane-map__stat" role="listitem"><span>Uploaded</span><strong>{{ daemon?.uploaded ?? 0 }}</strong><small>{{ daemon?.upload_pending ?? 0 }} waiting · {{ hostLabel }}</small></div>
              <div class="gx-card gx-lane-map__stat" role="listitem"><span>Device</span><strong>{{ status.plotting ? 'Plotting on' : 'Plotting off' }}</strong><small>{{ activity }}</small></div>
              <div class="gx-card gx-lane-map__stat" role="listitem"><span>Shared map</span><strong>{{ status.aligned ? status.aligned.tiles.length + ' tiles' : 'None yet' }}</strong><small>{{ status.aligned?.version ? 'Version ' + status.aligned.version : 'Built from uploaded drives' }}</small></div>
            </div>
            <GxNotice v-if="daemon?.last_error" tone="warn">{{ daemon.last_error }}</GxNotice>
            <GxNotice v-if="status.upload && !status.host" tone="warn">Uploads are on, but no lane-map host is set. Extracts wait on the device until one is.
              <template #actions><button type="button" class="gx-btn" @click="tab = 'settings'">Set host</button></template></GxNotice>
            <section class="gx-navigation-map gx-lane-map__map" aria-label="Lane map">
              <canvas tabindex="0" ref="canvas" aria-label="Lane map. Drag to pan, pinch or double-tap to zoom" />
              <div class="gx-lane-map__legend">
                <button type="button" class="gx-chip" :class="{ 'gx-chip--selected': show.device }" :aria-pressed="show.device" @click="toggle('device')"><i class="gx-lane-map__swatch gx-lane-map__swatch--device"></i>This device</button>
                <button type="button" class="gx-chip" :class="{ 'gx-chip--selected': show.aligned }" :aria-pressed="show.aligned" @click="toggle('aligned')"><i class="gx-lane-map__swatch gx-lane-map__swatch--aligned"></i>Shared aligned</button>
                <span v-if="!detailed" class="gx-lane-map__hint">Zoom in to see lane lines</span>
              </div>
              <div class="gx-navigation-map__controls">
                <button type="button" class="gx-navigation-map__control" @click="fitAll" aria-label="Show everything plotted" title="Show everything plotted"><i class="bi bi-bounding-box" aria-hidden="true"></i></button>
                <button type="button" class="gx-navigation-map__control" @click="map?.changeZoom(1)" aria-label="Zoom in"><i class="bi bi-plus-lg" aria-hidden="true"></i></button>
                <button type="button" class="gx-navigation-map__control" @click="map?.changeZoom(-1)" aria-label="Zoom out"><i class="bi bi-dash-lg" aria-hidden="true"></i></button>
                <button v-if="!detailed" type="button" class="gx-navigation-map__control" @click="zoomTo(17)" aria-label="Zoom to lane level" title="Zoom to lane level"><i class="bi bi-signpost-split" aria-hidden="true"></i></button>
              </div>
              <div class="gx-navigation-map__credits">© Mapbox · © OpenStreetMap</div>
            </section>
            <GxState v-if="!status.segments.length">{{ status.plotting ? 'No drives are plotted yet. Lanes are plotted while parked after a drive.' : 'Lane plotting is off. Turn it on under Plotting & Uploads.' }}</GxState>
            <section v-else class="gx-card gx-lane-map__drives" aria-label="Plotted drives">
              <h3>Drives</h3>
              <ul>
                <li v-for="drive in drives" :key="drive.route">
                  <button type="button" class="gx-lane-map__drive" :class="{ 'gx-lane-map__drive--selected': selected === drive.route }" @click="focus(drive)">
                    <span><strong>{{ when(drive.time) }}</strong><small>{{ drive.route }}</small><small v-if="status.upload && Object.keys(drive.hosts).length" class="gx-lane-map__drive-hosts">on {{ hostsText(drive) }}</small></span>
                    <span class="gx-lane-map__drive-meta">{{ distance(drive.km) }} · {{ drive.segments.length }} seg<template v-if="status.upload"> · {{ drive.uploaded }}/{{ drive.segments.length }} up</template></span>
                  </button>
                </li>
              </ul>
            </section>
            <p class="gx-note">This device places its lanes with its own GPS, so drives of the same road can sit a few metres apart. The shared map aligns drives to each other by what the camera saw and corrects that. Turn off This device and zoom in to see the shared map's lane lines as they are painted: yellow or white, dashed or solid, where a drive's video was read.</p>
          </template>
        </div>
        <section v-if="tab === 'settings'" class="gx-card gx-lane-map__host" aria-label="Lane-map host">
          <div class="gx-section__header"><i class="bi bi-cloud-upload" aria-hidden="true"></i><span class="gx-section__title">Lane-map host</span></div>
          <p class="gx-note">Where this device uploads lane-map extracts and downloads the shared map: an https:// address, http:// with a local network IP for a host at home (it is then only reached on that network),
            or http:// with the host's Tailscale IP or .ts.net name (reached from anywhere once Tailscale below is connected).
            Leave it empty to use the built-in host<template v-if="status && !status.custom_host && status.host"> ({{ status.host }})</template>.</p>
          <form @submit.prevent="saveHost()">
            <fieldset :disabled="hostBusy" class="gx-lane-map__host-form">
              <input class="gx-field" type="url" v-model="hostDraft" @input="hostEdited = true" placeholder="https://lane-map.example.workers.dev, http://192.168.1.10:8790 or http://100.101.102.103:8790"
                maxlength="300" autocomplete="off" spellcheck="false" aria-label="Lane-map host address">
              <button class="gx-btn" type="submit"><i class="bi bi-check-lg" aria-hidden="true"></i> {{ hostBusy ? 'Checking…' : 'Save & test' }}</button>
              <button v-if="status?.custom_host" class="gx-btn gx-btn--tonal" type="button" @click="saveHost('')">Use built-in</button>
            </fieldset>
          </form>
          <GxNotice v-if="hostError" tone="danger">{{ hostError }}</GxNotice>
          <GxNotice v-else-if="hostResult && hostResult.reachable" tone="success">Saved. {{ hostResult.host }} answers as a lane-map host; uploads start within a minute while parked.</GxNotice>
          <GxNotice v-else-if="hostResult" tone="warn">Saved, but {{ hostResult.problem }}. Uploads wait until it answers.</GxNotice>
        </section>
        <section v-if="tab === 'settings'" class="gx-card gx-lane-map__host" aria-label="Tailscale">
          <div class="gx-section__header"><i class="bi bi-diagram-3" aria-hidden="true"></i><span class="gx-section__title">Tailscale</span></div>
          <p class="gx-note">Puts this device on your tailnet while the car is parked, so a lane-map host at home is reached from any network. Only lane-map traffic to a Tailscale address uses it.
            The first start downloads Tailscale {{ tailscale?.version || "" }} (38 MB) on Wi-Fi.</p>
          <p><strong>{{ tsSummary }}</strong><template v-if="tailscale?.dns_name"> · {{ tailscale.dns_name }}</template></p>
          <GxNotice v-if="tailscale?.enabled && tailscale.state === 'needs_login' && tsLoginUrl" tone="warn">Open the login link, sign in to Tailscale and add this device.
            <template #actions><a class="gx-btn" :href="tsLoginUrl" target="_blank" rel="noopener noreferrer">Log in</a></template></GxNotice>
          <GxNotice v-if="tailscale?.enabled && tailscale.state === 'connected' && tailscale.key_expiry" tone="warn">This device's login expires {{ new Date(tailscale.key_expiry).toLocaleDateString() }}. Turn off key expiry for it in the Tailscale admin console so it stays connected.</GxNotice>
          <div class="gx-lane-map__host-form">
            <button v-if="!tailscale?.enabled" class="gx-btn" type="button" :disabled="tsBusy" @click="tailscaleAction('enable')"><i class="bi bi-power" aria-hidden="true"></i> Turn on</button>
            <button v-else class="gx-btn gx-btn--tonal" type="button" :disabled="tsBusy" @click="tailscaleAction('disable')">Turn off</button>
            <button v-if="tailscale?.enabled && ['connected', 'needs_approval'].includes(tailscale.state)" class="gx-btn gx-btn--tonal" type="button" :disabled="tsBusy" @click="tailscaleAction('logout')">Log out</button>
          </div>
          <GxNotice v-if="tsError" tone="danger">{{ tsError }}</GxNotice>
        </section>
        <SettingsPage v-if="tab === 'settings'" :mode="mode" :unauthorized="unauthorized" initial-page="data" title="Plotting & Uploads" />
      </template>
    </div>`,
}

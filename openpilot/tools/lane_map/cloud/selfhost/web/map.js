// The published lane map on a street map. Lines are drawn by Galaxy's own LaneLayers and RasterMap, so this page and
// the Lane Map page on the comma look the same; only the data (this host's /v1/map) and the basemap differ.
import { LaneLayers } from "../galaxy/js/lane-map.js"
import { RasterMap } from "../galaxy/js/navigation-map.js"

const BASEMAP = "https://tile.openstreetmap.org"
const POLL_MS = 60000
const BASEMAP_RETRY_MS = 5000
const LINES_ZOOM = 12          // LaneLayers draws the shared map from this zoom; below it, the areas it covers
const LANE_ZOOM = 17
const TILE_PX = 256
const MAX_BITMAPS = 128
const MAX_OSM_CONCURRENT = 4
const AREA = { fill: "rgba(192, 139, 255, 0.22)", stroke: "rgba(192, 139, 255, 0.8)" }
// The lane map lies this far from OpenStreetMap's streets, on average over 20,000 places on straight and turning roads
// (2026-12-31, +-0.1 m). Only the drawing is moved; the published map stays where GPS puts it.
const STREETS_OFFSET = { east: -0.3, north: 1.4 }   // m
const SURFACE = "#59616b"
const CURB = "#98a2ae"          // around the surface: where the ground known to be road ends
const SURFACE_ZOOM = 16
const MAX_HALF_ROAD = 16       // m, a road edge further than this from the path is not drawn to
const DRIVEN = 1.0             // m either side of the path that a car covered, where no edge was seen
const EDGE_GAP = 20            // m without an edge that are bridged from one side to the other
const EDGE_NEAR = 8            // m either side whose median an edge is, so that one wrong reading is no spike
const EDGE_SLOPE = 0.35        // m the surface may widen per m along the road
const CHUNK = 32               // points of a surface drawn or skipped together
const TURN_DRIVER = "#38d9a9"
const TURN_CAR_ONLY = "#ffb547"
const TURN_LANE = { left: "#4dabf7", right: "#ff8787", center: "#b197fc" }

const $ = (id) => document.getElementById(id)

// Semaphore to cap concurrent requests to tile.openstreetmap.org
let osmInFlight = 0
const osmQueue = []
async function fetchOsmTile(url, signal) {
  if (osmInFlight >= MAX_OSM_CONCURRENT) {
    await new Promise((resolve) => osmQueue.push(resolve))
  }
  osmInFlight++
  try {
    if (signal.aborted) throw new Error("aborted")
    const response = await fetch(url, { signal })
    if (!response.ok) throw new Error(`HTTP ${response.status}`)
    return await createImageBitmap(await response.blob())
  } finally {
    osmInFlight--
    if (osmQueue.length) osmQueue.shift()()
  }
}

async function getJson(path, options) {
  const response = await fetch(path, options)
  if (!response.ok) throw Object.assign(new Error(`HTTP ${response.status}`), { status: response.status })
  return response.json()
}

// RasterMap over OpenStreetMap: each of its 512 px tiles is four 256 px ones from the next zoom level.
class StreetMap extends RasterMap {
  async load(key) {
    const controller = new AbortController()
    this.pending.set(key, controller)
    const theme = this.theme
    const timer = setTimeout(() => controller.abort("timeout"), 15000)
    const created = []
    try {
      const [z, x, y] = key.split("/").map(Number)
      const parts = await Promise.all([[0, 0], [1, 0], [0, 1], [1, 1]].map(async ([dx, dy]) => {
        const bmp = await fetchOsmTile(`${BASEMAP}/${z + 1}/${2 * x + dx}/${2 * y + dy}.png`, controller.signal)
        created.push(bmp)
        return [bmp, dx, dy]
      }))
      const canvas = document.createElement("canvas")
      canvas.width = canvas.height = 2 * TILE_PX
      const ctx = canvas.getContext("2d")
      for (const [image, dx, dy] of parts) { ctx.drawImage(image, dx * TILE_PX, dy * TILE_PX); image.close() }
      created.length = 0
      if (theme === "dark") {
        // OpenStreetMap has no dark style: invert it, then drop the colour
        for (const [mode, color] of [["difference", "#fff"], ["saturation", "#808080"]]) {
          ctx.globalCompositeOperation = mode
          ctx.fillStyle = color
          ctx.fillRect(0, 0, canvas.width, canvas.height)
        }
      }
      const tile = await createImageBitmap(canvas)
      if (this.closed || controller.signal.aborted) { tile.close(); return }
      this.tiles.set(key, tile)
      while (this.tiles.size > MAX_BITMAPS) {
        const oldest = this.tiles.keys().next().value
        this.tiles.get(oldest).close()
        this.tiles.delete(oldest)
      }
      this.changed("")
    } catch {
      for (const bmp of created) { try { bmp.close() } catch {} }
      // still pending under this controller: a real failure or a timeout, not a tile that was panned away
      if (this.pending.get(key) === controller) {
        this.failed.add(key)
        this.changed("The street map is unavailable. Lane lines still show.")
        this.retryTimer ??= setTimeout(() => { this.retryTimer = null; this.retry() }, BASEMAP_RETRY_MS)
      }
    } finally {
      clearTimeout(timer)
      if (this.pending.get(key) === controller) this.pending.delete(key)
      if (!this.closed) this.requestDraw()
    }
  }
}

const prefersLight = matchMedia("(prefers-color-scheme: light)")
const applyTheme = () => { document.documentElement.dataset.theme = prefersLight.matches ? "light" : "dark" }
applyTheme()
prefersLight.addEventListener("change", applyTheme)

let index = null
let mapError = ""
let basemapError = ""
let fitted = false

const map = new StreetMap($("map"), (error) => {
  if (error !== undefined) { basemapError = error; showHint() }
})
map.follow = false
const layerState = { surface: true, lanes: true, paths: true, turns: true, turnLanes: true }
const layers = new LaneLayers({
  // LaneLayers asks for Galaxy's API paths; the version keeps a rebuilt map from being drawn from the browser's cache
  fetcher: (path) => getJson(`./v1/map/tiles/${path.split("/").pop()}?v=${encodeURIComponent(index.version)}`),
  redraw: () => map.requestDraw(),
})
layers.show.turns = true

const metersPerDegree = 111320
function onStreets(pixel) {
  return ({ latitude, longitude }) => pixel({
    latitude: latitude - STREETS_OFFSET.north / metersPerDegree,
    longitude: longitude - STREETS_OFFSET.east / (metersPerDegree * Math.cos(latitude * Math.PI / 180)),
  })
}

// How far the surface reaches to one side (-1 left, 1 right) at each point of a turn or road, s metres along it.
function reaches(edges, side, s, curvature, taper) {
  const n = s.length
  const seen = edges.map((e) => (Number.isFinite(e?.[side < 0 ? 0 : 1]) ? e[side < 0 ? 0 : 1] * side : NaN)).map((e) => (e > 0 && e < MAX_HALF_ROAD ? Math.max(e, DRIVEN) : NaN))
  const out = seen.map((e, i) => {
    if (Number.isNaN(e)) return NaN
    const near = []
    for (let j = i; j >= 0 && s[i] - s[j] <= EDGE_NEAR; j--) if (!Number.isNaN(seen[j])) near.push(seen[j])
    for (let j = i + 1; j < n && s[j] - s[i] <= EDGE_NEAR; j++) if (!Number.isNaN(seen[j])) near.push(seen[j])
    near.sort((a, b) => a - b)
    return near[(near.length - 1) >> 1]
  })
  let last = -1
  for (let i = 0; i < n; i++) {
    if (Number.isNaN(out[i])) continue
    if (last >= 0 && s[i] - s[last] <= EDGE_GAP) {
      for (let j = last + 1; j < i; j++) out[j] = out[last] + (out[i] - out[last]) * (s[j] - s[last]) / (s[i] - s[last])
    }
    last = i
  }
  for (let i = 0; i < n; i++) {
    if (Number.isNaN(out[i])) out[i] = DRIVEN
    // not past the middle of the bend, where the sides would cross
    const inward = -side * curvature[i]
    if (inward > 0) out[i] = Math.min(out[i], 0.9 / inward)
  }
  // a turn runs out into its roads instead of ending in a step beside them
  if (taper) out[0] = out[n - 1] = Math.min(DRIVEN, out[0], out[n - 1])
  for (let i = 1; i < n; i++) out[i] = Math.min(out[i], out[i - 1] + EDGE_SLOPE * (s[i] - s[i - 1]))
  for (let i = n - 2; i >= 0; i--) out[i] = Math.min(out[i], out[i + 1] + EDGE_SLOPE * (s[i + 1] - s[i]))
  return out
}

// Chaikin's corner cutting; both sides of a surface keep the same number of points.
function rounded(points) {
  const out = [points[0]]
  for (let i = 1; i < points.length; i++) {
    const [a, b] = [points[i - 1], points[i]]
    out.push([0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]], [0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]])
  }
  out.push(points[points.length - 1])
  return out
}

// The surface of one turn or road as pieces { left, right, box }, worked out once.
const surfaces = new WeakMap()
function surfaceOf(f) {
  if (surfaces.has(f)) return surfaces.get(f)
  const pieces = []
  surfaces.set(f, pieces)
  if (!Array.isArray(f.p) || !Array.isArray(f.e) || !Array.isArray(f.h) || f.e.length !== f.p.length || f.h.length !== f.p.length) return pieces
  const at = f.p.map((_, i) => i).filter((i) => Number.isFinite(f.h[i]))
  if (at.length < 2) return pieces
  const p = at.map((i) => f.p[i]), h = at.map((i) => f.h[i] * Math.PI / 180), scale = metersPerDegree * Math.cos(p[0][0] * Math.PI / 180)
  const s = [0]
  for (let i = 1; i < p.length; i++) s.push(s[i - 1] + Math.max(0.01, Math.hypot((p[i][0] - p[i - 1][0]) * metersPerDegree, (p[i][1] - p[i - 1][1]) * scale)))
  // left-positive, as in the map; h is clockwise
  const curvature = p.map((_, i) => {
    const a = Math.max(0, i - 1), b = Math.min(p.length - 1, i + 1), turn = h[a] - h[b]
    return Math.atan2(Math.sin(turn), Math.cos(turn)) / (s[b] - s[a])
  })
  const [left, right] = [-1, 1].map((side) => {
    const reach = reaches(at.map((i) => f.e[i]), side, s, curvature, f.k === "turn")
    const edge = p.map((q, i) => [q[0] - side * reach[i] * Math.sin(h[i]) / metersPerDegree, q[1] + side * reach[i] * Math.cos(h[i]) / scale])
    return f.k === "turn" ? rounded(edge) : rounded(rounded(edge))   // a turn has a point every metre already
  })
  for (let i = 0; i < left.length - 1; i += CHUNK) {
    const piece = { left: left.slice(i, i + CHUNK + 1), right: right.slice(i, i + CHUNK + 1) }
    const all = [...piece.left, ...piece.right]
    piece.box = [0, 1].map((k) => Math.min(...all.map((q) => q[k]))).concat([0, 1].map((k) => Math.max(...all.map((q) => q[k]))))
    pieces.push(piece)
  }
  return pieces
}

// The ground between the road edges the cars saw. The street map draws streets as lines of one width with square corners,
// so a car that follows a rounded curb looks off the road on it. All of it is one shape with one curb around it.
function drawSurface(ctx, pixel) {
  if (!layerState.surface || !index || map.zoom < SURFACE_ZOOM) return
  const view = layers.view(map)
  const deg = index.tile_deg
  const at = ([latitude, longitude]) => pixel({ latitude, longitude })
  ctx.save()
  ctx.beginPath()
  for (const key of index.tiles) {
    const [i, j] = key.split("_").map(Number)
    if (i * deg > view[2] || (i + 1) * deg < view[0] || j * deg > view[3] || (j + 1) * deg < view[1]) continue
    for (const f of layers.aligned.get(key) || []) {
      if (f.k !== "turn" && f.k !== "road") continue
      for (const { left, right, box } of surfaceOf(f)) {
        if (box[0] > view[2] + 0.0001 || box[2] < view[0] - 0.0001 || box[1] > view[3] + 0.0001 || box[3] < view[1] - 0.0001) continue
        left.forEach((q, n) => (n ? ctx.lineTo(...at(q)) : ctx.moveTo(...at(q))))
        for (let n = right.length - 1; n >= 0; n--) ctx.lineTo(...at(right[n]))
        ctx.closePath()
      }
    }
  }
  // the curb first: the surface then covers it wherever two pieces meet
  ctx.lineJoin = "round"
  ctx.strokeStyle = CURB
  ctx.lineWidth = map.zoom >= 18 ? 5 : 3
  ctx.stroke()
  ctx.fillStyle = ctx.strokeStyle = SURFACE
  ctx.lineWidth = 1
  ctx.fill()
  ctx.stroke()
  ctx.restore()
}

function drawTurns(ctx, pixel) {
  if (!layerState.turns || !index || map.zoom < LINES_ZOOM) return
  const view = layers.view(map)
  const deg = index.tile_deg
  ctx.save()
  ctx.lineCap = ctx.lineJoin = "round"
  for (const key of index.tiles) {
    const [i, j] = key.split("_").map(Number)
    if (i * deg > view[2] || (i + 1) * deg < view[0] || j * deg > view[3] || (j + 1) * deg < view[1]) continue
    const features = layers.aligned.get(key)
    if (!features) continue
    for (const f of features) {
      if (f.k !== "turn" || !Array.isArray(f.p) || f.p.length < 2) continue
      const driver = (f.nh || 0) > 0
      const pts = f.p.map(([latitude, longitude]) => pixel({ latitude, longitude }))
      const last = pts.length - 1
      const [a, b] = Array.isArray(f.ap) && f.ap[0] >= 0 && f.ap[1] > f.ap[0] && f.ap[1] <= last ? f.ap : [0, last]
      ctx.setLineDash(driver ? [] : [5, 5])
      ctx.strokeStyle = driver ? TURN_DRIVER : TURN_CAR_ONLY
      // the turn itself stands out; the road before and after it, where many turns lie side by side, is thin and faint
      for (const [from, to, main] of [[0, a, false], [b, last, false], [a, b, true]]) {
        if (to <= from) continue
        ctx.beginPath()
        for (let k = from; k <= to; k++) k > from ? ctx.lineTo(...pts[k]) : ctx.moveTo(...pts[k])
        ctx.lineWidth = main ? (map.zoom >= 15 ? 3 : 2) : 1.5
        ctx.globalAlpha = main ? 0.9 : 0.35
        ctx.stroke()
      }
    }
  }
  ctx.restore()
}

// Turn lanes read from the drives' video: a band in each, with an arrow per painted arrow. A lane that also goes straight on is dashed.
// Where its opening is known the band begins there, with a bar across the lane; elsewhere at the first arrow.
function drawTurnLanes(ctx, pixel) {
  if (!layerState.turnLanes || !index || map.zoom < LINES_ZOOM) return
  const view = layers.view(map)
  const deg = index.tile_deg
  ctx.save()
  ctx.lineCap = ctx.lineJoin = "round"
  for (const key of index.tiles) {
    const [i, j] = key.split("_").map(Number)
    if (i * deg > view[2] || (i + 1) * deg < view[0] || j * deg > view[3] || (j + 1) * deg < view[1]) continue
    for (const f of layers.aligned.get(key) || []) {
      if (f.k !== "turnlane" || !Array.isArray(f.p) || f.p.length < 2) continue
      const at = ([latitude, longitude]) => pixel({ latitude, longitude })
      const pts = f.p.map(at)
      const band = [...(Array.isArray(f.e) ? f.e.map(at) : []), ...pts]
      ctx.strokeStyle = TURN_LANE[f.d] || TURN_LANE.center
      ctx.globalAlpha = f.n > 1 ? 0.95 : 0.55      // one drive's word is fainter
      ctx.lineWidth = map.zoom >= 17 ? 5 : 4
      ctx.setLineDash(f.t ? [8, 8] : [])
      ctx.beginPath()
      band.forEach((p, k) => (k ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])))
      ctx.stroke()
      if (map.zoom < 17) continue
      ctx.setLineDash([])
      ctx.lineWidth = 2.5
      if (f.o !== undefined) {
        const [[x, y], next] = band, a = Math.atan2(next[1] - y, next[0] - x) + Math.PI / 2
        ctx.beginPath()
        ctx.moveTo(x - 9 * Math.cos(a), y - 9 * Math.sin(a))
        ctx.lineTo(x + 9 * Math.cos(a), y + 9 * Math.sin(a))
        ctx.stroke()
      }
      for (let k = 0; k < pts.length - 1; k++) {
        const [x, y] = pts[k], a = Math.atan2(pts[k + 1][1] - y, pts[k + 1][0] - x)
        // side: screen y is down, so left of the way is a - 90 degrees
        for (const side of f.d === "center" ? [-1, 1] : [f.d === "left" ? -1 : 1]) {
          const b = a + side * Math.PI / 2, tip = [x + 13 * Math.cos(b), y + 13 * Math.sin(b)]
          ctx.beginPath()
          ctx.moveTo(x, y)
          ctx.lineTo(...tip)
          for (const c of [-0.6, 0.6]) {
            ctx.moveTo(...tip)
            ctx.lineTo(tip[0] - 6 * Math.cos(b + c), tip[1] - 6 * Math.sin(b + c))
          }
          ctx.stroke()
        }
      }
    }
  }
  ctx.restore()
}

function updateSummary() {
  if (!index) return
  let turns = 0, driverTurns = 0
  for (const features of layers.aligned.values()) {
    for (const f of features) {
      if (f.k === "turn") {
        turns++
        if ((f.nh || 0) > 0) driverTurns++
      }
    }
  }
  const extra = turns ? ` · ${driverTurns}/${turns} driver turns loaded` : ""
  $("summary").textContent = `${index.tiles.length} map tiles · version ${index.version}${extra}`
}

function showHint() {
  const text = mapError || basemapError || (index?.tiles.length && map.zoom < LINES_ZOOM ? "Zoom in to see lane lines" : "")
  if ($("hint").textContent !== text) $("hint").textContent = text
  $("hint").hidden = !text
}

function corners(key) {
  const [i, j] = key.split("_").map(Number), deg = index.tile_deg
  return [{ latitude: i * deg, longitude: j * deg }, { latitude: (i + 1) * deg, longitude: (j + 1) * deg }]
}

function fit() {
  if (index && map.fit(index.tiles.flatMap(corners))) { fitted = true; map.draw() }
}

map.afterTiles = (ctx, streets) => {
  const pixel = onStreets(streets)
  if (index && map.zoom < LINES_ZOOM) {
    ctx.fillStyle = AREA.fill
    ctx.strokeStyle = AREA.stroke
    ctx.lineWidth = 1
    for (const key of index.tiles) {
      const [a, b] = corners(key).map(pixel)
      ctx.fillRect(a[0], b[1], b[0] - a[0], a[1] - b[1])
      ctx.strokeRect(a[0], b[1], b[0] - a[0], a[1] - b[1])
    }
  }
  layers.show.aligned = layerState.lanes || layerState.paths
  drawSurface(ctx, pixel)
  layers.draw(map, ctx, pixel)
  drawTurns(ctx, pixel)
  drawTurnLanes(ctx, pixel)
  updateSummary()
  showHint()
}

async function poll() {
  try {
    const next = await getJson("./v1/map/index.json", { cache: "no-cache" })
    index = { version: String(next.version), tile_deg: next.tile_deg, tiles: Object.keys(next.tiles) }
    layers.setStatus({ segments: [], aligned: index })
    updateSummary()
    mapError = ""
    if (!fitted) fit()
  } catch (error) {
    if (error.status === 404) $("summary").textContent = "No map yet. It is built from the drives devices upload."
    else mapError = "The lane map could not be loaded. Trying again…"
  }
  showHint()
  map.requestDraw()
  setTimeout(poll, POLL_MS)
}

$("fit").addEventListener("click", fit)
$("in").addEventListener("click", () => map.changeZoom(1))
$("out").addEventListener("click", () => map.changeZoom(-1))
$("lanes").addEventListener("click", () => { map.zoom = LANE_ZOOM; map.draw() })
for (const [id, key] of [["toggle-surface", "surface"], ["toggle-lanes", "lanes"], ["toggle-paths", "paths"], ["toggle-turns", "turns"], ["toggle-turn-lanes", "turnLanes"]]) {
  $(id)?.addEventListener("click", (e) => {
    layerState[key] = !layerState[key]
    e.currentTarget.setAttribute("aria-pressed", String(layerState[key]))
    if (layers.show) layers.show[key] = layerState[key]
    map.requestDraw()
  })
}
poll()

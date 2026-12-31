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
const SURFACE_ZOOM = 16
const MAX_HALF_ROAD = 16       // m, a road edge further than this from the path is not drawn to
const DRIVEN = 1.0             // m either side of the path that a car covered, where no edge was seen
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

// The ground between the road edges the cars saw. The street map draws streets as lines of one width with square corners,
// so a car that follows a rounded curb looks off the road on it.
function drawSurface(ctx, pixel) {
  if (!layerState.surface || !index || map.zoom < SURFACE_ZOOM) return
  const view = layers.view(map)
  const deg = index.tile_deg
  const reach = (edge, side) => side * (Number.isFinite(edge) && edge * side > 0 && edge * side < MAX_HALF_ROAD ? Math.max(edge * side, DRIVEN) : DRIVEN)
  const inView = ([latitude, longitude]) => latitude > view[0] - 0.0003 && latitude < view[2] + 0.0003 && longitude > view[1] - 0.0004 && longitude < view[3] + 0.0004
  ctx.save()
  ctx.fillStyle = SURFACE
  for (const key of index.tiles) {
    const [i, j] = key.split("_").map(Number)
    if (i * deg > view[2] || (i + 1) * deg < view[0] || j * deg > view[3] || (j + 1) * deg < view[1]) continue
    for (const f of layers.aligned.get(key) || []) {
      if ((f.k !== "turn" && f.k !== "road") || !Array.isArray(f.e) || !Array.isArray(f.h) || f.e.length !== f.p.length || f.h.length !== f.p.length) continue
      let last = null
      ctx.beginPath()
      f.p.forEach((p, n) => {
        if (!inView(p) || !Number.isFinite(f.h[n])) { last = null; return }
        const heading = f.h[n] * Math.PI / 180, scale = metersPerDegree * Math.cos(p[0] * Math.PI / 180)
        const at = (right) => pixel({ latitude: p[0] - right * Math.sin(heading) / metersPerDegree, longitude: p[1] + right * Math.cos(heading) / scale })
        const here = [at(reach(f.e[n]?.[0], -1)), at(reach(f.e[n]?.[1], 1))]
        if (last) {
          ctx.moveTo(...last[0]); ctx.lineTo(...here[0]); ctx.lineTo(...here[1]); ctx.lineTo(...last[1]); ctx.closePath()
        }
        last = here
      })
      ctx.fill()
    }
  }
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
      ctx.beginPath()
      f.p.forEach(([latitude, longitude], k) => {
        const xy = pixel({ latitude, longitude })
        if (k) ctx.lineTo(xy[0], xy[1])
        else ctx.moveTo(xy[0], xy[1])
      })
      ctx.setLineDash(driver ? [] : [5, 5])
      ctx.strokeStyle = driver ? TURN_DRIVER : TURN_CAR_ONLY
      ctx.lineWidth = map.zoom >= 15 ? 3 : 2
      ctx.globalAlpha = 0.85
      ctx.stroke()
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

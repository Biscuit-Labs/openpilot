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
const AREA = { fill: "rgba(192, 139, 255, 0.22)", stroke: "rgba(192, 139, 255, 0.8)" }

const $ = (id) => document.getElementById(id)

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
    try {
      const [z, x, y] = key.split("/").map(Number)
      const parts = await Promise.all([[0, 0], [1, 0], [0, 1], [1, 1]].map(async ([dx, dy]) => {
        const response = await fetch(`${BASEMAP}/${z + 1}/${2 * x + dx}/${2 * y + dy}.png`, { signal: controller.signal })
        if (!response.ok) throw new Error(`HTTP ${response.status}`)
        return [await createImageBitmap(await response.blob()), dx, dy]
      }))
      const canvas = document.createElement("canvas")
      canvas.width = canvas.height = 2 * TILE_PX
      const ctx = canvas.getContext("2d")
      for (const [image, dx, dy] of parts) { ctx.drawImage(image, dx * TILE_PX, dy * TILE_PX); image.close() }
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
const layers = new LaneLayers({
  // LaneLayers asks for Galaxy's API paths; the version keeps a rebuilt map from being drawn from the browser's cache
  fetcher: (path) => getJson(`./v1/map/tiles/${path.split("/").pop()}?v=${encodeURIComponent(index.version)}`),
  redraw: () => map.requestDraw(),
})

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

map.afterTiles = (ctx, pixel) => {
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
  layers.draw(map, ctx, pixel)
  showHint()
}

async function poll() {
  try {
    const next = await getJson("./v1/map/index.json", { cache: "no-cache" })
    index = { version: String(next.version), tile_deg: next.tile_deg, tiles: Object.keys(next.tiles) }
    layers.setStatus({ segments: [], aligned: index })
    $("summary").textContent = `${index.tiles.length} map tiles · version ${index.version}`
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
poll()

import assert from "node:assert/strict"
import { LaneLayers, LaneMapPage, tileFetcher } from "../web/js/lane-map.js"

const tick = () => new Promise((resolve) => setTimeout(resolve, 0))
const map = { canvas: { clientWidth: 100, clientHeight: 100 }, zoom: 9, theme: "dark",
  pointAt: (x, y) => ({ latitude: 10.29 - y * 0.0004, longitude: 10.21 + x * 0.0004 }) }
const ctx = new Proxy({}, { get: () => () => {}, set: () => true })
const tiles = Array.from({ length: 40 }, (_, i) => `${200 + i % 8}_${200 + Math.floor(i / 8)}`)

async function run(options, index) {
  const asked = []
  let busy = 0, most = 0
  const layers = new LaneLayers({ ...options, redraw: () => layers.draw(map, ctx, () => [0, 0]),
    fetcher: async (path) => { asked.push(path); most = Math.max(most, ++busy); await tick(); busy--; return { features: [] } } })
  layers.setStatus({ segments: [], aligned: index })
  layers.draw(map, ctx, () => [0, 0])
  for (let i = 0; i < 100; i++) await tick()
  return { layers, asked, most }
}

const index = { version: "a", tile_deg: 0.05, tiles }
const all = await run({ preload: true }, index)
assert.equal(all.asked.length, 40)                    // the whole map, each tile once
assert.equal(all.layers.aligned.size, 40)
assert.ok(all.most <= 3)
assert.match(all.asked[0], /205_204/)                 // from the middle of the view outward
assert.equal((await run({}, index)).asked.length, 0)  // only where it is asked for
const huge = { ...index, tiles: Array.from({ length: 500 }, (_, i) => `${i}_1`) }
assert.equal((await run({ preload: true }, huge)).asked.length, 0)

const calls = []
const fetcher = tileFetcher(() => ({ version: "v 1", shas: { "1_2": "abc" } }), async (...args) => { calls.push(args) })
await fetcher("./api/lane-map/aligned/1_2.json")
await fetcher("./api/lane-map/aligned/3_4.json")
await fetcher("./api/lane-map/segment/x")
assert.equal(calls[0][0], "./api/lane-map/aligned/1_2.json?v=abc")
assert.equal(calls[0][1].request.cache, "default")
assert.equal(calls[1][0], "./api/lane-map/aligned/3_4.json?v=v%201")
assert.deepEqual(calls[2], ["./api/lane-map/segment/x"])
// The page: asks again at once while the device is still reading its segments, then every ten seconds
globalThis.document = { hidden: false, addEventListener() {} }
const answers = [false, false, true].map((complete) => ({ plotting: true, upload: true, segments: [], complete, aligned: index }))
const delays = [], realTimeout = globalThis.setTimeout, realFetch = globalThis.fetch
globalThis.fetch = async () => ({ ok: true, json: async () => answers.shift() })
globalThis.setTimeout = (fn, ms) => { if (ms === 100 || ms === 10000) { delays.push(ms); if (ms === 100) realTimeout(fn, 0); return 0 } return realTimeout(fn, ms) }
const page = { ...LaneMapPage.data(), mode: "local", $refs: {}, $nextTick: async () => {}, unauthorized() {} }
for (const [name, method] of Object.entries(LaneMapPage.methods)) page[name] = method.bind(page)
LaneMapPage.mounted.call(page)
await new Promise((resolve) => realTimeout(resolve, 50))
globalThis.setTimeout = realTimeout
globalThis.fetch = realFetch
assert.deepEqual(delays, [100, 100, 10000])
assert.equal(page.layers.preload, true)
assert.equal(page.layers.alignedIndex, index)
console.log("The lane map is loaded whole, once, and by version")

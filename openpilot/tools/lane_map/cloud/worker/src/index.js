// Lane-map host: a Cloudflare Worker over one R2 bucket.
//
//   POST   /v1/register                       device registers its public key under its dongle ID (trust on first use)
//   PUT    /v1/segments/<dongle>/<segment>    device uploads one packed segment extract, with a JWT signed by its key
//   GET    /v1/map/<path>                     anyone reads the published aligned map (map/ in the bucket)
//   GET    /v1/admin/list?prefix=&cursor=     the map builder lists objects          (Authorization: Bearer ADMIN_TOKEN)
//   GET    /v1/admin/object/<key>             ... reads one
//   PUT    /v1/admin/object/map/<path>        ... publishes map files
//   DELETE /v1/admin/object/<key>             ... removes one
//
// Bucket layout:
//   devices/<dongle>.json                     {"alg", "public_key", "registered"}
//   uploads/<dongle>/<route>/<segment>.npz    custom metadata: format, uploaded
//   map/index.json, map/tiles/<lat>_<lon>.json
//
// Settings (wrangler.toml [vars] and secrets): ADMIN_TOKEN (secret, required for /v1/admin), ALLOW_DONGLES (optional,
// comma-separated dongle IDs allowed to register; unset or "*" lets any device register), MAX_UPLOAD_BYTES.

const DONGLE = /^[0-9a-f]{16}$/
const SEGMENT = /^((?:[0-9a-f]{8}--[0-9a-f]{10})|(?:\d{4}-\d{2}-\d{2}--\d{2}-\d{2}-\d{2}))--(\d{1,6})$/
const MAP_PATH = /^(?:index\.json|tiles\/-?\d{1,4}_-?\d{1,4}\.json)$/
const ALGS = {
  RS256: { import: { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, verify: { name: "RSASSA-PKCS1-v1_5" } },
  ES256: { import: { name: "ECDSA", namedCurve: "P-256" }, verify: { name: "ECDSA", hash: "SHA-256" } },
}
const CLOCK_SKEW_S = 300

const json = (status, body, headers = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } })

function b64urlDecode(text) {
  const pad = "=".repeat((4 - (text.length % 4)) % 4)
  const raw = atob(text.replace(/-/g, "+").replace(/_/g, "/") + pad)
  return Uint8Array.from(raw, (c) => c.charCodeAt(0))
}

function pemToDer(pem) {
  const body = pem.replace(/-----BEGIN PUBLIC KEY-----|-----END PUBLIC KEY-----|\s+/g, "")
  if (!/^[A-Za-z0-9+/=]+$/.test(body)) throw new Error("not a PEM public key")
  return Uint8Array.from(atob(body), (c) => c.charCodeAt(0))
}

async function importKey(alg, pem) {
  const spec = ALGS[alg]
  if (!spec) throw new Error("unsupported algorithm")
  return crypto.subtle.importKey("spki", pemToDer(pem), spec.import, false, ["verify"])
}

// Verifies a compact JWS and returns its payload, or throws.
async function verifyJwt(token, alg, key, dongle) {
  const parts = token.split(".")
  if (parts.length !== 3) throw new Error("malformed token")
  const header = JSON.parse(new TextDecoder().decode(b64urlDecode(parts[0])))
  if (header.alg !== alg) throw new Error("wrong algorithm")
  const ok = await crypto.subtle.verify(ALGS[alg].verify, key, b64urlDecode(parts[2]),
    new TextEncoder().encode(`${parts[0]}.${parts[1]}`))
  if (!ok) throw new Error("bad signature")
  const payload = JSON.parse(new TextDecoder().decode(b64urlDecode(parts[1])))
  const now = Date.now() / 1000
  if (payload.identity !== dongle) throw new Error("token is for another device")
  if (payload.aud !== "lane-map") throw new Error("token is for another service")
  if (typeof payload.exp !== "number" || payload.exp < now - CLOCK_SKEW_S) throw new Error("token expired")
  if (typeof payload.nbf === "number" && payload.nbf > now + CLOCK_SKEW_S) throw new Error("token not yet valid")
  if (typeof payload.exp === "number" && typeof payload.iat === "number" && payload.exp - payload.iat > 24 * 3600) {
    throw new Error("token lives too long")
  }
  return payload
}

function timingSafeEqual(a, b) {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b)
  if (x.length !== y.length) return false
  let diff = 0
  for (let i = 0; i < x.length; i++) diff |= x[i] ^ y[i]
  return diff === 0
}

function allowed(env, dongle) {
  const list = (env.ALLOW_DONGLES || "*").trim()
  return list === "*" || list.split(",").map((s) => s.trim()).includes(dongle)
}

async function register(request, env) {
  let body
  try { body = await request.json() } catch { return json(400, { error: "expected JSON" }) }
  const { dongle_id: dongle, alg, public_key: pem } = body || {}
  if (!DONGLE.test(dongle || "") || !ALGS[alg] || typeof pem !== "string" || pem.length > 4096) {
    return json(400, { error: "expected dongle_id, alg (RS256 or ES256) and public_key" })
  }
  if (!allowed(env, dongle)) return json(403, { error: "this device is not allowed to register" })
  try { await importKey(alg, pem) } catch (e) { return json(400, { error: `public key: ${e.message}` }) }
  const key = `devices/${dongle}.json`
  const existing = await env.BUCKET.get(key)
  if (existing) {
    const saved = await existing.json()
    if (saved.alg === alg && saved.public_key.trim() === pem.trim()) return json(200, { registered: true })
    return json(409, { error: "this dongle ID is registered with another key; ask the map owner to reset it" })
  }
  const putRes = await env.BUCKET.put(key, JSON.stringify({ alg, public_key: pem, registered: new Date().toISOString() }),
    { httpMetadata: { contentType: "application/json" }, onlyIf: { etagDoesNotMatch: "*" } })
  if (putRes === null) {
    const raced = await env.BUCKET.get(key)
    if (raced) {
      const saved = await raced.json()
      if (saved.alg === alg && saved.public_key.trim() === pem.trim()) return json(200, { registered: true })
    }
    return json(409, { error: "this dongle ID is registered with another key; ask the map owner to reset it" })
  }
  return json(201, { registered: true })
}

async function upload(request, env, dongle, segment) {
  if (!DONGLE.test(dongle) || !SEGMENT.test(segment)) return json(400, { error: "bad dongle or segment name" })
  const auth = request.headers.get("authorization") || ""
  if (!auth.startsWith("JWT ")) return json(401, { error: "missing token" })
  const device = await env.BUCKET.get(`devices/${dongle}.json`)
  if (!device) return json(401, { error: "device is not registered" })
  const saved = await device.json()
  try {
    await verifyJwt(auth.slice(4).trim(), saved.alg, await importKey(saved.alg, saved.public_key), dongle)
  } catch (e) {
    return json(401, { error: e.message })
  }
  const limit = Number(env.MAX_UPLOAD_BYTES || 8 * 1024 * 1024)
  const declared = Number(request.headers.get("content-length") || 0)
  if (declared > limit) return json(413, { error: `larger than ${limit} bytes` })
  const body = new Uint8Array(await request.arrayBuffer())
  if (body.length > limit) return json(413, { error: `larger than ${limit} bytes` })
  if (body.length < 4 || body[0] !== 0x50 || body[1] !== 0x4b) return json(400, { error: "expected an .npz (zip) body" })
  const route = segment.match(SEGMENT)[1]
  await env.BUCKET.put(`uploads/${dongle}/${route}/${segment}.npz`, body, {
    httpMetadata: { contentType: "application/octet-stream" },
    customMetadata: { format: (request.headers.get("x-lane-map-format") || "").slice(0, 8), uploaded: new Date().toISOString() },
  })
  return json(201, { stored: segment })
}

async function readMap(env, path) {
  if (!MAP_PATH.test(path)) return json(404, { error: "not found" })
  const object = await env.BUCKET.get(`map/${path}`)
  if (!object) return json(404, { error: "not found" })
  return new Response(object.body, {
    headers: {
      "content-type": "application/json", "cache-control": "public, max-age=300",
      "access-control-allow-origin": "*", etag: object.httpEtag,
    },
  })
}

async function admin(request, env, url, rest) {
  const auth = request.headers.get("authorization") || ""
  if (!env.ADMIN_TOKEN || !auth.startsWith("Bearer ") || !timingSafeEqual(auth.slice(7).trim(), env.ADMIN_TOKEN)) {
    return json(401, { error: "admin token required" })
  }
  if (rest === "list" && request.method === "GET") {
    const listed = await env.BUCKET.list({
      prefix: url.searchParams.get("prefix") || "", cursor: url.searchParams.get("cursor") || undefined,
      limit: 1000, include: ["customMetadata"],
    })
    return json(200, {
      objects: listed.objects.map((o) => ({ key: o.key, size: o.size, uploaded: o.uploaded, etag: o.etag, meta: o.customMetadata })),
      cursor: listed.truncated ? listed.cursor : null,
    })
  }
  if (rest.startsWith("object/")) {
    const key = decodeURIComponent(rest.slice("object/".length))
    if (!key || key.includes("..")) return json(400, { error: "bad key" })
    if (request.method === "GET") {
      const object = await env.BUCKET.get(key)
      return object ? new Response(object.body, { headers: { "content-type": "application/octet-stream" } }) : json(404, { error: "not found" })
    }
    if (request.method === "PUT") {
      if (!key.startsWith("map/")) return json(403, { error: "only map/ is writable here" })
      await env.BUCKET.put(key, request.body, { httpMetadata: { contentType: "application/json" } })
      return json(201, { stored: key })
    }
    if (request.method === "DELETE") {
      await env.BUCKET.delete(key)
      return json(200, { deleted: key })
    }
  }
  return json(404, { error: "not found" })
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url)
    const path = url.pathname
    try {
      if (path === "/v1/register" && request.method === "POST") return await register(request, env)
      let m = path.match(/^\/v1\/segments\/([^/]+)\/([^/]+)$/)
      if (m && request.method === "PUT") return await upload(request, env, m[1], m[2])
      if (path.startsWith("/v1/map/") && request.method === "GET") return await readMap(env, path.slice("/v1/map/".length))
      if (path.startsWith("/v1/admin/")) return await admin(request, env, url, path.slice("/v1/admin/".length))
      if (path === "/" || path === "/v1") return json(200, { service: "lane-map", version: 1 })
      return json(404, { error: "not found" })
    } catch (e) {
      return json(500, { error: "internal error" })
    }
  },
}

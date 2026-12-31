# Lane-map host

Devices plot lane lines while parked (`starpilot/lane_map`, process `lane_mapd`) and upload one packed extract per
segment, about 100 KB per minute of driving (6 MB per hour). The host stores them; `build.py` (on a Mac or VPS, from
cron) turns them into an aligned map and publishes it back through the host; devices download the tiles for the area
they drove, and Galaxy's Lane Map page draws both.

```
device (lane_mapd) --PUT segment, JWT--> Worker --> R2 uploads/<dongle>/<route>/<segment>.npz
build.py <--admin API-- Worker: sync -> odometry -> align (new drives against the last map) -> export -> publish map/index.json, map/tiles/*.json
device <--GET /v1/map/...-- Worker (public, cached 5 min)
```

## Self-hosted (Docker Compose)

`selfhost/` runs the same API on your own server: `server.py` is the Worker over a directory instead of R2, and a
second container runs `build.py` against it every hour (`--joint` once a week), so no Mac cron is needed. The first run after
a change to the odometry (`odometry.MODEL`) rebuilds every drive and solves them together by itself.

```
openpilot/tools/lane_map/cloud/selfhost/deploy.sh [root@192.168.2.250] [/mnt/nvme/docker/containers/lane-map]
```

It copies the lane_map code to the server, writes `.env` with a fresh `ADMIN_TOKEN` the first time, and runs
`docker compose up -d --build`; run it again after changing the lane_map code. On the server, `data/` holds the
bucket's keys as files (`devices/`, `uploads/`, `map/`), `work/` holds build.py's state, and `.env` holds the
settings (`ADMIN_TOKEN`, `ALLOW_DONGLES`, `LANE_MAP_PORT` (8790), `BUILD_INTERVAL`, `JOINT_DAYS`). To reset a
device, delete `data/devices/<dongle>.json`. Devices accept plain `http://` only for a private LAN IP or a tailnet
address: set the device's host on Galaxy's Lane Map page (Settings) to e.g. `http://192.168.2.250:8790`, and it uploads
and downloads the map only while on that network. For anywhere else, use Tailscale (below), or put the host behind
TLS (a tunnel or reverse proxy).

### Web map

Open the host in a browser (`http://192.168.2.250:8790/`, or its Tailscale address) to see the published map: every
drive's lane lines and road edges, merged, over OpenStreetMap. It is the "Shared aligned" layer of Galaxy's Lane Map
page, drawn by the same code: `deploy.sh` copies Galaxy's `lane-map.js` and `navigation-map.js` into the image, so
deploy again after changing them. The page checks for a new map every minute. Lines start at zoom 12; further out it
shades the areas the map covers. From zoom 15 lane lines show as painted, yellow or white and dashed or solid, where a
drive's video was read. Those no video shows are purple, like the road edges.

The same port answers `https://` too, because browsers often switch to it on their own. The certificate is self-signed
(`data/.meta/tls.pem`), so the browser warns once; choose to continue. Devices and Galaxy keep using `http://`.

It needs no login, like `/v1/map` itself, and shows roads only: uploaded drives, with their GPS tracks and times, stay
behind the admin token. The browser loads the street map from openstreetmap.org, which therefore sees the area being
viewed; without internet the lane lines still show on a plain background. The Cloudflare Worker has no web map.

### From anywhere: Tailscale

The device can join your tailnet itself (`starpilot/tailnet`, the `tailnetd` process), so the host stays private and
is still reached from any network. It runs Tailscale's own static build in userspace-networking mode while parked; only
lane-map requests to a tailnet address (`100.64.0.0/10` or `*.ts.net`) go through it.

1. On the server, join the tailnet (Unraid: the Tailscale plugin from Community Applications) and note its Tailscale IP
   (`tailscale ip -4`, a `100.x.y.z`) or MagicDNS name. The compose file publishes 8790 on every interface, so the
   container answers there as is.
2. In Galaxy, Lane Map > Settings > Tailscale: **Turn on**. While parked on Wi-Fi the device downloads Tailscale
   (38 MB, pinned version and SHA-256), then shows **Log in**; open it, sign in, and add the device (`comma-<dongle>`).
3. In the Tailscale admin console, turn off key expiry for the device, or it must log in again after about 180 days.
4. Set the lane-map host to `http://<server Tailscale IP>:8790` (or `http://<name>.<tailnet>.ts.net:8790`) and
   **Save & test**. Plain http is fine here: WireGuard encrypts the traffic end to end.

Tailscale runs only while the car is parked, like the uploads themselves. To upgrade it, change `VERSION` and
`SHA256` in `starpilot/tailnet/install.py` (from `https://pkgs.tailscale.com/stable/?mode=json` and the tarball's
`.sha256`).

## Deploy on Cloudflare (once)

Needs a Cloudflare account (R2's free tier is 10 GB of storage, about 1,600 hours of driving, and no egress fees).

```
cd openpilot/tools/lane_map/cloud/worker
npx wrangler login
npx wrangler r2 bucket create lane-map
npx wrangler secret put ADMIN_TOKEN          # a long random string, e.g. openssl rand -hex 32; build.py uses it
npx wrangler deploy                          # prints https://lane-map.<account>.workers.dev
```

Then put that URL in `DEFAULT_HOST` in `openpilot/starpilot/lane_map/cloud.py`, so every device on this fork uploads
by default. A single device can override it with the `LaneMapUploadUrl` param (an `https://` URL, or `http://` with a private LAN IP or a tailnet address).

To accept only your own devices, set `ALLOW_DONGLES` in `wrangler.toml` to a comma-separated list of dongle IDs and
deploy again. With `*`, any device running the fork can register.

## Build the map (cron)

```
export LANE_MAP_HOST=https://lane-map.<account>.workers.dev LANE_MAP_ADMIN_TOKEN=...
cd ~/Documents/openpilot
PYTHONPATH=.:opendbc_repo ~/lane_map_data/venv/bin/python openpilot/tools/lane_map/cloud/build.py            # new drives
PYTHONPATH=.:opendbc_repo ~/lane_map_data/venv/bin/python openpilot/tools/lane_map/cloud/build.py --joint    # weekly
```

Its state is in `~/lane_map_data/cloud` (`--work`). The venv needs numpy, scipy, pyproj, requests, pycapnp and zstandard.
Turn arrows and line types are read from the drives' video on konik (`video.py`), which needs ffmpeg and internet access; `--no-video`
leaves them out.

## Device identity

There is no shared secret on devices or in the repository. A device registers the public half of the key pair it
already has (the active cloud provider's, else `/persist/comma/id_rsa`) under its dongle ID the first time it
uploads (trust on first use), and signs each upload with a one-hour JWT (`aud: lane-map`). The Worker checks the
signature, the dongle ID and the expiry. A dongle ID that is already registered with another key gets 409. To reset
one, delete `devices/<dongle>.json` in the bucket.

The map is public to anyone who has the URL: it contains road geometry only, not routes or times. Uploads are not
public: they hold each drive's GPS track and times, and only the admin token reads them.

## Bucket layout

| key | written by | contents |
|---|---|---|
| `devices/<dongle>.json` | Worker, on register | `{alg, public_key, registered}` |
| `uploads/<dongle>/<route>/<segment>.npz` | device | `extract.pack()` of one segment |
| `map/index.json` | build.py | `{version, tile_deg, tiles: {<lat>_<lon>: {bytes, features}}}` |
| `map/tiles/<lat>_<lon>.json` | build.py | `{features: [{k, i, p: [[lat, lon], ...], d}]}`, `geometry.py`'s format |

Tiles are `tile_deg` (0.05) degrees square; the key is `floor(lat / 0.05)_floor(lon / 0.05)`.

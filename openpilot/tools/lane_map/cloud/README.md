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
second container runs `build.py` against it every hour (`--joint` once a week), so no Mac cron is needed.

```
openpilot/tools/lane_map/cloud/selfhost/deploy.sh [root@192.168.2.250] [/mnt/nvme/docker/containers/lane-map]
```

It copies the lane_map code to the server, writes `.env` with a fresh `ADMIN_TOKEN` the first time, and runs
`docker compose up -d --build`; run it again after changing the lane_map code. On the server, `data/` holds the
bucket's keys as files (`devices/`, `uploads/`, `map/`), `work/` holds build.py's state, and `.env` holds the
settings (`ADMIN_TOKEN`, `ALLOW_DONGLES`, `LANE_MAP_PORT` (8790), `BUILD_INTERVAL`, `JOINT_DAYS`). To reset a
device, delete `data/devices/<dongle>.json`. Devices accept plain `http://` only for a private LAN IP: set the
device's host on Galaxy's Lane Map page (Settings) to e.g. `http://192.168.2.250:8790`, and it uploads and downloads
the map only while on that network. For anywhere else, put the host behind TLS (a tunnel or reverse proxy).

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
by default. A single device can override it with the `LaneMapUploadUrl` param (an `https://` URL, or `http://` with a private LAN IP).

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

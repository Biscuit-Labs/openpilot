# One image for both services: the host (server.py) and the map builder (builder.sh -> build.py).
# The build context is the deploy directory that deploy.sh fills: src/ holds the two lane_map packages,
# web/ the web map with Galaxy's map code in web/galaxy.
FROM python:3.12-slim

RUN pip install --no-cache-dir numpy scipy pyproj requests cryptography pyjwt

ENV PYTHONPATH=/src PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=4
COPY src /src
COPY server.py builder.sh /app/
COPY web /app/web
RUN chmod +x /app/builder.sh && useradd --uid 1000 --no-create-home lanemap
USER lanemap

# Radar Dengue on Cloud Run: the API, the scanner with its detectors, the app and the landing pages, in one image.
# Build and deploy: deploy/deploy.sh, or deploy/quick.sh for a code-only change (details in deploy/README.md).
#
# Two stages. "base" holds everything that changes rarely: system libraries, Python packages, the numba cache, the
# detector weights and the place-register extracts. The last stage adds the code on top. deploy/quick.sh builds
# "base" once on Cloud Build and then adds the code as one layer itself, without a Docker build.
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Shared libraries the slim image lacks: rasterio's bundled GDAL needs libexpat.
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 libgomp1 && rm -rf /var/lib/apt/lists/*

# CPU-only PyTorch first, so rfdetr does not pull the CUDA build (several GB more). Versions match the local .venv.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 torchvision==0.29.2
COPY requirements.txt ./
RUN grep -v '^statsmodels' requirements.txt > /tmp/req.txt \
 && pip install -r /tmp/req.txt rfdetr==1.12.1

# Importing pysheds.grid compiles its numba functions (about 60 s) and caches them in the image. numba keys
# that cache on the CPU name; "generic" makes the build machine's cache valid on Cloud Run's CPUs.
ENV NUMBA_CPU_NAME=generic
RUN python -c "import cv2, rasterio, pyproj, pysheds.grid, rfdetr"

# Detector weights and place-register extracts: not in git, and .dockerignore lets through only the files used.
# Esri tiles are cached in scanner/cache/, inside the container only: they never reach the bucket or git.
COPY scanner/detector/runs/pools028 scanner/detector/runs/pools028
COPY scanner/detector/runs/tanks028 scanner/detector/runs/tanks028
COPY scanner/cache/places scanner/cache/places

# The server reads PORT (Cloud Run sets it).
ENV PORT=8080
CMD ["python", "-I", "api/server.py", "--host", "0.0.0.0"]

# Code, pages and the bundled example. .dockerignore keeps out caches, research data and eval imagery.
FROM base
COPY . .

# The commit the image was built from: deploy/deploy.sh passes it, /health shows it. In this stage, so the base
# image does not change with every commit.
ARG RADAR_COMMIT=unknown
ENV RADAR_COMMIT=$RADAR_COMMIT

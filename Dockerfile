# Radar Dengue on Cloud Run: the API, the scanner with its detectors, the app and the landing pages, in one image.
# Build and deploy: deploy/deploy.sh (details in deploy/README.md).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Shared libraries the slim image lacks: rasterio's bundled GDAL needs libexpat.
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 libgomp1 && rm -rf /var/lib/apt/lists/*

# CPU-only PyTorch first, so rfdetr does not pull the CUDA build (several GB more). Versions match the local .venv.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 torchvision==0.29.2
COPY requirements.txt ./
RUN grep -v '^statsmodels' requirements.txt > /tmp/req.txt \
 && pip install -r /tmp/req.txt rfdetr==1.12.1

# Code, pages and the bundled example. .dockerignore keeps out caches, research data and eval imagery.
COPY . .

# Esri tiles are cached here, inside the container only: they never reach the scan cache bucket or git.
# Importing pysheds.grid compiles its numba functions (about 60 s) and caches them in the image. numba keys
# that cache on the CPU name; "generic" makes the build machine's cache valid on Cloud Run's CPUs.
ENV NUMBA_CPU_NAME=generic
RUN mkdir -p scanner/cache && python -c "import cv2, rasterio, pyproj, pysheds.grid, rfdetr"

# The server reads PORT (Cloud Run sets it).
ENV PORT=8080
CMD ["python", "-I", "api/server.py", "--host", "0.0.0.0"]

# The commit the image was built from: deploy/deploy.sh passes it, /health shows it.
ARG RADAR_COMMIT=unknown
ENV RADAR_COMMIT=$RADAR_COMMIT

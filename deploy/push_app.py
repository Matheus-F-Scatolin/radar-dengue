"""Put the code on top of the base image as one layer, straight in Artifact Registry, with no Docker build.

Usage: python3 -I deploy/push_app.py BASE IMAGE [KEY=VALUE ...]

BASE and IMAGE are full references (host/project/repo/name:tag); each KEY=VALUE is set in the image's
environment, as the Dockerfile's last stage sets RADAR_COMMIT.

The layer holds what `gcloud builds submit` would upload (.gcloudignore, which includes .dockerignore), less the
Dockerfile and the weights and place extracts that the base image already holds, under /app. That is the same set
the Dockerfile's last stage copies. The base layers stay where they are in the registry: only the code layer
(about 25 MB) and a new config and manifest are sent. Called by deploy/quick.sh.
"""

import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request

IN_BASE = ("scanner/detector/runs/", "scanner/cache/")  # the base image holds these
NOT_IN_IMAGE = {"Dockerfile"}                           # .gcloudignore lets it up for Cloud Build only
MANIFEST_TYPES = ", ".join([
    "application/vnd.docker.distribution.manifest.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
])


def gcloud(*args):
    return subprocess.run(["gcloud", *args], check=True, capture_output=True, text=True).stdout


def split_ref(ref):
    host, _, rest = ref.partition("/")
    name, _, tag = rest.rpartition(":")
    return host, name, tag


class Registry:
    def __init__(self, host, token):
        self.base = f"https://{host}"
        self.auth = f"Bearer {token}"

    def call(self, method, url, data=None, headers=None, ok=(200,)):
        url = url if url.startswith("http") else self.base + url
        req = urllib.request.Request(url, data=data, method=method, headers={"Authorization": self.auth,
                                                                          **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            if e.code in ok:
                return e.code, e.headers, e.read()
            raise SystemExit(f"{method} {url}: HTTP {e.code} {e.read()[:300]!r}")

    def has_blob(self, name, digest):
        status, _, _ = self.call("HEAD", f"/v2/{name}/blobs/{digest}", ok=(200, 404))
        return status == 200

    def put_blob(self, name, data):
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        if not self.has_blob(name, digest):
            _, headers, _ = self.call("POST", f"/v2/{name}/blobs/uploads/", ok=(202,))
            loc = headers["Location"]
            loc += ("&" if "?" in loc else "?") + "digest=" + digest
            self.call("PUT", loc, data, {"Content-Type": "application/octet-stream"}, ok=(201,))
        return digest


def code_layer(files):
    """A gzipped tar of the files under app/, owned by root, with their parent directories. Returns
    (compressed bytes, sha256 of the uncompressed tar)."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        dirs = set()
        for f in files:
            d = os.path.dirname(f)
            while d:
                dirs.add(d)
                d = os.path.dirname(d)
        for path in sorted(dirs) + files:
            info = tar.gettarinfo(path, arcname="app/" + path)
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            if info.isreg():
                with open(path, "rb") as fh:
                    tar.addfile(info, fh)
            else:
                tar.addfile(info)
    tar_bytes = raw.getvalue()
    gz = io.BytesIO()
    with gzip.GzipFile(fileobj=gz, mode="wb", compresslevel=6, mtime=0) as z:
        z.write(tar_bytes)
    return gz.getvalue(), "sha256:" + hashlib.sha256(tar_bytes).hexdigest()


def main():
    if len(sys.argv) < 3 or not all("=" in a for a in sys.argv[3:]):
        raise SystemExit(__doc__)
    base_ref, image_ref, env = sys.argv[1], sys.argv[2], dict(a.split("=", 1) for a in sys.argv[3:])
    host, base_name, base_tag = split_ref(base_ref)
    host2, name, tag = split_ref(image_ref)
    if host2 != host:
        raise SystemExit("BASE and IMAGE must be in the same registry")

    t0 = time.time()
    files = [f for f in gcloud("meta", "list-files-for-upload").splitlines()
             if f and f not in NOT_IN_IMAGE and not f.startswith(IN_BASE)]
    layer, diff_id = code_layer(files)

    reg = Registry(host, gcloud("auth", "print-access-token").strip())
    _, _, body = reg.call("GET", f"/v2/{base_name}/manifests/{base_tag}", headers={"Accept": MANIFEST_TYPES})
    manifest = json.loads(body)
    if "layers" not in manifest:
        raise SystemExit(f"{base_ref} is not a single-platform image manifest")
    _, _, body = reg.call("GET", f"/v2/{base_name}/blobs/{manifest['config']['digest']}")
    config = json.loads(body)

    if base_name != name:  # base layers live in another repository: mount them across
        for d in manifest["layers"]:
            if not reg.has_blob(name, d["digest"]):
                reg.call("POST", f"/v2/{name}/blobs/uploads/?mount={d['digest']}&from={base_name}", ok=(201,))

    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    config["created"] = now
    config["rootfs"]["diff_ids"].append(diff_id)
    config.setdefault("history", []).append({"created": now, "created_by": "deploy/push_app.py: COPY . /app"})
    run = config.setdefault("config", {})
    run["Env"] = [e for e in run.get("Env") or [] if e.split("=", 1)[0] not in env] + [f"{k}={v}" for k, v in env.items()]
    config_bytes = json.dumps(config, separators=(",", ":")).encode()

    oci = manifest.get("mediaType", "").startswith("application/vnd.oci")
    layer_type = ("application/vnd.oci.image.layer.v1.tar+gzip" if oci
                  else "application/vnd.docker.image.rootfs.diff.tar.gzip")
    manifest["config"] = {**manifest["config"], "digest": reg.put_blob(name, config_bytes),
                          "size": len(config_bytes)}
    manifest["layers"].append({"mediaType": layer_type, "digest": reg.put_blob(name, layer), "size": len(layer)})
    media_type = manifest.get("mediaType") or "application/vnd.oci.image.manifest.v1+json"
    manifest_bytes = json.dumps(manifest, separators=(",", ":")).encode()
    reg.call("PUT", f"/v2/{name}/manifests/{tag}", manifest_bytes, {"Content-Type": media_type}, ok=(201,))

    digest = "sha256:" + hashlib.sha256(manifest_bytes).hexdigest()
    print(f"code layer: {len(files)} files, {len(layer) / 1e6:.1f} MB, pushed in {time.time() - t0:.1f} s",
          file=sys.stderr)
    print(f"{host}/{name}@{digest}")


if __name__ == "__main__":
    main()

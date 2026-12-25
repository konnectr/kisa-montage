"""Publish the static files in main, leaving previous hashed assets available."""
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

BUCKET = "smirnovproduction.ru"
ACCOUNT = "ajerd3r0brs9a88aod8b"
MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".glb": "model/gltf-binary",
    ".mp4": "video/mp4",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".svg": "image/svg+xml",
}


def token():
    audience = "https://github.com/" + os.environ["GITHUB_REPOSITORY"]
    endpoint = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&" + urlencode({"audience": audience})
    request = Request(endpoint, headers={
        "Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]
    })
    with urlopen(request, timeout=30) as response:
        jwt = json.load(response)["value"]
    form = urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "audience": ACCOUNT,
        "subject_token": jwt,
        "subject_token_type": "urn:ietf:params:oauth:token-type:id_token",
    }).encode()
    with urlopen("https://auth.yandex.cloud/oauth/token", form, timeout=30) as response:
        return json.load(response)["access_token"]


def publish(path, iam):
    url = f"https://storage.yandexcloud.net/{BUCKET}/{quote(path.as_posix())}"
    data = path.read_bytes()
    cache = "no-cache" if path.name == "index.html" else "public, max-age=3600"
    if path.parts[0] == "assets":
        cache = "public, max-age=31536000, immutable"
    request = Request(url, method="PUT", data=data, headers={
        "Authorization": "Bearer " + iam,
        "Content-Type": MIME[path.suffix],
        "Cache-Control": cache,
    })
    for attempt in range(4):
        try:
            with urlopen(request, timeout=60) as response:
                response.read()
            with urlopen(url, timeout=60) as response:
                if response.read() != data:
                    raise OSError(f"Verification failed for {path}")
            print(f"Verified {path}", flush=True)
            return
        except HTTPError as error:
            if error.code not in (408, 429, 500, 502, 503, 504) or attempt == 3:
                raise
        except (URLError, OSError):
            if attempt == 3:
                raise
        time.sleep(2 ** attempt)


if __name__ == "__main__":
    index = Path("index.html")
    if not index.is_file() or index.is_symlink() or BUCKET not in index.read_text():
        raise SystemExit("Expected the production index.html")
    files = [Path("kisa.webp"), Path("og.jpg")]
    for folder in ("assets", "models", "video"):
        files.extend(sorted(Path(folder).rglob("*")))
    files = [p for p in files if p.is_file()]
    for path in files:
        if path.suffix not in MIME or path.is_symlink() or not path.resolve().is_relative_to(Path.cwd()):
            raise SystemExit(f"Unexpected file: {path}")
    iam = token()
    for path in [*files, index]:
        publish(path, iam)

"""
Fail if the Helm chart names an image that cannot be pulled.

`helm lint` and `helm template` check that the chart renders, never that what it
renders exists. Both passed in CI while four of the five images the chart named
could not be pulled:

    ghcr.io/bitnami/postgresql:16.4.0-debian-12-r14     403
    ghcr.io/bitnami/redis:7.2.5-debian-12-r4            403
    ghcr.io/anomalyco/property-cortex-backend:latest    403
    ghcr.io/anomalyco/property-cortex-frontend:latest   403

The chart has never been deployed, so nothing else would have found out.

This renders every environment, collects each image, and asks its registry for
the manifest — anonymously, as a cluster with no pull secrets would. A HEAD
request does not count against Docker Hub's pull rate limit. The application's
own images are built from this repository at deploy time and nothing publishes
them, so they are listed rather than checked.

    python3 infra/helm/check_images.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CHART = Path(__file__).resolve().parent
ENVIRONMENTS = ("values-dev.yaml", "values-staging.yaml", "values-prod.yaml")
# Matched on the last path component, so the check follows the repository
# wherever its registry or namespace is configured.
FIRST_PARTY = {"property-cortex-backend", "property-cortex-frontend"}
DOCKER_HUB = {"docker.io": "registry-1.docker.io", "index.docker.io": "registry-1.docker.io"}
ACCEPT = ", ".join(
    [
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    ]
)
TIMEOUT = 20


def rendered_images() -> set[str]:
    images: set[str] = set()
    for environment in ENVIRONMENTS:
        rendered = subprocess.run(
            [
                "helm",
                "template",
                "property-cortex",
                str(CHART),
                "-f",
                str(CHART / "values.yaml"),
                "-f",
                str(CHART / environment),
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        for match in re.findall(r"^\s*image:\s*(\S+)\s*$", rendered, flags=re.MULTILINE):
            images.add(match.strip("\"'"))
    return images


def parse(image: str) -> tuple[str, str, str]:
    """(registry host, repository, tag or digest), with Docker Hub's defaults applied."""
    if "@" in image:
        name, reference = image.split("@", 1)
    else:
        slash, colon = image.rfind("/"), image.rfind(":")
        name, reference = (
            (image[:colon], image[colon + 1 :]) if colon > slash else (image, "latest")
        )
    first, _, rest = name.partition("/")
    if rest and ("." in first or ":" in first or first == "localhost"):
        registry, repository = first, rest
    else:
        registry, repository = "docker.io", name
    if registry == "docker.io" and "/" not in repository:
        repository = f"library/{repository}"
    return DOCKER_HUB.get(registry, registry), repository, reference


def _head(url: str, headers: dict[str, str]) -> tuple[int, str | None]:
    request = urllib.request.Request(url, headers=headers, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, None
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("WWW-Authenticate")


def _anonymous_token(challenge: str, repository: str) -> str | None:
    fields = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
    if "realm" not in fields:
        return None
    query = {"scope": f"repository:{repository}:pull"}
    if "service" in fields:
        query["service"] = fields["service"]
    url = f"{fields['realm']}?{urllib.parse.urlencode(query)}"
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
            body = json.load(response)
    except urllib.error.HTTPError:
        # GHCR refuses a token outright for a package that does not exist or
        # is private; the manifest request below then fails, which is the answer.
        return None
    return body.get("token") or body.get("access_token")


def manifest_status(image: str) -> int:
    registry, repository, reference = parse(image)
    url = f"https://{registry}/v2/{repository}/manifests/{reference}"
    headers = {"Accept": ACCEPT}
    status, challenge = _head(url, headers)
    if status == 401 and challenge:
        token = _anonymous_token(challenge, repository)
        if token:
            headers["Authorization"] = f"Bearer {token}"
            status, _ = _head(url, headers)
    return status


def main() -> int:
    unpullable = []
    for image in sorted(rendered_images()):
        repository = parse(image)[1]
        if repository.rsplit("/", 1)[-1] in FIRST_PARTY:
            print(f"  skip  {image}  (built from this repository; not published)")
            continue
        status = manifest_status(image)
        print(f"  {status}   {image}")
        if status != 200:
            unpullable.append(image)
    if unpullable:
        print(f"\n{len(unpullable)} image(s) in the chart cannot be pulled:")
        for image in unpullable:
            print(f"  {image}")
        return 1
    print("\nEvery third-party image in the chart can be pulled.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

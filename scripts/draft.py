"""Build one immutable draft release. Never replace or publish an asset."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def prepare(tag, sha, existing_sha, releases, digest):
    """Choose a safe next step, including after a failed upload."""
    matches = [release for release in releases if release["tag_name"] == tag]
    if len(matches) > 1 or existing_sha not in (None, sha):
        raise ValueError("Duplicate releases or unexpected tag target")
    if not matches:
        return "create", None
    release = matches[0]
    if (
        not release["draft"]
        or release["target_commitish"] != sha
        or release["prerelease"] != preview(tag)
    ):
        raise ValueError("Refusing to edit a published or unrelated release")
    assets = release["assets"]
    if not assets:
        return "upload", release["id"]
    if (
        len(assets) == 1
        and assets[0]["name"] == "sagecoffee.zip"
        and assets[0].get("digest") == digest
    ):
        return "done", release["id"]
    raise ValueError("Unexpected asset. Inspect the existing draft manually.")


def preview(tag):
    return bool(re.search(r"(?:rc|beta|alpha|a|b)\d*$", tag))


def api(endpoint, *args):
    return json.loads(subprocess.check_output(["gh", "api", endpoint, *args]))


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ["GITHUB_SHA"]
    tag = (
        "v"
        + json.loads(Path("custom_components/sagecoffee/manifest.json").read_text())[
            "version"
        ]
    )
    if not re.fullmatch(r"v\d+\.\d+\.\d+(?:-?(?:rc|alpha|beta|a|b)\d*)?", tag):
        raise ValueError("Invalid release version")
    root = f"repos/{repo}"
    tags = api(f"{root}/git/matching-refs/tags/{tag}")
    existing = next(
        (t["object"]["sha"] for t in tags if t["ref"] == f"refs/tags/{tag}"), None
    )
    pages = api(f"{root}/releases?per_page=100", "--paginate", "--slurp")
    digest = "sha256:" + hashlib.sha256(Path("sagecoffee.zip").read_bytes()).hexdigest()
    action, rid = prepare(
        tag, sha, existing, [r for page in pages for r in page], digest
    )
    if action == "done":
        return
    if action == "create":
        release = api(
            f"{root}/releases",
            "-f",
            f"tag_name={tag}",
            "-f",
            f"name={tag}",
            "-f",
            f"target_commitish={sha}",
            "-F",
            "draft=true",
            "-F",
            f"prerelease={str(preview(tag)).lower()}",
            "-F",
            "generate_release_notes=true",
        )
        rid = release["id"]
    draft = api(f"{root}/releases/{rid}")
    if prepare(tag, sha, existing, [draft], digest) != ("upload", rid):
        raise ValueError("Draft changed before upload")
    api(
        f"https://uploads.github.com/{root}/releases/{rid}/assets?name=sagecoffee.zip",
        "-H",
        "Content-Type: application/zip",
        "--input",
        "sagecoffee.zip",
    )
    if prepare(tag, sha, existing, [api(f"{root}/releases/{rid}")], digest) != (
        "done",
        rid,
    ):
        raise ValueError("Failed release asset verification")


if __name__ == "__main__":
    main()

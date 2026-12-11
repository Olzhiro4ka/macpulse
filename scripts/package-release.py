"""Package the tracked release and locally built frontend with stable archive metadata."""

import argparse
import gzip
import hashlib
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="SemVer tag, e.g. v1.0.0")
    parser.add_argument("--out", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    if not re.fullmatch(r"v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", args.version):
        parser.error("Expected a stable SemVer tag, e.g. v1.0.0")
    root = Path(__file__).resolve().parents[1]
    build = root / "frontend" / "dist"
    if not (build / "index.html").is_file():
        parser.error("Build frontend/dist before packaging")
    args.out.mkdir(parents=True, exist_ok=True)
    name = f"macpulse-{args.version}-macos-arm64"
    archive = args.out / f"{name}.tar.gz"
    epoch = int(
        subprocess.check_output(
            ["git", "-C", str(root), "show", "-s", "--format=%ct", "HEAD"], text=True
        )
    )

    with tempfile.TemporaryFile() as tracked:
        subprocess.run(
            ["git", "-C", str(root), "archive", "--format=tar", "HEAD"], stdout=tracked, check=True
        )
        tracked.seek(0)
        with (
            tarfile.open(fileobj=tracked, mode="r:") as source,
            archive.open("wb") as target,
            gzip.GzipFile(filename="", fileobj=target, mode="wb", mtime=epoch) as compressed,
            tarfile.open(fileobj=compressed, mode="w") as packed,
        ):
            for entry in source:
                if not entry.isfile():
                    continue
                stream = source.extractfile(entry)
                entry.name = f"{name}/{entry.name}"
                entry.uid = entry.gid = 0
                entry.uname = entry.gname = "root"
                entry.mtime = epoch
                packed.addfile(entry, stream)
            for path in sorted(build.rglob("*")):
                if not path.is_file():
                    continue
                entry = packed.gettarinfo(str(path), arcname=f"{name}/{path.relative_to(root)}")
                entry.uid = entry.gid = 0
                entry.uname = entry.gname = "root"
                entry.mode = 0o644
                entry.mtime = epoch
                with path.open("rb") as stream:
                    packed.addfile(entry, stream)
    with archive.open("rb") as stream:
        checksum = hashlib.file_digest(stream, "sha256").hexdigest()
    (args.out / f"{archive.name}.sha256").write_text(f"{checksum}  {archive.name}\n")
    print(f"{archive.name} {checksum}")


if __name__ == "__main__":
    main()

"""Fail a Docker image build if core Seminar 2 FFmpeg features are missing."""

from __future__ import annotations

import subprocess
import sys


def listed_features(command: list[str], feature_column: int, marker_column: int | None = None) -> set[str]:
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    found = set()
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) <= feature_column:
            continue
        if marker_column is not None and (len(parts) <= marker_column or "->" not in parts[marker_column]):
            continue
        found.add(parts[feature_column])
    return found


def main() -> int:
    encoders = listed_features(["ffmpeg", "-hide_banner", "-encoders"], 1)
    filters = listed_features(["ffmpeg", "-hide_banner", "-filters"], 1, 2)
    required_encoders = {"libx264", "aac", "libmp3lame", "ac3"}
    required_filters = {"codecview", "histogram"}
    missing = sorted(required_encoders - encoders) + sorted(required_filters - filters)

    version = subprocess.run(
        ["ffmpeg", "-version"], check=True, capture_output=True, text=True
    ).stdout.splitlines()[0]
    print(f"Checking core Seminar 2 FFmpeg support: {version}")
    print("Encoders:", ", ".join(sorted(required_encoders & encoders)))
    print("Filters:", ", ".join(sorted(required_filters & filters)))
    if missing:
        print("ERROR: missing required FFmpeg capabilities: " + ", ".join(missing), file=sys.stderr)
        return 1

    optional_encoders = {"libvpx", "libvpx-vp9", "libx265", "libsvtav1"}
    print("Optional Seminar 3 encoders:")
    for encoder in sorted(optional_encoders):
        print(f"  {encoder}: {'available' if encoder in encoders else 'unavailable'}")
    print(f"  libvmaf filter: {'available' if 'libvmaf' in filters else 'unavailable'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

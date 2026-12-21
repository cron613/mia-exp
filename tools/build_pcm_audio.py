"""Predecode short frequently used Ogg files, checking the float samples exactly."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "game/python-packages"))
from mia_cue.audio_pcm import PCM_SOURCES


def samples(path):
    return subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
        "-c:a", "pcm_f32le", "-f", "f32le", "-",
    ])


def main():
    game = ROOT / "game"
    hashes = {}
    for source in PCM_SOURCES:
        original = game / source
        decoded = original.with_suffix(".wav")
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-i", str(original),
            "-map", "0:a:0", "-c:a", "pcm_f32le", str(decoded),
        ], check=True)
        if samples(original) != samples(decoded):
            raise RuntimeError(f"Decoded samples differ: {source}")
        hashes[source] = [hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in (original, decoded)]
    (game / "audio/pcm_variants.json").write_text(
        json.dumps(hashes, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

"""Verified, predecoded variants for frequently replayed short effects."""
import hashlib
import json


PCM_SOURCES = (
    "audio/mia_original/tick.ogg",
    "audio/mia_original/relay.ogg",
    "audio/mia_spaces/expectation_tick.ogg",
)


def load_pcm_variants(open_file):
    """Validate the small shipped files once; a missing or changed file uses Ogg."""
    try:
        with open_file("audio/pcm_variants.json") as manifest:
            hashes = json.loads(manifest.read())
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(hashes, dict):
        return {}
    variants = {}
    for source in PCM_SOURCES:
        target = source[:-4] + ".wav"
        try:
            with open_file(source) as original, open_file(target) as decoded:
                source_hash = hashlib.sha256(original.read(65537)).hexdigest()
                target_hash = hashlib.sha256(decoded.read(65537)).hexdigest()
            if hashes.get(source) == [source_hash, target_hash]:
                variants[source] = target
        except OSError:
            continue
    return variants

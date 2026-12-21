"""Optional Windows crypto acceleration using the system CNG provider."""
import ctypes
from functools import lru_cache
from pathlib import Path
import platform
import sys


_TAG_BYTES = 16
_MAX_U32 = (1 << 32) - 1


@lru_cache(maxsize=1)
def _library():
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        return None
    if platform.machine().lower() not in ("amd64", "x86_64"):
        return None
    try:
        library = ctypes.CDLL(str(Path(__file__).resolve().parent / "mia_native" / "mia_crypto_win_amd64.dll"))
        library.mia_crypto_abi.argtypes = []
        library.mia_crypto_abi.restype = ctypes.c_uint32
        if library.mia_crypto_abi() != 1:
            return None
        library.mia_aes256_gcm.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p,
                                         ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p,
                                         ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
        library.mia_aes256_gcm.restype = ctypes.c_int
        chain = getattr(library, "mia_slh_chain", None)
        if chain is not None:
            chain.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p,
                              ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
            chain.restype = ctypes.c_int
        return library
    except (OSError, AttributeError):
        return None


def encrypt(key, nonce, data, aad):
    if len(key) != 32 or len(nonce) != 12 or len(data) > _MAX_U32 or len(aad) > _MAX_U32:
        return None
    library = _library()
    if library is None:
        return None
    output = ctypes.create_string_buffer(len(data) + _TAG_BYTES)
    tag = ctypes.byref(output, len(data))
    status = library.mia_aes256_gcm(0, bytes(key), bytes(nonce), bytes(data), len(data),
                                    bytes(aad), len(aad), output, tag)
    return output.raw if status == 0 else None


def decrypt(key, nonce, data, aad):
    if len(data) < _TAG_BYTES:
        raise ValueError("gcm")
    ciphertext_size = len(data) - _TAG_BYTES
    if len(key) != 32 or len(nonce) != 12 or ciphertext_size > _MAX_U32 or len(aad) > _MAX_U32:
        return None
    library = _library()
    if library is None:
        return None
    output = ctypes.create_string_buffer(max(1, ciphertext_size))
    tag = ctypes.create_string_buffer(bytes(data[-_TAG_BYTES:]), _TAG_BYTES)
    status = library.mia_aes256_gcm(1, bytes(key), bytes(nonce), bytes(data), ciphertext_size,
                                    bytes(aad), len(aad), output, tag)
    if status == 2:
        raise ValueError("gcm")
    return output.raw[:ciphertext_size] if status == 0 else None


def slh_chain(seed, address, initial, start, steps):
    if len(seed) != 16 or len(address) != 22 or len(initial) != 16:
        return None
    if not 0 <= start <= 15 or not 0 <= steps <= 15 - start:
        return None
    library = _library()
    chain = getattr(library, "mia_slh_chain", None)
    if chain is None:
        return None
    output = ctypes.create_string_buffer(16)
    status = chain(seed, address, initial, start, steps, output)
    return output.raw if status == 0 else None

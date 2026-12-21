#!/usr/bin/env python3
"""
mia_letter.py — 게임과 이 도구가 함께 쓰는 단 하나의 .mia 모듈.
.mia 편지를 파이썬 표준 라이브러리만으로 직접 읽고 고치는 파일 하나짜리 도구.
설치할 것 없음. 파이썬 3.8 이상. Windows / Linux.

명령줄
    python tools/mia_letter_cli.py --help
  [파일]을 빼면 게임 저장 폴더의 언니에게.mia를 찾는다.
  둘만 아는 말로 잠긴 편지는 말을 물어본다(--word "말" 로 미리 줄 수도 있다).

파이썬에서
    import mia_letter
    l = mia_letter.load()            # 또는 load("경로/언니에게.mia")
    print(l.body, l.reply)
    l.reply = "곧 갈게"
    l.save()

형식
  v3 (지금 게임이 쓰는 형식): 둘만 아는 말로 잠근 편지 — 아래 "v3" 부분 설명 참고
      말 → PBKDF2-HMAC-SHA256 20만 번 → master(256비트). 열쇠는 어디에도 저장하지 않는다.
      암호 두 겹: HMAC-SHA256 흐름 암호(원래 쓰던 것) + AES-256-GCM, 바깥 꼬리표 HMAC-SHA256
      미아의 인장: 본문에 SLH-DSA-SHA2-128f(FIPS 205) 양자내성 서명
  v1 (잠기지 않은 편지): "MIA\\x1a" | 1 | 0 | 7 | 원문 길이 | CRC32 | 작성 시각 | zlib 본문 XOR SHA-256 흐름
  v2 (잠긴 편지, 지금 쓰는 형식):
      "MIA\\x1a" | 2 | 1 | 7 | 원문 길이 | 작성 시각 | salt 16 | nonce 16  (머리말 48바이트)
      | 암호문 = zlib 본문 XOR HMAC-SHA256(K_enc, nonce‖블록 번호) 흐름
      | 인증 꼬리표 32 = HMAC-SHA256(K_mac, 머리말‖암호문)
      K_enc, K_mac = HKDF-SHA256(열쇠 32바이트, salt)
  256비트 대칭 암호와 SHA-256 만 쓰므로 양자 컴퓨터로도 약 128비트 보안이 남는다(Grover 알고리즘 기준).

열쇠
  편지를 여는 열쇠는 게임 안에 처음부터 들어 있지만, 봉인(암호화)된 채 한글 글자로 흩어 적혀 있어 바로 쓸 수 없다.
  엔딩을 보면 게임이 봉인을 풀어 저장 폴더에 「관찰자의 열쇠.key」를 만든다. 그 뒤에야 편지를 읽고 쓸 수 있다.
  관찰 기록을 초기화하면 열쇠도 사라진다.

게임은 이 파일을 그대로 import 한다. MIA 메모장(Go, tools/mia_memo_go)도 같은 형식.
"""
import hashlib
import hmac
import errno
import os
import struct
import time
import zlib

MAGIC = b"MIA\x1a"
VERSION = 1
NAME = "언니에게.mia"
MARK = "답장은 이 줄 아래에 쓰면 전해집니다."
# 화면에 나오는 말: 게임(mia_memo.rpy)·Go 메모장(tools/mia_memo_go)이 모두 이 값과 같아야 한다.
# Go 쪽은 시험(TestSameAsPython)이 이 파일을 읽어 자동으로 맞춰 본다 — 여기를 고치면 Go 상수도 같이 고칠 것.
BROKEN_TEXT = "파일이 손상되었습니다."
NOT_FOUND_TEXT = "를 찾을 수 없습니다."   # 앞에 NAME 이 붙는다
_HEAD = struct.Struct("<4sBBHIII")
_SEED = "S-07 / 17일 / 언니에게".encode("utf-8")


KEY_NAME = "관찰자의 열쇠.key"
_KEY_MAGIC = b"MIAK\x01"
_KEY_MASK = hashlib.sha256("S-07 / 열쇠 / 嘉夢".encode("utf-8")).digest()
_HEAD2 = struct.Struct("<4sBBHII16s16s")


MAX_TEXT_BYTES = 8 << 20   # 풀린 글 최대 8MB (Go 메모장 mem.go maxTextBytes 와 같다)


def _utf8(raw):
    """무결성(CRC·HMAC·GCM)을 다 통과해도 글이 UTF-8 이 아닐 수 있다 — 말·열쇠를 아는 사람이 위조한 편지.
    UnicodeDecodeError 는 MiaFormatError 가 아니라 게임의 except 를 빠져나가므로 여기서 바꿔 준다. (하루카: 위조 편지)"""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise MiaFormatError(BROKEN_TEXT)


class MiaFormatError(ValueError):
    pass


class MiaLockedError(MiaFormatError):
    """열쇠가 없어서 잠긴 편지를 열 수 없음."""


LOCKED_TEXT = "이 편지는 아직 잠겨 있습니다. 엔딩을 본 관찰자만 열 수 있습니다."


# ---------- 열쇠 파일 ----------
def key_path(folder):
    return os.path.join(folder, KEY_NAME)


def save_key(folder, key):
    """열쇠를 저장 폴더에 쓴다(가볍게 가린 형태 + 확인값)."""
    body = bytes(a ^ b for a, b in zip(key, _KEY_MASK))
    data = _KEY_MAGIC + body + hashlib.sha256(_KEY_MAGIC + key).digest()[:8]
    _atomic_write(key_path(folder), data)


def load_key(folder):
    """열쇠 32바이트. 없거나 망가졌으면 None."""
    try:
        with open(key_path(folder), "rb") as f:
            data = f.read()
    except OSError:
        return None
    if len(data) != 45 or data[:5] != _KEY_MAGIC:
        return None
    key = bytes(a ^ b for a, b in zip(data[5:37], _KEY_MASK))
    if not hmac.compare_digest(hashlib.sha256(_KEY_MAGIC + key).digest()[:8], data[37:]):
        return None
    return key


# ---------- v2: 잠긴 편지 ----------
def _hm(key, *parts):
    return hmac.new(key, b"".join(parts), hashlib.sha256).digest()


def _aes_key(key, salt):
    return _hm(_hm(salt, key), b"MIA aes\x01")


def _subkeys(key, salt):
    prk = _hm(salt, key)
    return _hm(prk, b"MIA enc\x01"), _hm(prk, b"MIA mac\x01")


def _stream(k_enc, nonce, data):
    out = bytearray(data)
    for block in range((len(out) + 31) // 32):
        ks = _hm(k_enc, nonce, struct.pack(">I", block))
        i = block * 32
        for j in range(min(32, len(out) - i)):
            out[i + j] ^= ks[j]
    return bytes(out)


def encode_locked(text, key, stamp=None):
    raw = text.encode("utf-8")
    stamp = int(time.time()) & 0xFFFFFFFF if stamp is None else int(stamp)
    salt, nonce = os.urandom(16), os.urandom(16)
    head = _HEAD2.pack(MAGIC, 2, 1, 7, len(raw), stamp, salt, nonce)
    k_enc, k_mac = _subkeys(key, salt)
    ct = _stream(k_enc, nonce, zlib.compress(raw, 9))
    return head + ct + _hm(k_mac, head, ct)


def decode_locked(data, key):
    if len(data) < _HEAD2.size + 32:
        raise MiaFormatError(BROKEN_TEXT)
    if key is None:
        raise MiaLockedError(LOCKED_TEXT)
    _, ver, flags, subject, size, stamp, salt, nonce = _HEAD2.unpack_from(data)
    if size > MAX_TEXT_BYTES:
        raise MiaFormatError("파일이 너무 큽니다.")
    head, ct, tag = data[:_HEAD2.size], data[_HEAD2.size:-32], data[-32:]
    k_enc, k_mac = _subkeys(key, salt)
    if not hmac.compare_digest(_hm(k_mac, head, ct), tag):
        raise MiaFormatError("파일이 손상되었거나 열쇠가 맞지 않습니다.")
    try:
        d = zlib.decompressobj()
        raw = d.decompress(_stream(k_enc, nonce, ct), size + 1)
    except zlib.error:
        raise MiaFormatError(BROKEN_TEXT)
    if len(raw) != size:
        raise MiaFormatError(BROKEN_TEXT)
    return _utf8(raw)


# ---------- SLH-DSA-SHA2-128f (FIPS 205) — 양자내성 서명, 표준 라이브러리(hashlib, hmac)만 ----------
# 해시 함수(SHA-256)의 안전성에만 기대는 서명. 공개키 32바이트, 서명 17088바이트.
_SLH_N, _SLH_H, _SLH_D, _SLH_HP, _SLH_A, _SLH_K, _SLH_LGW, _SLH_M = 16, 66, 22, 3, 6, 33, 4, 34
_SLH_W = 16
_SLH_LEN1, _SLH_LEN2 = 32, 3
_SLH_LEN = 35
SLH_SIG_BYTES = _SLH_N * (1 + _SLH_K * (1 + _SLH_A) + _SLH_H + _SLH_D * _SLH_LEN)
_WOTS_HASH, _WOTS_PK, _TREE, _FORS_TREE, _FORS_ROOTS, _WOTS_PRF, _FORS_PRF = range(7)


class _Adrs:
    __slots__ = ("b",)

    def __init__(self, b=None):
        self.b = bytearray(32) if b is None else bytearray(b)

    def copy(self):
        return _Adrs(self.b)

    def layer(self, v):
        self.b[0:4] = v.to_bytes(4, "big")

    def tree(self, v):
        self.b[4:16] = v.to_bytes(12, "big")

    def type_clear(self, t):
        self.b[16:20] = t.to_bytes(4, "big")
        self.b[20:32] = bytes(12)

    def keypair(self, v):
        self.b[20:24] = v.to_bytes(4, "big")

    def get_keypair(self):
        return int.from_bytes(self.b[20:24], "big")

    def chain(self, v):  # = tree height
        self.b[24:28] = v.to_bytes(4, "big")

    def hash(self, v):  # = tree index
        self.b[28:32] = v.to_bytes(4, "big")

    def get_index(self):
        return int.from_bytes(self.b[28:32], "big")

    def compressed(self):
        b = self.b
        return bytes(b[3:4]) + bytes(b[8:16]) + bytes(b[19:20]) + bytes(b[20:32])


class _Slh:
    def __init__(self, pk_seed):
        self.pk_seed = pk_seed
        base = hashlib.sha256(pk_seed + bytes(64 - _SLH_N))
        self._base = base
        try:
            from mia_crypto_native import slh_chain
        except ImportError:
            slh_chain = None
        self._native_chain = slh_chain

    def _th(self, adrs, data):
        h = self._base.copy()
        h.update(adrs.compressed())
        h.update(data)
        return h.digest()[:_SLH_N]

    F = H = T = PRF = _th  # SHA2 범주 1: F, H, T, PRF 모두 같은 꼴

    # --- WOTS+ ---
    def chain_(self, x, i, s, adrs):
        if s <= 0:
            return x
        # Every WOTS+ step shares the same compressed address prefix.
        address = adrs.compressed()
        if s >= 8 and self._native_chain is not None:
            native = self._native_chain(self.pk_seed, address, x, i, s)
            if native is not None:
                adrs.hash(i + s - 1)
                return native
        prefix = address[:-4]
        for j in range(i, i + s):
            h = self._base.copy()
            h.update(prefix + j.to_bytes(4, "big") + x)
            x = h.digest()[:_SLH_N]
        adrs.hash(i + s - 1)
        return x

    @staticmethod
    def base_w(x, out_len):
        out = []
        for byte in x:
            out.append(byte >> 4)
            out.append(byte & 15)
            if len(out) >= out_len:
                break
        return out[:out_len]

    def _wots_msg(self, m):
        msg = self.base_w(m, _SLH_LEN1)
        csum = sum(_SLH_W - 1 - v for v in msg) << 4
        return msg + self.base_w(csum.to_bytes(2, "big"), _SLH_LEN2)

    def _wots_sk(self, sk_seed, adrs, i):
        sk = adrs.copy()
        sk.type_clear(_WOTS_PRF)
        sk.keypair(adrs.get_keypair())
        sk.chain(i)
        return self._th(sk, sk_seed)

    def _wots_pk(self, adrs, parts):
        pk = adrs.copy()
        pk.type_clear(_WOTS_PK)
        pk.keypair(adrs.get_keypair())
        return self._th(pk, b"".join(parts))

    def wots_pkgen(self, sk_seed, adrs):
        tmp = []
        for i in range(_SLH_LEN):
            sk = self._wots_sk(sk_seed, adrs, i)
            adrs.chain(i)
            tmp.append(self.chain_(sk, 0, _SLH_W - 1, adrs))
        return self._wots_pk(adrs, tmp)

    def wots_sign(self, m, sk_seed, adrs):
        sig = []
        for i, v in enumerate(self._wots_msg(m)):
            sk = self._wots_sk(sk_seed, adrs, i)
            adrs.chain(i)
            sig.append(self.chain_(sk, 0, v, adrs))
        return sig

    def wots_pk_from_sig(self, sig, m, adrs):
        tmp = []
        for i, v in enumerate(self._wots_msg(m)):
            adrs.chain(i)
            tmp.append(self.chain_(sig[i], v, _SLH_W - 1 - v, adrs))
        return self._wots_pk(adrs, tmp)

    # --- XMSS ---
    def xmss_node(self, sk_seed, i, z, adrs):
        if z == 0:
            adrs.type_clear(_WOTS_HASH)
            adrs.keypair(i)
            return self.wots_pkgen(sk_seed, adrs)
        l = self.xmss_node(sk_seed, 2 * i, z - 1, adrs)
        r = self.xmss_node(sk_seed, 2 * i + 1, z - 1, adrs)
        adrs.type_clear(_TREE)
        adrs.chain(z)
        adrs.hash(i)
        return self._th(adrs, l + r)

    def xmss_sign(self, m, sk_seed, idx, adrs):
        auth = [self.xmss_node(sk_seed, (idx >> j) ^ 1, j, adrs) for j in range(_SLH_HP)]
        adrs.type_clear(_WOTS_HASH)
        adrs.keypair(idx)
        return self.wots_sign(m, sk_seed, adrs), auth

    def xmss_pk_from_sig(self, idx, sig, m, adrs):
        wsig, auth = sig
        adrs.type_clear(_WOTS_HASH)
        adrs.keypair(idx)
        node = self.wots_pk_from_sig(wsig, m, adrs)
        adrs.type_clear(_TREE)
        adrs.hash(idx)
        for k in range(_SLH_HP):
            adrs.chain(k + 1)
            if (idx >> k) & 1 == 0:
                adrs.hash(adrs.get_index() // 2)
                node = self._th(adrs, node + auth[k])
            else:
                adrs.hash((adrs.get_index() - 1) // 2)
                node = self._th(adrs, auth[k] + node)
        return node

    # --- 하이퍼트리 ---
    def ht_sign(self, m, sk_seed, idx_tree, idx_leaf):
        adrs = _Adrs()
        adrs.tree(idx_tree)
        sig = self.xmss_sign(m, sk_seed, idx_leaf, adrs)
        out = [sig]
        root = self.xmss_pk_from_sig(idx_leaf, sig, m, adrs)
        for j in range(1, _SLH_D):
            idx_leaf = idx_tree & ((1 << _SLH_HP) - 1)
            idx_tree >>= _SLH_HP
            adrs.layer(j)
            adrs.tree(idx_tree)
            sig = self.xmss_sign(root, sk_seed, idx_leaf, adrs)
            out.append(sig)
            if j < _SLH_D - 1:
                root = self.xmss_pk_from_sig(idx_leaf, sig, root, adrs)
        return out

    def ht_verify(self, m, sigs, idx_tree, idx_leaf, pk_root):
        adrs = _Adrs()
        adrs.tree(idx_tree)
        node = self.xmss_pk_from_sig(idx_leaf, sigs[0], m, adrs)
        for j in range(1, _SLH_D):
            idx_leaf = idx_tree & ((1 << _SLH_HP) - 1)
            idx_tree >>= _SLH_HP
            adrs.layer(j)
            adrs.tree(idx_tree)
            node = self.xmss_pk_from_sig(idx_leaf, sigs[j], node, adrs)
        return hmac.compare_digest(node, pk_root)

    # --- FORS ---
    def fors_sk(self, sk_seed, adrs, idx):
        sk = adrs.copy()
        sk.type_clear(_FORS_PRF)
        sk.keypair(adrs.get_keypair())
        sk.hash(idx)
        return self._th(sk, sk_seed)

    def fors_node(self, sk_seed, i, z, adrs):
        if z == 0:
            sk = self.fors_sk(sk_seed, adrs, i)
            adrs.chain(0)
            adrs.hash(i)
            return self._th(adrs, sk)
        l = self.fors_node(sk_seed, 2 * i, z - 1, adrs)
        r = self.fors_node(sk_seed, 2 * i + 1, z - 1, adrs)
        adrs.chain(z)
        adrs.hash(i)
        return self._th(adrs, l + r)

    @staticmethod
    def fors_indices(md):
        bits = int.from_bytes(md, "big")
        total = len(md) * 8
        return [(bits >> (total - _SLH_A * (i + 1))) & ((1 << _SLH_A) - 1) for i in range(_SLH_K)]

    def fors_sign(self, md, sk_seed, adrs):
        out = []
        for i, idx in enumerate(self.fors_indices(md)):
            sk = self.fors_sk(sk_seed, adrs, (i << _SLH_A) + idx)
            auth = [self.fors_node(sk_seed, (i << (_SLH_A - j)) + ((idx >> j) ^ 1), j, adrs) for j in range(_SLH_A)]
            out.append((sk, auth))
        return out

    def fors_pk_from_sig(self, sig, md, adrs):
        roots = []
        for i, idx in enumerate(self.fors_indices(md)):
            sk, auth = sig[i]
            adrs.chain(0)
            adrs.hash((i << _SLH_A) + idx)
            node = self._th(adrs, sk)
            for j in range(_SLH_A):
                adrs.chain(j + 1)
                if (idx >> j) & 1 == 0:
                    adrs.hash(adrs.get_index() // 2)
                    node = self._th(adrs, node + auth[j])
                else:
                    adrs.hash((adrs.get_index() - 1) // 2)
                    node = self._th(adrs, auth[j] + node)
            roots.append(node)
        pk = adrs.copy()
        pk.type_clear(_FORS_ROOTS)
        pk.keypair(adrs.get_keypair())
        return self._th(pk, b"".join(roots))


def _slh_hmsg(r, pk_seed, pk_root, m):
    seed = r + pk_seed + hashlib.sha256(r + pk_seed + pk_root + m).digest()
    out = b""
    c = 0
    while len(out) < _SLH_M:
        out += hashlib.sha256(seed + c.to_bytes(4, "big")).digest()
        c += 1
    return out[:_SLH_M]


def _slh_split(digest):
    md = digest[:25]
    idx_tree = int.from_bytes(digest[25:33], "big") & ((1 << 63) - 1)
    idx_leaf = digest[33] & 7
    return md, idx_tree, idx_leaf


def slh_keygen(sk_seed, sk_prf, pk_seed):
    """SLH-DSA 열쇠 쌍(결정적). 비밀키 64바이트, 공개키 32바이트."""
    s = _Slh(pk_seed)
    adrs = _Adrs()
    adrs.layer(_SLH_D - 1)
    pk_root = s.xmss_node(sk_seed, 0, _SLH_HP, adrs)
    return sk_seed + sk_prf + pk_seed + pk_root, pk_seed + pk_root


def _slh_pure(msg, ctx):
    return b"\x00" + bytes([len(ctx)]) + ctx + msg


def slh_sign(msg, sk, ctx=b""):
    """FIPS 205 순수(pure) 서명, 결정적(opt_rand = PK.seed)."""
    n = _SLH_N
    sk_seed, sk_prf, pk_seed, pk_root = sk[:n], sk[n:2 * n], sk[2 * n:3 * n], sk[3 * n:]
    m = _slh_pure(msg, ctx)
    r = hmac.new(sk_prf, pk_seed + m, hashlib.sha256).digest()[:n]
    md, idx_tree, idx_leaf = _slh_split(_slh_hmsg(r, pk_seed, pk_root, m))
    s = _Slh(pk_seed)
    adrs = _Adrs()
    adrs.tree(idx_tree)
    adrs.type_clear(_FORS_TREE)
    adrs.keypair(idx_leaf)
    fsig = s.fors_sign(md, sk_seed, adrs)
    fpk = s.fors_pk_from_sig(fsig, md, adrs)
    hsig = s.ht_sign(fpk, sk_seed, idx_tree, idx_leaf)
    out = [r]
    for fsk, auth in fsig:
        out.append(fsk)
        out.extend(auth)
    for wsig, auth in hsig:
        out.extend(wsig)
        out.extend(auth)
    sig = b"".join(out)
    assert len(sig) == SLH_SIG_BYTES
    return sig


def slh_verify(msg, sig, pk, ctx=b""):
    n = _SLH_N
    if len(sig) != SLH_SIG_BYTES or len(pk) != 2 * n:
        return False
    pk_seed, pk_root = pk[:n], pk[n:]
    m = _slh_pure(msg, ctx)
    r = sig[:n]
    pos = n
    fsig = []
    for _ in range(_SLH_K):
        fsk = sig[pos:pos + n]
        pos += n
        auth = [sig[pos + j * n:pos + (j + 1) * n] for j in range(_SLH_A)]
        pos += _SLH_A * n
        fsig.append((fsk, auth))
    hsig = []
    for _ in range(_SLH_D):
        w = [sig[pos + i * n:pos + (i + 1) * n] for i in range(_SLH_LEN)]
        pos += _SLH_LEN * n
        auth = [sig[pos + j * n:pos + (j + 1) * n] for j in range(_SLH_HP)]
        pos += _SLH_HP * n
        hsig.append((w, auth))
    md, idx_tree, idx_leaf = _slh_split(_slh_hmsg(r, pk_seed, pk_root, m))
    s = _Slh(pk_seed)
    adrs = _Adrs()
    adrs.tree(idx_tree)
    adrs.type_clear(_FORS_TREE)
    adrs.keypair(idx_leaf)
    fpk = s.fors_pk_from_sig(fsig, md, adrs)
    return s.ht_verify(fpk, hsig, idx_tree, idx_leaf, pk_root)


# ---------- AES-256-GCM (FIPS 197, SP 800-38D) — 표준 라이브러리만 ----------
def _aes_tables():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ ((q << 1) | (q >> 7)) & 0xFF ^ ((q << 2) | (q >> 6)) & 0xFF ^ ((q << 3) | (q >> 5)) & 0xFF ^ ((q << 4) | (q >> 4)) & 0xFF
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    xt = lambda a: ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1
    te = []
    for i in range(256):
        s = sbox[i]
        s2 = xt(s)
        te.append((s2 << 24) | (s << 16) | (s << 8) | (s2 ^ s))
    ror = lambda v, n: ((v >> n) | (v << (32 - n))) & 0xFFFFFFFF
    return sbox, te, [ror(v, 8) for v in te], [ror(v, 16) for v in te], [ror(v, 24) for v in te]


_SBOX, _TE0, _TE1, _TE2, _TE3 = _aes_tables()


def _aes_expand(key):
    nk, rounds = 8, 14
    w = [int.from_bytes(key[4 * i:4 * i + 4], "big") for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (rounds + 1)):
        t = w[i - 1]
        if i % nk == 0:
            t = ((t << 8) | (t >> 24)) & 0xFFFFFFFF
            t = (_SBOX[t >> 24] << 24) | (_SBOX[(t >> 16) & 255] << 16) | (_SBOX[(t >> 8) & 255] << 8) | _SBOX[t & 255]
            t ^= rcon << 24
            rcon = ((rcon << 1) ^ 0x1B) & 0xFF if rcon & 0x80 else rcon << 1
        elif i % nk == 4:
            t = (_SBOX[t >> 24] << 24) | (_SBOX[(t >> 16) & 255] << 16) | (_SBOX[(t >> 8) & 255] << 8) | _SBOX[t & 255]
        w.append(w[i - nk] ^ t)
    return w


def _aes_block(w, block):
    s0, s1, s2, s3 = (int.from_bytes(block[4 * i:4 * i + 4], "big") ^ w[i] for i in range(4))
    k = 4
    for _ in range(13):
        t0 = _TE0[s0 >> 24] ^ _TE1[(s1 >> 16) & 255] ^ _TE2[(s2 >> 8) & 255] ^ _TE3[s3 & 255] ^ w[k]
        t1 = _TE0[s1 >> 24] ^ _TE1[(s2 >> 16) & 255] ^ _TE2[(s3 >> 8) & 255] ^ _TE3[s0 & 255] ^ w[k + 1]
        t2 = _TE0[s2 >> 24] ^ _TE1[(s3 >> 16) & 255] ^ _TE2[(s0 >> 8) & 255] ^ _TE3[s1 & 255] ^ w[k + 2]
        t3 = _TE0[s3 >> 24] ^ _TE1[(s0 >> 16) & 255] ^ _TE2[(s1 >> 8) & 255] ^ _TE3[s2 & 255] ^ w[k + 3]
        s0, s1, s2, s3 = t0, t1, t2, t3
        k += 4
    S = _SBOX
    out = []
    for a, b, c, d, rk in ((s0, s1, s2, s3, w[k]), (s1, s2, s3, s0, w[k + 1]), (s2, s3, s0, s1, w[k + 2]), (s3, s0, s1, s2, w[k + 3])):
        out.append(((S[a >> 24] << 24) | (S[(b >> 16) & 255] << 16) | (S[(c >> 8) & 255] << 8) | S[d & 255]) ^ rk)
    return b"".join(v.to_bytes(4, "big") for v in out)


_GCM_R = 0xE1 << 120


def _gf_mul(x, y):
    z = 0
    for i in range(127, -1, -1):
        if (y >> i) & 1:
            z ^= x
        x = (x >> 1) ^ _GCM_R if x & 1 else x >> 1
    return z


def _ghash(h, aad, ct):
    y = 0
    for data in (aad, ct):
        for i in range(0, len(data), 16):
            y = _gf_mul(y ^ int.from_bytes(data[i:i + 16].ljust(16, b"\0"), "big"), h)
    y = _gf_mul(y ^ ((len(aad) * 8) << 64 | len(ct) * 8), h)
    return y


def _gcm_ctr(w, j0, data):
    out = bytearray(len(data))
    ctr = int.from_bytes(j0, "big")
    prefix = ctr >> 32 << 32
    c32 = ctr & 0xFFFFFFFF
    for i in range(0, len(data), 16):
        c32 = (c32 + 1) & 0xFFFFFFFF
        ks = _aes_block(w, (prefix | c32).to_bytes(16, "big"))
        chunk = data[i:i + 16]
        for j in range(len(chunk)):
            out[i + j] = chunk[j] ^ ks[j]
    return bytes(out)


_NATIVE_GCM_MIN_BYTES = 1024


def _aes_gcm_encrypt_python(key, nonce, data, aad=b""):
    """AES-256-GCM: 암호문‖꼬리표(16바이트)."""
    w = _aes_expand(key)
    h = int.from_bytes(_aes_block(w, bytes(16)), "big")
    j0 = nonce + b"\0\0\0\1"
    ct = _gcm_ctr(w, j0, data)
    tag = (_ghash(h, aad, ct) ^ int.from_bytes(_aes_block(w, j0), "big")).to_bytes(16, "big")
    return ct + tag


def _aes_gcm_decrypt_python(key, nonce, data, aad=b""):
    if len(data) < 16:
        raise ValueError("gcm")
    ct, tag = data[:-16], data[-16:]
    w = _aes_expand(key)
    h = int.from_bytes(_aes_block(w, bytes(16)), "big")
    j0 = nonce + b"\0\0\0\1"
    want = (_ghash(h, aad, ct) ^ int.from_bytes(_aes_block(w, j0), "big")).to_bytes(16, "big")
    if not hmac.compare_digest(want, tag):
        raise ValueError("gcm")
    return _gcm_ctr(w, j0, ct)


def aes_gcm_encrypt(key, nonce, data, aad=b""):
    if len(data) >= _NATIVE_GCM_MIN_BYTES:
        try:
            from mia_crypto_native import encrypt
        except ImportError:
            pass
        else:
            result = encrypt(key, nonce, data, aad)
            if result is not None:
                return result
    return _aes_gcm_encrypt_python(key, nonce, data, aad)


def aes_gcm_decrypt(key, nonce, data, aad=b""):
    if len(data) - 16 >= _NATIVE_GCM_MIN_BYTES:
        try:
            from mia_crypto_native import decrypt
        except ImportError:
            pass
        else:
            result = decrypt(key, nonce, data, aad)
            if result is not None:
                return result
    return _aes_gcm_decrypt_python(key, nonce, data, aad)


# ---------- v3: 둘만 아는 말로 잠근 편지 + 미아의 인장(SLH-DSA) ----------
# 열쇠를 어디에도 저장하지 않는다. 플레이어가 엔딩에서 정한 말에서 그때그때 열쇠를 만든다.
#   master = PBKDF2-HMAC-SHA256(말, "MIA/S-07/"‖salt, 반복 횟수)  → K_enc, K_mac (HKDF), SLH-DSA 열쇠 쌍
# 게임 파일을 뜯어봐도 열쇠가 없으므로, 말을 모르면 양자 컴퓨터로도 열 수 없다(256비트 대칭 + 해시 서명).
# 편지 본문(답장 표시 줄까지 = 미아가 쓴 부분)에는 SLH-DSA-SHA2-128f 서명을 붙인다 = 미아의 인장.
#
# 머리말 84바이트: "MIA\x1a" | 3 | 1 | 7 | 원문 길이 | 작성 시각 | salt 16 | nonce 16 | 반복 횟수 | 공개키 32
# 암호를 두 겹으로 건다:
#   1겹(원래 쓰던 것) : zlib(서명 길이 4 ‖ 서명 ‖ 글) XOR HMAC-SHA256(K_enc, nonce‖블록) 흐름
#   2겹(AES-256-GCM)  : 1겹 결과를 K_aes, nonce 앞 12바이트로 암호화, 머리말은 추가 인증 데이터(AAD)
#   꼬리표 32 = HMAC-SHA256(K_mac, 머리말‖2겹 결과)
# 세 열쇠 K_enc, K_aes, K_mac 은 같은 master 에서 HKDF 로 따로 뽑는다. 한쪽이 깨져도 다른 쪽이 남는다.
WORD_ITER = 200000
_HEAD3 = struct.Struct("<4sBBHII16s16sI32s")
WORD_TEXT = "이 편지는 둘만 아는 말로 잠겨 있습니다."
WRONG_WORD_TEXT = "말이 맞지 않습니다."
WRONG_WORD_RETRY = "말이 맞지 않습니다. 다시 적어 주세요."
SEAL_CTX = b"MIA S-07 letter seal"
REPLY_CTX = b"MIA S-07 reply seal"   # 언니의 서명: 답장에 메모장이 자동으로 찍는 서명


class MiaWordError(MiaFormatError):
    """말이 틀렸거나 없음."""


def _pbkdf2_sha256(password, salt, iters, dklen=32):
    """hashlib.pbkdf2_hmac 이 없는 파이썬(OpenSSL 없이 만든 빌드 — 3.12 부터는 순수 파이썬 대체가 빠졌다)을 위한 같은 계산.
    느리지만(20만 번에 1~2초) 결과는 같다. 시험: test_letter.py."""
    inner, outer = hashlib.sha256(), hashlib.sha256()
    key = password if len(password) <= 64 else hashlib.sha256(password).digest()
    key = key.ljust(64, b"\0")
    inner.update(bytes(k ^ 0x36 for k in key))
    outer.update(bytes(k ^ 0x5C for k in key))

    def prf(msg):
        i, o = inner.copy(), outer.copy()
        i.update(msg)
        o.update(i.digest())
        return o.digest()

    out = b""
    block = 1
    while len(out) < dklen:
        u = prf(salt + struct.pack(">I", block))
        acc = int.from_bytes(u, "big")
        for _ in range(iters - 1):
            u = prf(u)
            acc ^= int.from_bytes(u, "big")
        out += acc.to_bytes(32, "big")
        block += 1
    return out[:dklen]


def _word_master(word, salt, iters):
    w = (word or "").strip().encode("utf-8")
    if hasattr(hashlib, "pbkdf2_hmac"):
        return hashlib.pbkdf2_hmac("sha256", w, b"MIA/S-07/" + salt, iters, 32)
    return _pbkdf2_sha256(w, b"MIA/S-07/" + salt, iters, 32)


def _seal_keys(master):
    d = lambda label: hmac.new(master, label, hashlib.sha256).digest()[:16]
    return slh_keygen(d(b"MIA seal sk.seed"), d(b"MIA seal sk.prf"), d(b"MIA seal pk.seed"))


def _reply_keys(master):
    d = lambda label: hmac.new(master, label, hashlib.sha256).digest()[:16]
    return slh_keygen(d(b"MIA reply sk.seed"), d(b"MIA reply sk.prf"), d(b"MIA reply pk.seed"))


# ---------- 말 규칙 ----------
# 같은 말을 기억하고 있는데 입력 방식 때문에 글자(바이트)가 달라 편지가 안 열리는 일을 막는다.
# 편지 형식은 그대로다: 열쇠는 여전히 PBKDF2(말의 UTF-8) — 다만 잠그기 전에 말을 아래 규칙으로 고르게 한다.
# Go 메모장(tools/mia_memo_go/word.go)과 글자 하나까지 같아야 한다.
#   시험: tests/letter_vectors/word_rule.json 을 파이썬(test_letter.py)과 Go(codec_test.go)가 둘 다 맞춰 본다.
#
# word_key(말) — 잠글 때 쓰는 말
#   1. 보이지 않는 글자를 뺀다 (복사·붙여넣기로 딸려 오는 U+200B·U+FEFF 등)
#   2. 전각 영문·숫자·기호(Ａｐｐｌｅ)를 반각으로
#   3. 풀어 쓴 한글 자모(NFD — 맥·일부 입력기·붙여넣기)를 한 글자로 합친다
#   4. 띄어쓰기를 모두 뺀다 (「계란 말이」 = 「계란말이」)
#   5. 영문은 소문자로 (Caps Lock)
# word_candidates(말) — 열 때 맞춰 보는 말들 (앞에서부터)
#   word_key(말) → 적은 말 그대로(이 규칙 전에 잠근 편지) → 마지막 한 글자를 뺀 말(v3.19 까지의 입력 칸 버그)
#   → 한/영 전환 실수: 영문 자판으로 친 한글(rPfksakfdl → 계란말이), Caps Lock 까지 켜진 것, 한글 자판으로 친 영문(메ㅔㅣㄷ → apple)

WORD_RULE_VERSION = 1

_INVISIBLE = frozenset(
    [0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x3164, 0xFEFF, 0xFFA0]
    + list(range(0x180B, 0x180F)) + list(range(0x200B, 0x2010)) + list(range(0x202A, 0x202F))
    + list(range(0x2060, 0x2065)) + list(range(0x2066, 0x2070)) + list(range(0xFE00, 0xFE10)))
_SPACE = frozenset(
    [0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0x85, 0xA0, 0x1680, 0x2028, 0x2029, 0x202F, 0x205F, 0x3000]
    + list(range(0x2000, 0x200B)))

# 두벌식 자판: 키 → 호환 자모
_DUBEOL = dict(zip("qwertyuiopasdfghjklzxcvbnm", "ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔㅁㄴㅇㄹㅎㅗㅓㅏㅣㅋㅌㅊㅍㅠㅜㅡ"))
_DUBEOL.update(zip("QWERTOP", "ㅃㅉㄸㄲㅆㅒㅖ"))
_KEY_OF = {}
for _k, _j in _DUBEOL.items():
    _KEY_OF.setdefault(_j, _k)
_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ", "ㄿ", "ㅀ",
         "ㅁ", "ㅂ", "ㅄ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]
_VOWEL_PAIR = {("ㅗ", "ㅏ"): "ㅘ", ("ㅗ", "ㅐ"): "ㅙ", ("ㅗ", "ㅣ"): "ㅚ", ("ㅜ", "ㅓ"): "ㅝ",
               ("ㅜ", "ㅔ"): "ㅞ", ("ㅜ", "ㅣ"): "ㅟ", ("ㅡ", "ㅣ"): "ㅢ"}
_FINAL_PAIR = {("ㄱ", "ㅅ"): "ㄳ", ("ㄴ", "ㅈ"): "ㄵ", ("ㄴ", "ㅎ"): "ㄶ", ("ㄹ", "ㄱ"): "ㄺ", ("ㄹ", "ㅁ"): "ㄻ",
               ("ㄹ", "ㅂ"): "ㄼ", ("ㄹ", "ㅅ"): "ㄽ", ("ㄹ", "ㅌ"): "ㄾ", ("ㄹ", "ㅍ"): "ㄿ", ("ㄹ", "ㅎ"): "ㅀ",
               ("ㅂ", "ㅅ"): "ㅄ"}
_SPLIT = {}
for _pair, _one in list(_VOWEL_PAIR.items()) + list(_FINAL_PAIR.items()):
    _SPLIT[_one] = _pair


def _compose_hangul(s):
    """풀어 쓴 한글 자모(U+1100 첫소리 + U+1161 가운뎃소리 [+ U+11A8 끝소리])를 한 글자로 (유니코드 §3.12)."""
    out = []
    for ch in s:
        c = ord(ch)
        if out:
            p = ord(out[-1])
            if 0x1100 <= p <= 0x1112 and 0x1161 <= c <= 0x1175:
                out[-1] = chr(0xAC00 + ((p - 0x1100) * 21 + (c - 0x1161)) * 28)
                continue
            if 0xAC00 <= p <= 0xD7A3 and (p - 0xAC00) % 28 == 0 and 0x11A8 <= c <= 0x11C2:
                out[-1] = chr(p + (c - 0x11A7))
                continue
        out.append(ch)
    return "".join(out)


def _tidy(word):
    """1~3단계: 보이지 않는 글자 빼기, 전각 → 반각, 한글 자모 합치기."""
    s = []
    for ch in word or "":
        c = ord(ch)
        if c in _INVISIBLE:
            continue
        if 0xFF01 <= c <= 0xFF5E:
            ch = chr(c - 0xFEE0)
        s.append(ch)
    return _compose_hangul("".join(s))


def word_key(word):
    """잠글 때 쓰는 말. 규칙을 거치고 남는 것이 없으면 적은 말을 앞뒤 공백만 떼어 그대로 쓴다."""
    s = "".join(ch.lower() if "A" <= ch <= "Z" else ch for ch in _tidy(word) if ord(ch) not in _SPACE)
    return s or (word or "").strip()


def dubeol_to_hangul(word):
    """영문 자판 상태로 친 한글을 되살린다: rPfksakfdl → 계란말이 (한글 입력기의 두벌식 조합 규칙)."""
    out = []
    cho = jung = jong = None

    def flush():
        nonlocal cho, jung, jong
        if cho and jung:
            out.append(chr(0xAC00 + (_CHO.index(cho) * 21 + _JUNG.index(jung)) * 28 + _JONG.index(jong or "")))
        elif cho:
            out.append(cho)
        elif jung:
            out.append(jung)
        cho = jung = jong = None

    for ch in word or "":
        j = _DUBEOL.get(ch) or _DUBEOL.get(ch.lower()) if "A" <= ch <= "Z" or "a" <= ch <= "z" else None
        if j is None:
            flush()
            out.append(ch)
        elif j in _CHO:                       # 자음
            if cho and jung:
                if jong is None and j in _JONG:
                    jong = j
                elif jong is not None and (jong, j) in _FINAL_PAIR:
                    jong = _FINAL_PAIR[(jong, j)]
                else:
                    flush()
                    cho = j
            else:
                flush()
                cho = j
        else:                                 # 모음
            if cho and jung and jong:
                if jong in _SPLIT:
                    jong, nxt = _SPLIT[jong]
                else:
                    jong, nxt = None, jong
                flush()
                cho, jung = nxt, j
            elif jung and (jung, j) in _VOWEL_PAIR:
                jung = _VOWEL_PAIR[(jung, j)]
            elif cho and not jung:
                jung = j
            else:
                flush()
                jung = j
    flush()
    return "".join(out)


def hangul_to_keys(word):
    """한글 자판 상태로 친 영문을 되살린다: 메ㅔㅣㄷ → apple (각 자모를 두벌식 키로)."""
    out = []
    for ch in _tidy(word):
        c = ord(ch)
        if 0xAC00 <= c <= 0xD7A3:
            n = c - 0xAC00
            parts = [_CHO[n // 588], _JUNG[(n % 588) // 28], _JONG[n % 28]]
        elif ch in _KEY_OF or ch in _SPLIT:
            parts = [ch]
        else:
            out.append(ch)
            continue
        for p in parts:
            for q in (_SPLIT.get(p) or (p,)):
                if q:
                    out.append(_KEY_OF[q])
    return "".join(out)


def _swap_ascii(s):
    """영문 대소문자만 바꾼다(다른 글자는 그대로 — Go 와 같게)."""
    return "".join(ch.lower() if "A" <= ch <= "Z" else ch.upper() if "a" <= ch <= "z" else ch for ch in s)


def word_candidates(word):
    """편지를 열 때 맞춰 볼 말들(앞에서부터, 겹치지 않게). 위 「말 규칙」 참고.
    Go 메모장(word.go wordCandidates)과 같은 규칙."""
    raw = (word or "").strip()
    if not raw:
        return []
    out = []

    def add(w):
        if w and w not in out:
            out.append(w)

    add(word_key(raw))
    add(raw)                                     # 이 규칙 전에 잠근 편지
    if len(raw) >= 2:
        add(raw[:-1].strip())                    # v3.19 까지: 마지막 글자가 빠진 채 잠긴 편지
    if any("A" <= ch <= "Z" or "a" <= ch <= "z" for ch in raw):
        add(word_key(dubeol_to_hangul(raw)))     # 한/영 전환을 잊고 친 한글
        add(word_key(dubeol_to_hangul(_swap_ascii(raw))))   # Caps Lock 까지 켜진 채
    if any(0xAC00 <= ord(ch) <= 0xD7A3 or 0x3131 <= ord(ch) <= 0x318E or 0x1100 <= ord(ch) <= 0x11FF for ch in raw):
        add(word_key(hangul_to_keys(raw)))       # 한글 자판 상태로 친 영문
    return out


def letter_reply(text):
    """서명하는 답장: 답장 표시 줄 아래, 앞뒤 빈 줄을 뺀 것(줄바꿈 \n)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.split(MARK, 1)[1].strip("\n") if MARK in text else ""


def letter_body(text):
    """서명하는 부분: 답장 표시 줄까지, 줄바꿈은 \n 으로 맞춘다."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.split(MARK, 1)[0] + MARK if MARK in text else text


def is_word_locked(path):
    try:
        with open(path, "rb") as f:
            head = f.read(5)
    except OSError:
        return False
    return head[:4] == MAGIC and head[4:5] == b"\x03"


def encode_word(text, word, salt=None, iters=WORD_ITER, stamp=None):
    raw = text.encode("utf-8")
    salt = salt or os.urandom(16)
    nonce = os.urandom(16)
    stamp = int(time.time()) & 0xFFFFFFFF if stamp is None else int(stamp)
    master = _word_master(word_key(word), salt, iters)   # 말 규칙을 거친 말로 잠근다
    sk, pk = _seal_keys(master)
    sig = slh_sign(letter_body(text).encode("utf-8"), sk, SEAL_CTX)
    # 언니의 서명: 답장이 있으면 자동으로 서명한다(답장 열쇠도 말에서 만든다)
    reply = letter_reply(text)
    rsig = slh_sign(reply.encode("utf-8"), _reply_keys(master)[0], REPLY_CTX) if reply else b""
    head = _HEAD3.pack(MAGIC, 3, 3, 7, len(raw), stamp, salt, nonce, iters, pk)
    k_enc, k_mac = _subkeys(master, salt)
    k_aes = _aes_key(master, salt)
    payload = struct.pack("<I", len(sig)) + sig + struct.pack("<I", len(rsig)) + rsig + raw
    ct = _stream(k_enc, nonce, zlib.compress(payload, 9))
    ct = aes_gcm_encrypt(k_aes, nonce[:12], ct, head)
    return head + ct + _hm(k_mac, head, ct)


_DECODE_CACHE = {}   # 같은 파일·같은 말이면 다시 풀지 않는다 (엔딩에서 같은 편지를 여러 번 연다)


def decode_word(data, word):
    """(글, 정보) 를 돌려준다. 정보: sealed(인장 확인됨), pk.
    같은 내용·같은 말로 다시 부르면 저장해 둔 결과를 준다 — 서명 확인(순수 파이썬, 느림)을 되풀이하지 않게."""
    key = (hashlib.sha256(bytes(data)).digest(), (word or "").strip())
    hit = _DECODE_CACHE.get(key)
    if hit is not None:
        return hit[0], dict(hit[1])
    text, info = _decode_word(data, word)
    if len(_DECODE_CACHE) >= 4:
        _DECODE_CACHE.clear()
    _DECODE_CACHE[key] = (text, dict(info))
    return text, info


def _decode_word(data, word):
    if len(data) < _HEAD3.size + 32:
        raise MiaFormatError(BROKEN_TEXT)
    if not word:
        raise MiaWordError(WORD_TEXT)
    _, ver, flags, subject, size, stamp, salt, nonce, iters, pk = _HEAD3.unpack_from(data)
    if size > MAX_TEXT_BYTES or not (1000 <= iters <= 5000000):
        raise MiaFormatError(BROKEN_TEXT)
    head, ct, tag = data[:_HEAD3.size], data[_HEAD3.size:-32], data[-32:]
    for cand in word_candidates(word):
        master = _word_master(cand, salt, iters)
        k_enc, k_mac = _subkeys(master, salt)
        if hmac.compare_digest(_hm(k_mac, head, ct), tag):
            word = cand
            break
    else:
        raise MiaWordError(WRONG_WORD_TEXT)
    try:
        ct = aes_gcm_decrypt(_aes_key(master, salt), nonce[:12], ct, head)
    except ValueError:
        raise MiaFormatError(BROKEN_TEXT)
    try:
        payload = zlib.decompressobj().decompress(_stream(k_enc, nonce, ct), size + 2 * SLH_SIG_BYTES + 16)
    except zlib.error:
        raise MiaFormatError(BROKEN_TEXT)
    n = struct.unpack_from("<I", payload)[0] if len(payload) >= 4 else -1
    if n != SLH_SIG_BYTES or len(payload) < 4 + n:
        raise MiaFormatError(BROKEN_TEXT)
    sig, pos, rsig = payload[4:4 + n], 4 + n, b""
    if flags & 2:   # 답장 서명 칸이 있음
        rn = struct.unpack_from("<I", payload, pos)[0] if len(payload) >= pos + 4 else -1
        if rn not in (0, SLH_SIG_BYTES):
            raise MiaFormatError(BROKEN_TEXT)
        rsig, pos = payload[pos + 4:pos + 4 + rn], pos + 4 + rn
    if len(payload) != pos + size:
        raise MiaFormatError(BROKEN_TEXT)
    text = _utf8(payload[pos:])
    _, want_pk = _seal_keys(master)
    sealed = hmac.compare_digest(want_pk, pk) and slh_verify(letter_body(text).encode("utf-8"), sig, pk, SEAL_CTX)
    reply = letter_reply(text)
    # 답장 서명: None = 답장 없음, True = 언니의 서명 확인, False = 서명 없음/맞지 않음(다른 프로그램으로 고침)
    reply_signed = None
    if reply:
        reply_signed = bool(rsig) and slh_verify(reply.encode("utf-8"), rsig, _reply_keys(master)[1], REPLY_CTX)
    return text, dict(sealed=sealed, pk=pk, salt=salt, iters=iters, reply_signed=reply_signed, word=word)


# ---------- 형식 ----------
def _xor(data, stamp):
    out = bytearray(len(data))
    salt = struct.pack("<I", stamp)
    for block in range((len(data) + 31) // 32):
        key = hashlib.sha256(_SEED + salt + struct.pack("<I", block)).digest()
        i = block * 32
        for j, k in enumerate(key[: len(data) - i]):
            out[i + j] = data[i + j] ^ k
    return bytes(out)


def encode(text, stamp=None):
    raw = text.encode("utf-8")
    stamp = int(time.time()) & 0xFFFFFFFF if stamp is None else int(stamp)
    head = _HEAD.pack(MAGIC, VERSION, 0, 7, len(raw), zlib.crc32(raw) & 0xFFFFFFFF, stamp)
    return head + _xor(zlib.compress(raw, 9), stamp)


def header(data):
    if len(data) < _HEAD.size or data[:4] != MAGIC:
        raise MiaFormatError("MIA 파일이 아닙니다.")
    if data[4] == 3:
        if len(data) < _HEAD3.size:   # 머리말 자체가 긁히거나 끊긴 저장 — unpack_from 대신 늘 MiaFormatError로
            raise MiaFormatError(BROKEN_TEXT)
        _, ver, flags, subject, size, stamp, _, _, iters, pk = _HEAD3.unpack_from(data)
        return dict(version=ver, subject=subject, size=size, crc=0, written=stamp, locked=True, word=True, pk=pk, iters=iters)
    if data[4] == 2:
        if len(data) < _HEAD2.size:
            raise MiaFormatError(BROKEN_TEXT)
        _, ver, flags, subject, size, stamp, _, _ = _HEAD2.unpack_from(data)
        return dict(version=ver, subject=subject, size=size, crc=0, written=stamp, locked=True, word=False)
    _, ver, _, subject, size, crc, stamp = _HEAD.unpack_from(data)
    return dict(version=ver, subject=subject, size=size, crc=crc, written=stamp, locked=False, word=False)


def decode(data, key=None, word=None):
    h = header(data)
    if h["version"] == 3:
        return decode_word(data, word)[0]
    if h["version"] == 2:
        return decode_locked(data, key)
    if h["version"] != VERSION:
        raise MiaFormatError("지원하지 않는 버전입니다.")
    if h["size"] > MAX_TEXT_BYTES:
        raise MiaFormatError("파일이 너무 큽니다.")
    try:
        # 머리말의 크기 + 1 까지만 푼다 — 압축 폭탄(작은 파일이 풀리면 수 GB)을 메모리를 불리기 전에 끊는다.
        # v2·v3·Go 메모장(zlibInflate limit)과 같은 규칙. (하루카: 압축 폭탄)
        raw = zlib.decompressobj().decompress(_xor(data[_HEAD.size:], h["written"]), h["size"] + 1)
    except zlib.error:
        raise MiaFormatError(BROKEN_TEXT)
    if len(raw) != h["size"] or zlib.crc32(raw) & 0xFFFFFFFF != h["crc"]:
        raise MiaFormatError(BROKEN_TEXT)
    return _utf8(raw)


def read_text(path, key=None, word=None):
    """v3 은 말(word)이 있어야 열린다. v2 는 열쇠를 안 주면 같은 폴더의 열쇠 파일을 쓴다."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] != MAGIC:
        if looks_like_broken_mia(data):
            # 이진 편지를 글로 착각해 보여 주지 않는다(그대로 저장하면 원래 편지를 덮는다) → MIA 수리기사
            raise MiaFormatError(BROKEN_TEXT)
        return data.decode("utf-8-sig", "replace")
    if key is None and data[4] == 2:
        key = load_key(os.path.dirname(os.path.abspath(path)))
    return decode(data, key, word)


def looks_like_broken_mia(data):
    """머리말이 없는데(앞에 무엇이 붙었거나 긁힘) 글도 아닌 것 — 옛날 일반 텍스트 편지가 아니다.
    Go 메모장(codec.go looksLikeBrokenMia)과 같은 규칙."""
    i = data.find(MAGIC)
    if 0 <= i <= 16:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return b"\x00" in data


def looks_valid(path):
    """말 없이 볼 수 있는 만큼만 본다: 머리말·버전·최소 길이. (자체 수리에서 '깨진 파일'을 가려내는 데 씀)"""
    try:
        with open(path, "rb") as f:
            data = f.read(_HEAD3.size + 64)
            size = os.fstat(f.fileno()).st_size
    except OSError:
        return False
    if len(data) < _HEAD.size or data[:4] != MAGIC:
        return False
    need = {1: _HEAD.size + 8, 2: _HEAD2.size + 32, 3: _HEAD3.size + 32 + 16}.get(data[4])
    return need is not None and size >= need


BACKUP_SUFFIX = ".bak"


def read_sealed(path, word):
    """v3 편지를 말로 연다: (글, 정보)."""
    with open(path, "rb") as f:
        return decode_word(f.read(), word)


def stamp17():
    lt = time.localtime()
    return time.mktime((lt.tm_year, lt.tm_mon, 17, 17, 7, 0, 0, 0, -1))


def _atomic_write(path, data):
    """임시 파일에 다 쓰고 디스크에 내려쓴(fsync) 뒤에만 바꿔치기한다.
    디스크가 꽉 차거나 쓰는 도중 꺼져도 원래 편지는 그대로 남고, 반쯤 쓴 .tmp 도 남기지 않는다.
    (시험: tests/test_native_faults.py — C 로 만든 장애 주입으로 write·fsync·rename 을 실패시킨다)"""
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError as e:
                if e.errno not in (errno.EINVAL, errno.ENOTSUP, errno.EROFS):
                    raise   # 디스크 오류 → 바꿔치기하지 않는다
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_text(path, text, mtime=None, key=None, word=None):
    """말(word)을 주면 v3(둘만 아는 말 + 미아의 인장), 열쇠가 있으면 v2, 아니면 v1."""
    if word:
        data = encode_word(text, word)
    else:
        if key is None:
            key = load_key(os.path.dirname(os.path.abspath(path)))
        data = encode_locked(text, key) if key else encode(text)
    _atomic_write(path, data)
    t = stamp17() if mtime is None else mtime
    try:
        os.utime(path, (t, t))
    except OSError:
        pass


# ---------- 편지 ----------
class Letter:
    """body: 답장 표시 줄까지(고치지 않는 부분), reply: 그 아래 답장."""

    def __init__(self, path, text="", word=None, sealed=None):
        self.path = path
        self.word = word
        self.sealed = sealed
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if MARK in text:
            head, tail = text.split(MARK, 1)
            self.body, self.reply = head + MARK, tail.strip("\n")
        else:
            self.body, self.reply = text.rstrip("\n") + "\n\n" + "─" * 24 + "\n" + MARK, ""

    @property
    def text(self):
        return self.body + "\n" + (self.reply + "\n" if self.reply else "\n")

    def save(self, path=None):
        write_text(path or self.path, self.text.replace("\n", "\r\n"), word=self.word)


def find():
    home = os.path.expanduser("~")
    places = [os.path.join(os.environ.get("APPDATA", home), "RenPy", "MIA-gamong"),
              os.path.join(home, ".renpy", "MIA-gamong"),
              os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "saves")]
    for p in places:
        f = os.path.join(p, NAME)
        if os.path.exists(f):
            return os.path.normpath(f)
    raise FileNotFoundError(NAME + NOT_FOUND_TEXT)


def load(path=None, word=None):
    path = path or find()
    if is_word_locked(path):
        text, info = read_sealed(path, word)
        return Letter(path, text, word=info["word"], sealed=info["sealed"])
    return Letter(path, read_text(path))

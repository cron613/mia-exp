"""편지(mia_letter.py) 시험. Ren'Py 없이 돈다.

    python -m unittest tests.test_letter -v
"""
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "game", "python-packages"))
import mia_letter as L  # noqa: E402

VEC = os.path.join(ROOT, "tests", "letter_vectors")


class SlhChainTests(unittest.TestCase):
    @staticmethod
    def reference(slh, x, start, steps, address):
        for index in range(start, start + steps):
            address.hash(index)
            x = slh._th(address, x)
        return x

    def test_all_chain_ranges_and_address_state(self):
        import mia_crypto_native as native
        slh = L._Slh(bytes(range(16)))
        for start in range(16):
            for steps in range(16 - start):
                original = L._Adrs(bytes(range(32)))
                optimized = original.copy()
                portable = original.copy()
                x = bytes(range(16, 32))
                expected = self.reference(slh, x, start, steps, original)
                self.assertEqual(slh.chain_(x, start, steps, optimized), expected)
                self.assertEqual(optimized.b, original.b)
                with patch.object(slh, "_native_chain", return_value=None):
                    self.assertEqual(slh.chain_(x, start, steps, portable), expected)
                self.assertEqual(portable.b, original.b)
                library = native._library()
                if getattr(library, "mia_slh_chain", None) is not None:
                    self.assertEqual(native.slh_chain(slh.pk_seed,
                                     L._Adrs(bytes(range(32))).compressed(),
                                     x, start, steps), expected)

    def test_deterministic_signature_matches_reference(self):
        seed, prf, public_seed = (bytes([i]) * 16 for i in range(3))
        with patch.object(L._Slh, "chain_", self.reference):
            sk, pk = L.slh_keygen(seed, prf, public_seed)
            expected = L.slh_sign(b"MIA chain test", sk)
        self.assertEqual(L.slh_keygen(seed, prf, public_seed), (sk, pk))
        self.assertEqual(L.slh_sign(b"MIA chain test", sk), expected)
        self.assertTrue(L.slh_verify(b"MIA chain test", expected, pk))
        self.assertFalse(L.slh_verify(b"modified", expected, pk))


class NativeGcmTests(unittest.TestCase):
    def setUp(self):
        import mia_crypto_native as native
        self.native = native
        self.key = bytes(range(32))
        self.nonce = bytes(range(12))

    def test_native_matches_portable_aes_gcm(self):
        if self.native._library() is None:
            self.skipTest("Windows CNG library unavailable")
        for size in (0, 1, 15, 16, 17, 1024, 16384):
            with self.subTest(size=size):
                data = bytes(i % 251 for i in range(size))
                aad = b"MIA test header"
                expected = L._aes_gcm_encrypt_python(self.key, self.nonce, data, aad)
                self.assertEqual(self.native.encrypt(self.key, self.nonce, data, aad), expected)
                self.assertEqual(self.native.decrypt(self.key, self.nonce, expected, aad), data)

    def test_native_authentication_failure_never_falls_back(self):
        if self.native._library() is None:
            self.skipTest("Windows CNG library unavailable")
        data = bytes(2048)
        aad = b"header"
        result = L.aes_gcm_encrypt(self.key, self.nonce, data, aad)
        tampered = result[:-1] + bytes([result[-1] ^ 1])
        with patch.object(L, "_aes_gcm_decrypt_python", side_effect=AssertionError("unexpected fallback")):
            with self.assertRaisesRegex(ValueError, "gcm"):
                L.aes_gcm_decrypt(self.key, self.nonce, tampered, aad)
            with self.assertRaisesRegex(ValueError, "gcm"):
                L.aes_gcm_decrypt(self.key, self.nonce, result, aad + b"!")

    def test_missing_native_library_uses_compatible_python_format(self):
        data = bytes(range(256)) * 8
        aad = b"header"
        expected = L._aes_gcm_encrypt_python(self.key, self.nonce, data, aad)
        with patch.object(self.native, "_library", return_value=None):
            self.assertEqual(L.aes_gcm_encrypt(self.key, self.nonce, data, aad), expected)
            self.assertEqual(L.aes_gcm_decrypt(self.key, self.nonce, expected, aad), data)


class Vectors(unittest.TestCase):
    """견본 편지(tests/letter_vectors) — Go 시험도 같은 견본을 연다."""

    def setUp(self):
        with open(os.path.join(VEC, "expected.json"), encoding="utf-8") as f:
            self.expected = json.load(f)

    def test_open(self):
        for name, e in self.expected.items():
            with self.subTest(name):
                text = L.read_text(os.path.join(VEC, name + ".mia"), word=e["word"])
                self.assertEqual(text, e["text"])

    def test_also_words(self):
        """말 규칙: 같은 말을 다르게 입력해도(띄어쓰기·한영 전환·NFD·Caps Lock·전각·숨은 글자) 열린다."""
        for name, e in self.expected.items():
            for w in e.get("also_words", []):
                with self.subTest(name, word=w):
                    L._DECODE_CACHE.clear()
                    self.assertEqual(L.read_text(os.path.join(VEC, name + ".mia"), word=w), e["text"])

    def test_word_rule_vectors_are_current(self):
        """word_rule.json(Go 가 맞춰 보는 견본)이 지금 mia_letter.py 의 말 규칙과 같다.
        말 규칙을 고쳤으면: python tools/make_letter_vectors.py"""
        import importlib.util
        spec = importlib.util.spec_from_file_location("mlv", os.path.join(ROOT, "tools", "make_letter_vectors.py"))
        mlv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mlv)
        with open(os.path.join(VEC, "word_rule.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), mlv.word_rule_cases())

    def test_wrong_words(self):
        for name, e in self.expected.items():
            for w in e["wrong_words"]:
                with self.subTest(name, word=w):
                    with self.assertRaises(L.MiaWordError):
                        L.read_text(os.path.join(VEC, name + ".mia"), word=w)

    def test_seal_and_reply_signature(self):
        _, info = L.read_sealed(os.path.join(VEC, "v3_word.mia"), "계란말이")
        self.assertTrue(info["sealed"])
        self.assertTrue(info["reply_signed"])


class RoundTrip(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, L.NAME)
        self.text = "MIA 보존 기록\r\n[48] 언니.\r\n" + L.MARK + "\r\n\r\n"

    def test_reply_keeps_seal(self):
        L.write_text(self.path, self.text, word="귤")
        letter = L.load(self.path, word="귤")
        letter.reply = "곧 갈게"
        letter.save()
        text, info = L.read_sealed(self.path, "귤")
        self.assertIn("곧 갈게", text)
        self.assertTrue(info["sealed"])
        self.assertTrue(info["reply_signed"])

    def test_tampered_file_is_refused(self):
        L.write_text(self.path, self.text, word="귤")
        data = bytearray(open(self.path, "rb").read())
        data[150] ^= 1
        with self.assertRaises(L.MiaFormatError):
            L.decode_word(bytes(data), "귤")

    def test_truncated_header_is_refused(self):
        """머리말 뒤가 끊긴 v2·v3 편지(20바이트는 넘지만 48·84바이트에는 못 미침) —
        struct.error 가 아니라 늘 MiaFormatError. (끊긴 저장·악의적 파일 모두 같은 모양)"""
        for ver, size in ((2, 35), (3, 35)):
            data = L.MAGIC + bytes([ver]) + b"\x00" * (size - 5)
            self.assertGreaterEqual(len(data), L._HEAD.size)
            with self.assertRaises(L.MiaFormatError):
                L.header(data)
            with self.assertRaises(L.MiaFormatError):
                L.decode(data, key=b"\x00" * 32, word="x")

    def test_looks_valid(self):
        L.write_text(self.path, self.text, word="귤")
        self.assertTrue(L.looks_valid(self.path))
        for name in ("v1_plain", "v3_word"):
            self.assertTrue(L.looks_valid(os.path.join(VEC, name + ".mia")))
        data = open(self.path, "rb").read()
        for broken in (b"", b"hello", data[:60], b"XXXX" + data[4:]):
            with open(self.path, "wb") as f:
                f.write(broken)
            self.assertFalse(L.looks_valid(self.path))
        self.assertFalse(L.looks_valid(os.path.join(self.dir, "없는 파일.mia")))

    def test_word_candidates(self):
        self.assertEqual(L.word_candidates("  계란말이 ")[:2], ["계란말이", "계란말"])
        self.assertEqual(L.word_candidates("귤"), ["귤", "rbf"])   # 한 글자: 마지막 글자 빼기 없음, 한글 자판으로 친 영문 후보만
        self.assertEqual(L.word_candidates("  "), [])



class MissingPieces(unittest.TestCase):
    """축제 컴퓨터의 파이썬에 무엇이 빠져 있어도 편지는 쓰고 열린다."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, L.NAME)
        self.text = "MIA 보존 기록\r\n" + L.MARK + "\r\n곧 갈게\r\n"

    def test_without_pbkdf2_hmac_same_key(self):
        """hashlib.pbkdf2_hmac 이 없는 빌드(OpenSSL 없음): 순수 파이썬으로 같은 열쇠."""
        L.write_text(self.path, self.text, word="귤")
        real = L.hashlib.pbkdf2_hmac
        del L.hashlib.pbkdf2_hmac
        try:
            L._DECODE_CACHE.clear()
            text, info = L.read_sealed(self.path, "귤")
            self.assertEqual(text, self.text)
            self.assertTrue(info["sealed"])
            L.write_text(self.path, self.text, word="계란말이")
        finally:
            L.hashlib.pbkdf2_hmac = real
        L._DECODE_CACHE.clear()
        self.assertEqual(L.read_sealed(self.path, "계란말이")[0], self.text, "대체 계산으로 잠근 편지를 보통 계산으로 연다")

    def test_letter_module_needs_no_cli_modules(self):
        """subprocess·tempfile·getpass 는 명령줄 도구에서만 — 없어도 편지 모듈은 불러와지고 쓰고 열린다."""
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        from chaos_harness import BrokenImports
        with BrokenImports({"subprocess": ImportError, "tempfile": ImportError, "getpass": ImportError}):
            import importlib
            fresh = importlib.import_module("mia_letter")
            fresh.write_text(self.path, self.text, word="귤")
            self.assertEqual(fresh.read_sealed(self.path, "귤")[0], self.text)



class Repairman(unittest.TestCase):
    """MIA 수리기사(Go 메모장 · tools/mia_memo_go/repair.go)와 게임(파이썬)이 함께 맞는지."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, L.NAME)
        with open(os.path.join(VEC, "v3_word.mia"), "rb") as f:
            self.orig = f.read()

    def test_binary_letter_is_never_read_as_text(self):
        """머리말 앞에 BOM 이 붙은 편지를 「옛날 일반 텍스트 편지」로 보고 깨진 글자를 보여 주지 않는다."""
        with open(self.path, "wb") as f:
            f.write(b"\xef\xbb\xbf" + self.orig)
        with self.assertRaises(L.MiaFormatError):
            L.read_text(self.path)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("언니에게.\n옛날 일반 텍스트 편지\n")
        self.assertIn("옛날", L.read_text(self.path))

    @unittest.skipUnless(__import__("shutil").which("go"), "Go 가 있어야 한다")
    def test_go_repairman_output_reads_in_game(self):
        """Go 수리기사가 고친 편지를 게임(파이썬)이 그대로 연다 — 원래 바이트와 같다."""
        import subprocess
        exe = os.path.join(self.dir, "memo")
        r = subprocess.run(["go", "build", "-o", exe, "."], cwd=os.path.join(ROOT, "tools", "mia_memo_go"),
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        wounded = b"\xef\xbb\xbf" + self.orig.replace(b"\n", b"\r\n") + b"\r\n"
        with open(self.path + ".txt", "wb") as f:          # 이름까지 바뀐 채
            f.write(wounded)
        r = subprocess.run([exe, "repair", self.path, "--word", "계란말이"], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("수리기사", r.stdout)
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), self.orig)
        L._DECODE_CACHE.clear()
        text, info = L.read_sealed(self.path, "계란말이")
        self.assertTrue(info["sealed"])
        kept = [n for n in os.listdir(self.dir) if ".고장-" in n]
        self.assertEqual(len(kept), 1, "상한 원본을 옆에 둔다")


if __name__ == "__main__":
    unittest.main()

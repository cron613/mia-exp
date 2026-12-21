#include <windows.h>
#include <bcrypt.h>
#include <stdint.h>
#include <string.h>

#define MIA_EXPORT __declspec(dllexport)
#define MIA_AUTH_TAG_MISMATCH ((NTSTATUS)0xC000A002L)

enum MiaCryptoResult {
    MIA_CRYPTO_OK = 0,
    MIA_CRYPTO_UNAVAILABLE = 1,
    MIA_CRYPTO_BAD_TAG = 2
};

MIA_EXPORT uint32_t mia_crypto_abi(void) {
    return 1;
}

/* Uses the OS AES-GCM provider; the .mia format and key derivation are unchanged. */
MIA_EXPORT int mia_aes256_gcm(int decrypt, const uint8_t *secret,
                              const uint8_t *nonce, const uint8_t *input,
                              uint32_t input_size, const uint8_t *aad,
                              uint32_t aad_size, uint8_t *output, uint8_t *tag) {
    BCRYPT_ALG_HANDLE algorithm = NULL;
    BCRYPT_KEY_HANDLE key = NULL;
    int result = MIA_CRYPTO_UNAVAILABLE;
    NTSTATUS status = BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_AES_ALGORITHM, NULL, 0);
    if (status < 0) goto cleanup;

    status = BCryptSetProperty(algorithm, BCRYPT_CHAINING_MODE,
                               (PUCHAR)BCRYPT_CHAIN_MODE_GCM,
                               sizeof(BCRYPT_CHAIN_MODE_GCM), 0);
    if (status < 0) goto cleanup;

    status = BCryptGenerateSymmetricKey(algorithm, &key, NULL, 0, (PUCHAR)secret, 32, 0);
    if (status < 0) goto cleanup;

    BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO auth;
    BCRYPT_INIT_AUTH_MODE_INFO(auth);
    auth.pbNonce = (PUCHAR)nonce;
    auth.cbNonce = 12;
    auth.pbAuthData = aad_size ? (PUCHAR)aad : NULL;
    auth.cbAuthData = aad_size;
    auth.pbTag = tag;
    auth.cbTag = 16;

    ULONG written = 0;
    if (decrypt) {
        status = BCryptDecrypt(key, (PUCHAR)input, input_size, &auth, NULL, 0,
                               output, input_size, &written, 0);
        if (status == MIA_AUTH_TAG_MISMATCH) result = MIA_CRYPTO_BAD_TAG;
    } else {
        status = BCryptEncrypt(key, (PUCHAR)input, input_size, &auth, NULL, 0,
                               output, input_size, &written, 0);
    }
    if (status >= 0 && written == input_size) result = MIA_CRYPTO_OK;

cleanup:
    /* Never leave unauthenticated plaintext in the caller's output buffer. */
    if (decrypt && result != MIA_CRYPTO_OK && input_size)
        SecureZeroMemory(output, input_size);
    if (key) BCryptDestroyKey(key);
    if (algorithm) BCryptCloseAlgorithmProvider(algorithm, 0);
    return result;
}

/* SLH-DSA SHA2-128 WOTS+: reuse the OS hash object for up to 15 steps. */
MIA_EXPORT int mia_slh_chain(const uint8_t *seed, const uint8_t *address,
                             const uint8_t *initial, uint32_t start,
                             uint32_t steps, uint8_t *output) {
    enum { SEED_BYTES = 16, PREFIX_BYTES = 64, ADDRESS_BYTES = 22,
           DIGEST_BYTES = 32, HASH_INDEX = PREFIX_BYTES + ADDRESS_BYTES - 4,
           VALUE_OFFSET = PREFIX_BYTES + ADDRESS_BYTES };
    if (start > 15 || steps > 15 - start) return MIA_CRYPTO_UNAVAILABLE;
    uint8_t input[VALUE_OFFSET + SEED_BYTES] = {0};
    uint8_t digest[DIGEST_BYTES];
    memcpy(input, seed, SEED_BYTES);
    memcpy(input + PREFIX_BYTES, address, ADDRESS_BYTES);
    memcpy(input + VALUE_OFFSET, initial, SEED_BYTES);
    BCRYPT_HASH_HANDLE hash = NULL;
    NTSTATUS status = BCryptCreateHash(BCRYPT_SHA256_ALG_HANDLE, &hash,
                                       NULL, 0, NULL, 0, BCRYPT_HASH_REUSABLE_FLAG);
    for (uint32_t j = start; status >= 0 && j < start + steps; ++j) {
        memset(input + HASH_INDEX, 0, 3);
        input[HASH_INDEX + 3] = (uint8_t)j;
        status = BCryptHashData(hash, input, sizeof(input), 0);
        if (status >= 0) status = BCryptFinishHash(hash, digest, sizeof(digest), 0);
        if (status >= 0) memcpy(input + VALUE_OFFSET, digest, SEED_BYTES);
    }
    if (hash) BCryptDestroyHash(hash);
    if (status >= 0) memcpy(output, input + VALUE_OFFSET, SEED_BYTES);
    SecureZeroMemory(input, sizeof(input));
    SecureZeroMemory(digest, sizeof(digest));
    return status >= 0 ? MIA_CRYPTO_OK : MIA_CRYPTO_UNAVAILABLE;
}

use std::io::{Read, Write};

use aes::Aes256;
use aes_gcm::aead::{
    generic_array::{typenum::U16, GenericArray},
    Aead, KeyInit, Payload,
};
use aes_gcm::AesGcm;
use anyhow::{anyhow, bail, Context, Result};
use base64::{engine::general_purpose::STANDARD, Engine as _};
use flate2::read::DeflateDecoder;
use flate2::write::DeflateEncoder;
use flate2::Compression;
use pbkdf2::pbkdf2_hmac;
use rand::rngs::OsRng;
use rand::RngCore;
use serde_json::json;
use sha2::Sha256;

use crate::model::{Cipher, CompressionType, Data, Meta, Paste, PasteFormat};

type Aes256Gcm16 = AesGcm<Aes256, U16>;

pub const PBKDF2_ITERATIONS: u32 = 100_000;
pub const KEY_BYTES: usize = 32;
pub const SALT_BYTES: usize = 8;
pub const NONCE_BYTES: usize = 16;
pub const TAG_BYTES: usize = 16;

pub fn generate_key() -> String {
    let mut raw = [0_u8; KEY_BYTES];
    OsRng.fill_bytes(&mut raw);
    encode_key(&raw)
}

pub fn encode_key(raw: &[u8]) -> String {
    bs58::encode(raw).into_string()
}

pub fn decode_key(encoded: &str) -> Result<Vec<u8>> {
    bs58::decode(encoded)
        .into_vec()
        .context("invalid base58 key")
}

fn derive_key_material(
    key_bytes: &[u8],
    password: &str,
    salt: &[u8],
    iterations: u32,
) -> Result<[u8; 32]> {
    let mut output = [0_u8; KEY_BYTES];
    let mut input = Vec::with_capacity(key_bytes.len() + password.len());
    input.extend_from_slice(key_bytes);
    input.extend_from_slice(password.as_bytes());
    pbkdf2_hmac::<Sha256>(&input, salt, iterations, &mut output);
    Ok(output)
}

fn compress_raw_deflate(input: &[u8]) -> Result<Vec<u8>> {
    let mut encoder = DeflateEncoder::new(Vec::new(), Compression::default());
    encoder.write_all(input)?;
    Ok(encoder.finish()?)
}

fn decompress_raw_deflate(input: &[u8]) -> Result<Vec<u8>> {
    let mut decoder = DeflateDecoder::new(input);
    let mut out = Vec::new();
    decoder.read_to_end(&mut out)?;
    Ok(out)
}

fn build_inner_payload(plaintext: &str) -> Result<Vec<u8>> {
    let payload = json!({"paste": plaintext});
    Ok(serde_json::to_vec(&payload)?)
}

fn adata_json(adata: &Data) -> Result<String> {
    Ok(serde_json::to_string(adata)?)
}

pub fn encrypt_to_paste_json(
    plaintext: &str,
    password: &str,
    key_b58: Option<&str>,
) -> Result<(String, String)> {
    let key_b58 = match key_b58 {
        Some(value) if !value.is_empty() => value.to_string(),
        _ => generate_key(),
    };
    let key_bytes = decode_key(&key_b58)?;
    if key_bytes.len() != KEY_BYTES {
        bail!("key must decode to exactly 32 bytes");
    }

    let mut salt = [0_u8; SALT_BYTES];
    OsRng.fill_bytes(&mut salt);
    let mut iv = [0_u8; NONCE_BYTES];
    OsRng.fill_bytes(&mut iv);

    let derived = derive_key_material(&key_bytes, password, &salt, PBKDF2_ITERATIONS)?;
    let cipher = Aes256Gcm16::new_from_slice(&derived)
        .map_err(|_| anyhow!("invalid encryption key length"))?;

    let cipher_params = Cipher(
        STANDARD.encode(iv),
        STANDARD.encode(salt),
        PBKDF2_ITERATIONS,
        (KEY_BYTES * 8) as u32,
        (TAG_BYTES * 8) as u32,
        "aes".to_string(),
        "gcm".to_string(),
        CompressionType::Zlib,
    );
    let adata = Data(cipher_params, PasteFormat::Plaintext, 0, 0);
    let aad = adata_json(&adata)?;

    let inner = build_inner_payload(plaintext)?;
    let compressed = compress_raw_deflate(&inner)?;
    let nonce = GenericArray::from_slice(&iv);
    let encrypted = cipher
        .encrypt(
            nonce,
            Payload {
                msg: &compressed,
                aad: aad.as_bytes(),
            },
        )
        .map_err(|_| anyhow!("encryption failed"))?;

    let paste = Paste::new(STANDARD.encode(encrypted), adata, Meta::default());
    let paste_json = serde_json::to_string(&paste)?;
    Ok((key_b58, paste_json))
}

pub fn decrypt_paste_json(paste_json: &str, key_b58: &str, password: &str) -> Result<String> {
    let paste: Paste = serde_json::from_str(paste_json).context("invalid paste JSON")?;
    let cipher = &paste.adata.0;
    let key_bytes = decode_key(key_b58)?;
    if key_bytes.len() != KEY_BYTES {
        bail!("key must decode to exactly 32 bytes");
    }

    let salt = STANDARD
        .decode(cipher.salt_b64())
        .context("invalid base64 salt")?;
    let iv = STANDARD
        .decode(cipher.iv_b64())
        .context("invalid base64 iv")?;
    let iterations = cipher.iterations();
    let derived = derive_key_material(&key_bytes, password, &salt, iterations)?;
    let key = Aes256Gcm16::new_from_slice(&derived)
        .map_err(|_| anyhow!("invalid decryption key length"))?;
    let aad = serde_json::to_string(&paste.adata)?;
    let ct = STANDARD
        .decode(&paste.ct)
        .context("invalid base64 ciphertext")?;
    let tag_len = (cipher.tag_bits() / 8) as usize;
    if ct.len() < tag_len {
        bail!("ciphertext too short");
    }
    let (ciphertext, tag) = ct.split_at(ct.len() - tag_len);
    let mut combined = Vec::with_capacity(ct.len());
    combined.extend_from_slice(ciphertext);
    combined.extend_from_slice(tag);
    let nonce = GenericArray::from_slice(&iv);
    let decrypted = key
        .decrypt(
            nonce,
            Payload {
                msg: &combined,
                aad: aad.as_bytes(),
            },
        )
        .map_err(|_| anyhow!("decryption failed"))?;

    let payload = match cipher.compression() {
        CompressionType::Zlib => decompress_raw_deflate(&decrypted)?,
        CompressionType::None => decrypted,
    };

    let value: serde_json::Value =
        serde_json::from_slice(&payload).context("invalid inner JSON")?;
    let text = value
        .get("paste")
        .and_then(serde_json::Value::as_str)
        .ok_or_else(|| anyhow!("missing paste field"))?;
    Ok(text.to_string())
}

pub fn decrypt_paste_json_with_optional_key(
    paste_json: &str,
    key_b58: Option<&str>,
    password: &str,
) -> Result<String> {
    let key = key_b58.ok_or_else(|| anyhow!("missing key"))?;
    decrypt_paste_json(paste_json, key, password)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trip_without_password() {
        let (key, json) = encrypt_to_paste_json("hello world", "", None).unwrap();
        let plaintext = decrypt_paste_json(&json, &key, "").unwrap();
        assert_eq!(plaintext, "hello world");
    }

    #[test]
    fn round_trip_with_password() {
        let (key, json) = encrypt_to_paste_json("hello world", "s3cr3t", None).unwrap();
        let plaintext = decrypt_paste_json(&json, &key, "s3cr3t").unwrap();
        assert_eq!(plaintext, "hello world");
    }

    #[test]
    fn decrypt_fixture_pastes() {
        for (file, expected_plaintext, password) in [
            (
                "tests/fixtures/no_password.json",
                "Rust fixture plaintext\nLine two",
                "",
            ),
            (
                "tests/fixtures/with_password.json",
                "Password-protected fixture text",
                "s3cr3t-password",
            ),
        ] {
            let json = std::fs::read_to_string(file).unwrap();
            let paste: Paste = serde_json::from_str(&json).unwrap();
            let key = if file.contains("no_password") {
                "5hVKcmTg1PbzYZVRyUoveNpYcZN2XCDf1LNp9n4TQgfA"
            } else {
                "9RY1Hu9G6CTH2KBXDeopJBjhnNgg6w23uAudfBR6aU4Q"
            };
            let plaintext = decrypt_paste_json(&json, key, password).unwrap();
            assert_eq!(plaintext, expected_plaintext);
            assert_eq!(paste.v, 2);
        }
    }

    #[test]
    fn deflate_output_has_no_zlib_header() {
        let compressed = compress_raw_deflate(b"hello").unwrap();
        assert_ne!(compressed.first().copied(), Some(0x78));
    }

    #[test]
    fn wrong_key_decrypt_fails() {
        let (key, json) = encrypt_to_paste_json("hello world", "", None).unwrap();
        let other_key = if key == "5hVKcmTg1PbzYZVRyUoveNpYcZN2XCDf1LNp9n4TQgfA" {
            "9RY1Hu9G6CTH2KBXDeopJBjhnNgg6w23uAudfBR6aU4Q"
        } else {
            "5hVKcmTg1PbzYZVRyUoveNpYcZN2XCDf1LNp9n4TQgfA"
        };
        assert!(decrypt_paste_json(&json, other_key, "").is_err());
    }
}

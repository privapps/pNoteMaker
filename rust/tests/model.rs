use pnotemaker::model::{Cipher, CompressionType, Data, PasteFormat};

#[test]
fn adata_serializes_as_ordered_compact_array() {
    let cipher = Cipher(
        "iv".into(),
        "salt".into(),
        100_000,
        256,
        128,
        "aes".into(),
        "gcm".into(),
        CompressionType::Zlib,
    );
    let data = Data(cipher, PasteFormat::Plaintext, 0, 0);

    let json = serde_json::to_string(&data).unwrap();
    assert_eq!(
        json,
        r#"[["iv","salt",100000,256,128,"aes","gcm","zlib"],"plaintext",0,0]"#
    );
}

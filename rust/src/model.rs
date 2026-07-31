use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum CompressionType {
    #[serde(rename = "zlib")]
    Zlib,
    #[serde(rename = "none")]
    None,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum PasteFormat {
    #[serde(rename = "plaintext")]
    Plaintext,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Meta {
    pub expire: String,
}

impl Default for Meta {
    fn default() -> Self {
        Self {
            expire: "never".to_string(),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Cipher(
    pub String,
    pub String,
    pub u32,
    pub u32,
    pub u32,
    pub String,
    pub String,
    pub CompressionType,
);
impl Cipher {
    pub fn iv_b64(&self) -> &str {
        &self.0
    }

    pub fn salt_b64(&self) -> &str {
        &self.1
    }

    pub fn iterations(&self) -> u32 {
        self.2
    }

    pub fn key_bits(&self) -> u32 {
        self.3
    }

    pub fn tag_bits(&self) -> u32 {
        self.4
    }

    pub fn algorithm(&self) -> &str {
        &self.5
    }

    pub fn mode(&self) -> &str {
        &self.6
    }

    pub fn compression(&self) -> &CompressionType {
        &self.7
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Data(pub Cipher, pub PasteFormat, pub u8, pub u8);

impl Data {
    pub fn cipher(&self) -> &Cipher {
        &self.0
    }

    pub fn format(&self) -> &PasteFormat {
        &self.1
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Paste {
    pub v: u8,
    pub ct: String,
    pub adata: Data,
    pub meta: Meta,
}

impl Paste {
    pub fn new(ct: String, adata: Data, meta: Meta) -> Self {
        Self {
            v: 2,
            ct,
            adata,
            meta,
        }
    }
}

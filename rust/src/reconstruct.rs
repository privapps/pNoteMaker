use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};

use anyhow::{anyhow, Result};
use serde_json::Value;

fn flatten_separators(input: &str) -> String {
    input.replace(['/', '\\'], "_")
}

fn unwrap_code_block(content: &str) -> (String, String) {
    let lines: Vec<&str> = content.split('\n').collect();
    if lines.len() >= 2
        && lines.first().is_some_and(|line| {
            line.starts_with("```") && lines.last().is_some_and(|last| last.trim() == "```")
        })
    {
        let lang = lines[0][3..].trim();
        let ext = if lang.is_empty() {
            ".txt".to_string()
        } else {
            format!(".{lang}")
        };
        let text = lines[1..lines.len() - 1].join("\n");
        (text, ext)
    } else {
        (content.to_string(), ".md".to_string())
    }
}

pub fn decrypt_to_files(parsed: &Value, output_dir: impl AsRef<Path>) -> Result<Vec<PathBuf>> {
    let arr = parsed
        .as_array()
        .ok_or_else(|| anyhow!("Invalid decrypted structure: expected array"))?;
    if arr.is_empty() {
        return Ok(vec![]);
    }
    let records = arr[0].as_array().ok_or_else(|| {
        anyhow!("Invalid decrypted structure: expected [records, metadata] or [records]")
    })?;
    let metadata = arr.get(1).and_then(|v| v.as_object());
    let title = metadata
        .and_then(|obj| obj.get("name"))
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .trim();
    let title = flatten_separators(title);

    let mut target = output_dir.as_ref().to_path_buf();
    if !title.is_empty() {
        target = target.join(title);
    }
    fs::create_dir_all(&target)?;

    let mut seen: HashMap<String, usize> = HashMap::new();
    let index_width = std::cmp::max(2, records.len().to_string().len());
    let mut written = Vec::with_capacity(records.len());

    for (idx, record) in records.iter().enumerate() {
        let record_obj = record
            .as_object()
            .ok_or_else(|| anyhow!("Invalid record entry"))?;
        let name = record_obj
            .get("name")
            .and_then(|v| v.as_str())
            .unwrap_or("");
        let content = record_obj
            .get("content")
            .and_then(|v| v.as_str())
            .unwrap_or("");
        let safe_name = flatten_separators(name)
            .replace(' ', "_")
            .trim()
            .to_string();
        let safe_name = if safe_name.is_empty() {
            "file".to_string()
        } else {
            safe_name
        };
        let (unwrapped, ext) = unwrap_code_block(content);
        let base = format!("{safe_name}{ext}");
        let suffix_name = if let Some(count) = seen.get_mut(&base) {
            *count += 1;
            format!("{safe_name}-{}", *count)
        } else {
            seen.insert(base.clone(), 0);
            safe_name.clone()
        };
        let filename = format!(
            "{:0width$}_{}{}",
            idx + 1,
            suffix_name,
            ext,
            width = index_width
        );
        let path = target.join(filename);
        fs::write(&path, unwrapped)?;
        written.push(path);
    }

    Ok(written)
}

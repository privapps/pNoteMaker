use std::cmp::Ordering;
use std::fs;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Record {
    pub name: String,
    pub content: String,
    pub date: String,
}

fn transform_name(name: &str) -> String {
    name.replace('_', " ").trim().to_string()
}

fn transformed_stem(path: &Path) -> String {
    transform_name(
        path.file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or_default(),
    )
}

fn rfc3339_utc_from_mtime(path: &Path) -> Result<String> {
    let modified = path.metadata()?.modified()?;
    let dt: DateTime<Utc> = modified.into();
    Ok(dt.to_rfc3339())
}

fn read_file_text(path: &Path) -> Result<String> {
    fs::read_to_string(path).with_context(|| format!("failed to read {}", path.display()))
}

fn is_fd_path(path: &Path) -> bool {
    path.to_string_lossy().starts_with("/dev/fd/")
}

fn wrap_if_needed(path: &Path, content: String) -> String {
    if path
        .extension()
        .and_then(|s| s.to_str())
        .map(|s| s.eq_ignore_ascii_case("md") || s.eq_ignore_ascii_case("markdown"))
        .unwrap_or(false)
    {
        content
    } else {
        let lang = path
            .extension()
            .and_then(|s| s.to_str())
            .map(|s| s.to_lowercase())
            .unwrap_or_else(|| "text".to_string());
        format!("```{lang}\n{content}\n```")
    }
}

pub fn combine_files_to_json(
    file_paths: &[String],
    title: &str,
    description: &str,
    names: Option<&[String]>,
    contents: Option<&[String]>,
) -> Result<Value> {
    if file_paths.is_empty() {
        return Ok(Value::Array(vec![]));
    }

    let mut records = Vec::with_capacity(file_paths.len());
    for (index, file_path) in file_paths.iter().enumerate() {
        let path = Path::new(file_path);
        if !path.exists() {
            anyhow::bail!("File not found: {file_path}");
        }
        if !is_fd_path(path) && !path.is_file() {
            anyhow::bail!("Not a file: {file_path}");
        }

        let content = if let Some(values) = contents.and_then(|values| values.get(index)) {
            values.clone()
        } else {
            read_file_text(path)?
        };
        let date = rfc3339_utc_from_mtime(path)?;
        let record_name = names
            .and_then(|values| values.get(index).cloned())
            .unwrap_or_else(|| transformed_stem(path));
        let name = transform_name(&record_name);

        records.push(Record {
            name,
            content,
            date,
        });
    }

    Ok(json!([records, {"name": title, "description": description}]))
}

pub fn combine_folder_to_json(folder: &Path, title: &str, description: &str) -> Result<Value> {
    if !folder.exists() {
        anyhow::bail!("Folder not found: {}", folder.display());
    }
    if !folder.is_dir() {
        anyhow::bail!("Not a directory: {}", folder.display());
    }

    let mut entries: Vec<PathBuf> = fs::read_dir(folder)?
        .filter_map(|entry| entry.ok().map(|e| e.path()))
        .filter(|path| path.is_file())
        .collect();
    entries.sort_by(|a, b| match transformed_stem(a).cmp(&transformed_stem(b)) {
        Ordering::Equal => a.cmp(b),
        other => other,
    });

    let folder_title = if title.is_empty() {
        transform_name(
            folder
                .file_name()
                .and_then(|s| s.to_str())
                .unwrap_or_default(),
        )
    } else {
        title.to_string()
    };

    let mut records = Vec::with_capacity(entries.len());
    for path in entries {
        let content = read_file_text(&path)?;
        let wrapped = wrap_if_needed(&path, content);
        records.push(Record {
            name: transformed_stem(&path),
            content: wrapped,
            date: rfc3339_utc_from_mtime(&path)?,
        });
    }

    Ok(json!([records, {"name": folder_title, "description": description}]))
}

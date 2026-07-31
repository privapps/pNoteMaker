use std::fs;

use pnotemaker::reconstruct::decrypt_to_files;
use serde_json::json;
use tempfile::tempdir;

#[test]
fn unwraps_code_blocks_and_flattens_title_and_names() {
    let parsed = json!([
        [
            {"name": "script", "content": "```py\nprint('hello')\n```", "date": "2025-01-01T00:00:00Z"}
        ],
        {"name": "My Project", "description": ""}
    ]);

    let dir = tempdir().unwrap();
    let written = decrypt_to_files(&parsed, dir.path()).unwrap();
    assert_eq!(written.len(), 1);
    assert!(written[0].to_string_lossy().contains("My Project"));
    assert!(written[0].ends_with("01_script.py"));
    assert_eq!(fs::read_to_string(&written[0]).unwrap(), "print('hello')");
}

#[test]
fn duplicates_get_suffix_and_prefix_widens() {
    let records: Vec<_> = (0..100)
        .map(|idx| json!({"name": format!("file-{idx}"), "content": idx.to_string(), "date": ""}))
        .collect();
    let parsed = json!([records]);
    let dir = tempdir().unwrap();
    let written = decrypt_to_files(&parsed, dir.path()).unwrap();
    assert_eq!(written[0].file_name().unwrap(), "001_file-0.md");
    assert_eq!(written[99].file_name().unwrap(), "100_file-99.md");
}

#[test]
fn mixed_types_and_path_flattening() {
    let parsed = json!([
        [
            {"name": "ODS Table/Query", "content": "```sql\nselect 1\n```", "date": ""},
            {"name": r"Windows\Path", "content": "text", "date": ""}
        ],
        {"name": "Project/Notes", "description": ""}
    ]);

    let dir = tempdir().unwrap();
    let written = decrypt_to_files(&parsed, dir.path()).unwrap();
    assert!(written[0].to_string_lossy().contains("Project_Notes"));
    assert!(written[0].ends_with("01_ODS_Table_Query.sql"));
    assert!(written[1].ends_with("02_Windows_Path.md"));
}

#[test]
fn empty_input_returns_empty_vec() {
    let parsed = json!([]);
    let dir = tempdir().unwrap();
    let written = decrypt_to_files(&parsed, dir.path()).unwrap();
    assert!(written.is_empty());
}

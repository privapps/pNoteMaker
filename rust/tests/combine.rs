use std::fs::{self, File};
use std::os::unix::io::AsRawFd;

use pnotemaker::combine::{combine_files_to_json, combine_folder_to_json};
use tempfile::tempdir;

#[test]
fn combine_single_file_and_transform_name() {
    let dir = tempdir().unwrap();
    let file = dir.path().join("my_file_name.md");
    fs::write(&file, "hello").unwrap();

    let file_paths = vec![file.to_string_lossy().to_string()];
    let json = combine_files_to_json(&file_paths, "", "", None, None).unwrap();
    let records = json.as_array().unwrap()[0].as_array().unwrap();
    assert_eq!(records[0]["name"], "my file name");
    assert_eq!(records[0]["content"], "hello");
}

#[test]
fn combine_folder_wraps_non_md_and_sorts_by_transformed_stem() {
    let dir = tempdir().unwrap();
    fs::write(dir.path().join("b_file.txt"), "b").unwrap();
    fs::write(dir.path().join("a_file.md"), "a").unwrap();

    let json = combine_folder_to_json(dir.path(), "", "").unwrap();
    let records = json.as_array().unwrap()[0].as_array().unwrap();
    assert_eq!(records[0]["name"], "a file");
    assert_eq!(records[0]["content"], "a");
    assert_eq!(records[1]["content"], "```txt\nb\n```");
}

#[test]
fn combine_fd_input_works() {
    let dir = tempdir().unwrap();
    let file = dir.path().join("fd_input.txt");
    fs::write(&file, "from fd").unwrap();
    let handle = File::open(&file).unwrap();
    let fd_path = format!("/dev/fd/{}", handle.as_raw_fd());

    let json = combine_files_to_json(&[fd_path], "", "", None, None).unwrap();
    let records = json.as_array().unwrap()[0].as_array().unwrap();
    assert_eq!(records[0]["content"], "from fd");
    assert!(records[0]["name"]
        .as_str()
        .unwrap()
        .chars()
        .all(|c| c.is_ascii_digit()));
    drop(handle);
}

#[test]
fn combine_missing_file_errors() {
    let err =
        combine_files_to_json(&["/no/such/file".to_string()], "", "", None, None).unwrap_err();
    assert!(err.to_string().contains("File not found"));
}

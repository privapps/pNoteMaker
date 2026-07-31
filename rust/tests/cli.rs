use std::fs;

use assert_cmd::Command;
use tempfile::tempdir;

#[test]
fn encrypt_then_decrypt_round_trip_end_to_end() {
    let dir = tempdir().unwrap();
    let input = dir.path().join("hello.txt");
    fs::write(&input, "Hello CLI").unwrap();

    let mut encrypt = Command::cargo_bin("pNoteMaker").unwrap();
    encrypt
        .current_dir(dir.path())
        .args(["encrypt", input.to_str().unwrap()]);
    let output = encrypt.assert().success().get_output().stdout.clone();
    let key = String::from_utf8(output).unwrap().trim().to_string();
    assert!(!key.is_empty());

    let encrypted_path = dir.path().join(format!("{key}.json"));
    assert!(encrypted_path.exists());

    let mut decrypt = Command::cargo_bin("pNoteMaker").unwrap();
    decrypt
        .current_dir(dir.path())
        .args(["decrypt", encrypted_path.to_str().unwrap()]);
    let output = decrypt.assert().success().get_output().stdout.clone();
    let plaintext = String::from_utf8(output).unwrap();
    assert!(plaintext.contains("Hello CLI"));
}

#[test]
fn folder_mode_and_output_reconstruction_work() {
    let dir = tempdir().unwrap();
    let folder = dir.path().join("project_files");
    fs::create_dir(&folder).unwrap();
    fs::write(folder.join("notes.md"), "# Notes").unwrap();
    fs::write(folder.join("script.py"), "print('x')").unwrap();

    let mut encrypt = Command::cargo_bin("pNoteMaker").unwrap();
    encrypt
        .current_dir(dir.path())
        .args(["encrypt", "-f", folder.to_str().unwrap()]);
    let key = String::from_utf8(encrypt.assert().success().get_output().stdout.clone()).unwrap();
    let key = key.trim().to_string();

    let encrypted_path = dir.path().join(format!("{key}.json"));
    let output_dir = dir.path().join("out");

    let mut decrypt = Command::cargo_bin("pNoteMaker").unwrap();
    decrypt.current_dir(dir.path()).args([
        "decrypt",
        encrypted_path.to_str().unwrap(),
        "-o",
        output_dir.to_str().unwrap(),
    ]);
    let stdout = String::from_utf8(decrypt.assert().success().get_output().stdout.clone()).unwrap();
    assert!(stdout.contains("notes"));
    assert!(stdout.contains("script"));
    assert!(output_dir.exists());
}

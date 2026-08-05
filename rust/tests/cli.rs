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

#[test]
fn version_reports_crate_version() {
    let mut command = Command::cargo_bin("pNoteMaker").unwrap();
    let output = command
        .args(["--version"])
        .assert()
        .success()
        .get_output()
        .clone();

    assert_eq!(
        String::from_utf8_lossy(&output.stdout),
        "pNoteMaker 0.0.1\n"
    );
    assert!(output.stderr.is_empty());
}

#[test]
fn invalid_input_is_reported_and_publish_is_not_a_command() {
    let mut missing_files = Command::cargo_bin("pNoteMaker").unwrap();
    let output = missing_files
        .args(["encrypt"])
        .assert()
        .failure()
        .get_output()
        .clone();
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains("must specify either files or --folder"));

    let mut publish = Command::cargo_bin("pNoteMaker").unwrap();
    let output = publish
        .args(["publish"])
        .assert()
        .failure()
        .get_output()
        .clone();
    let stderr = String::from_utf8_lossy(&output.stderr);
    assert!(stderr.contains("unrecognized subcommand 'publish'"));
}

fn python_cli() -> std::process::Command {
    let project_dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../python");
    let mut command = std::process::Command::new("uv");
    command
        .args(["run", "--project"])
        .arg(project_dir)
        .arg("pNoteMaker");
    command
}

#[test]
fn python_publish_is_not_a_command() {
    let help = python_cli().arg("--help").output().unwrap();
    assert!(help.status.success());
    let help_stdout = String::from_utf8_lossy(&help.stdout);
    assert!(help_stdout.contains("encrypt"));
    assert!(help_stdout.contains("decrypt"));
    assert!(!help_stdout.contains("publish"));

    let output = python_cli().args(["publish"]).output().unwrap();
    assert!(!output.status.success());
    assert!(String::from_utf8_lossy(&output.stderr).contains("invalid choice: 'publish'"));
}

#[test]
fn python_and_rust_cli_round_trip_with_folder_reconstruction() {
    let dir = tempdir().unwrap();
    let source_dir = dir.path().join("project_files");
    fs::create_dir(&source_dir).unwrap();
    fs::write(source_dir.join("notes.md"), "# Shared notes\n").unwrap();
    fs::write(
        source_dir.join("script.py"),
        "print('cross implementation')\n",
    )
    .unwrap();

    let python_encrypt = python_cli()
        .current_dir(dir.path())
        .args(["encrypt", "--folder", source_dir.to_str().unwrap()])
        .output()
        .unwrap();
    assert!(
        python_encrypt.status.success(),
        "Python encrypt failed: {}",
        String::from_utf8_lossy(&python_encrypt.stderr)
    );
    let python_key = String::from_utf8(python_encrypt.stdout)
        .unwrap()
        .trim()
        .to_string();
    assert!(!python_key.is_empty());
    let python_encrypted = dir.path().join(format!("{python_key}.json"));

    let mut rust_json = Command::cargo_bin("pNoteMaker").unwrap();
    rust_json
        .current_dir(dir.path())
        .args(["decrypt", python_encrypted.to_str().unwrap()]);
    let rust_json_output =
        String::from_utf8(rust_json.assert().success().get_output().stdout.clone()).unwrap();
    assert!(rust_json_output.contains("\"name\": \"project files\""));
    assert!(rust_json_output.find("notes").unwrap() < rust_json_output.find("script").unwrap());

    let rust_output_dir = dir.path().join("rust-output");
    let mut rust_decrypt = Command::cargo_bin("pNoteMaker").unwrap();
    rust_decrypt.current_dir(dir.path()).args([
        "decrypt",
        python_encrypted.to_str().unwrap(),
        "--output",
        rust_output_dir.to_str().unwrap(),
    ]);
    rust_decrypt.assert().success();
    assert_eq!(
        fs::read_to_string(rust_output_dir.join("project files/01_notes.md")).unwrap(),
        "# Shared notes\n"
    );
    assert_eq!(
        fs::read_to_string(rust_output_dir.join("project files/02_script.py")).unwrap(),
        "print('cross implementation')\n"
    );

    let rust_input = dir.path().join("rust-input.md");
    fs::write(&rust_input, "Rust encrypted, Python decrypted\n").unwrap();
    let mut rust_encrypt = Command::cargo_bin("pNoteMaker").unwrap();
    rust_encrypt
        .current_dir(dir.path())
        .args(["encrypt", rust_input.to_str().unwrap()]);
    let rust_key = String::from_utf8(rust_encrypt.assert().success().get_output().stdout.clone())
        .unwrap()
        .trim()
        .to_string();
    let rust_encrypted = dir.path().join(format!("{rust_key}.json"));

    let python_decrypt = python_cli()
        .current_dir(dir.path())
        .args(["decrypt", rust_encrypted.to_str().unwrap()])
        .output()
        .unwrap();
    assert!(
        python_decrypt.status.success(),
        "Python decrypt failed: {}",
        String::from_utf8_lossy(&python_decrypt.stderr)
    );
    assert!(String::from_utf8_lossy(&python_decrypt.stdout)
        .contains("Rust encrypted, Python decrypted"));
}

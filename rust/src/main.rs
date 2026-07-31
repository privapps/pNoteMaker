use std::fs;
use std::path::PathBuf;

use anyhow::{anyhow, Context, Result};
use clap::{Parser, Subcommand};

use pnotemaker::combine::{combine_files_to_json, combine_folder_to_json};
use pnotemaker::crypto::{decrypt_paste_json_with_optional_key, encrypt_to_paste_json};
use pnotemaker::reconstruct::decrypt_to_files;

#[derive(Parser, Debug)]
#[command(
    name = "pNoteMaker",
    about = "Private notebook utility"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand, Debug)]
enum Commands {
    /// Combine files and encrypt offline
    Encrypt {
        #[arg(value_name = "FILES")]
        files: Vec<PathBuf>,
        #[arg(short = 'f', long = "folder")]
        folder: Option<PathBuf>,
        #[arg(short = 'p', long = "password", default_value = "")]
        password: String,
        #[arg(short = 't', long = "title", default_value = "")]
        title: String,
        #[arg(short = 'd', long = "description", default_value = "")]
        description: String,
        #[arg(short = 'n', long = "name")]
        names: Vec<String>,
        #[arg(short = 'k', long = "key", default_value = "")]
        key: String,
    },
    /// Decrypt file offline
    Decrypt {
        file: PathBuf,
        #[arg(short = 'k', long = "key", default_value = "")]
        key: String,
        #[arg(short = 'p', long = "password", default_value = "")]
        password: String,
        #[arg(short = 'o', long = "output")]
        output: Option<PathBuf>,
    },
}

fn main() {
    if let Err(err) = run() {
        eprintln!("error: {err:#}");
        std::process::exit(1);
    }
}

fn run() -> Result<()> {
    let cli = Cli::parse();
    match cli.command {
        Commands::Encrypt {
            files,
            folder,
            password,
            title,
            description,
            names,
            key,
        } => {
            let combined = if let Some(folder) = folder {
                if !files.is_empty() {
                    return Err(anyhow!("cannot specify both files and --folder"));
                }
                combine_folder_to_json(&folder, &title, &description)?
            } else {
                if files.is_empty() {
                    return Err(anyhow!("must specify either files or --folder"));
                }
                let file_strings: Vec<String> = files
                    .iter()
                    .map(|p| p.to_string_lossy().to_string())
                    .collect();
                let name_refs = if names.is_empty() {
                    None
                } else {
                    Some(names.as_slice())
                };
                combine_files_to_json(&file_strings, &title, &description, name_refs, None)?
            };

            let plaintext = serde_json::to_string(&combined)?;
            let (key_out, paste_json) = encrypt_to_paste_json(
                &plaintext,
                &password,
                if key.is_empty() { None } else { Some(&key) },
            )?;
            let output_path = format!("{key_out}.json");
            fs::write(&output_path, paste_json)?;
            println!("{key_out}");
            Ok(())
        }
        Commands::Decrypt {
            file,
            key,
            password,
            output,
        } => {
            let paste_json = fs::read_to_string(&file)
                .with_context(|| format!("failed to read {}", file.display()))?;
            let key_to_use = if key.is_empty() {
                file.file_stem()
                    .and_then(|s| s.to_str())
                    .ok_or_else(|| anyhow!("could not infer key from file name"))?
                    .to_string()
            } else {
                key
            };
            let plaintext =
                decrypt_paste_json_with_optional_key(&paste_json, Some(&key_to_use), &password)?;
            let parsed: serde_json::Value = serde_json::from_str(&plaintext)?;
            if let Some(output_dir) = output {
                let written = decrypt_to_files(&parsed, output_dir)?;
                let records = parsed
                    .as_array()
                    .and_then(|arr| arr.first())
                    .and_then(|v| v.as_array())
                    .cloned()
                    .unwrap_or_default();
                for (idx, path) in written.iter().enumerate() {
                    let rec = records.get(idx).and_then(|v| v.as_object());
                    let name = rec
                        .and_then(|o| o.get("name"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("");
                    let date = rec
                        .and_then(|o| o.get("date"))
                        .and_then(|v| v.as_str())
                        .unwrap_or("");
                    println!("{name}\t{date}\t{}", path.display());
                }
            } else {
                println!("{}", serde_json::to_string_pretty(&parsed)?);
            }
            Ok(())
        }
    }
}

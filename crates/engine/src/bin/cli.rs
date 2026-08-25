use std::path::PathBuf;

use clap::{Parser, Subcommand};
use kitchenpulse_engine::Engine;

#[derive(Parser)]
#[command(name = "kitchenpulse-engine", about = "KitchenPulse local ops engine")]
struct Cli {
    #[arg(long, default_value = "fixtures")]
    data: PathBuf,
    #[arg(long, default_value = ":memory:")]
    db: String,
    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    Process {
        #[arg(long)]
        transcript: String,
        #[arg(long, default_value = "cli")]
        source: String,
    },
    Replay {
        #[arg(long, default_value = "demo/memos.json")]
        memos: PathBuf,
    },
    Floor,
    Alerts,
}

fn main() {
    let cli = Cli::parse();
    let engine = Engine::open(&cli.data, &cli.db).expect("open engine");
    match cli.command {
        Commands::Process { transcript, source } => {
            let alert = engine.process_transcript(&transcript, &source).expect("process");
            println!("{}", serde_json::to_string_pretty(&alert).unwrap());
        }
        Commands::Replay { memos } => {
            let pairs: Vec<(String, String)> =
                serde_json::from_str(&std::fs::read_to_string(&memos).expect("read memos")).expect("memos json");
            for (expected, memo) in &pairs {
                let alert = engine.process_transcript(memo, "cli_replay").expect("process");
                if alert.type_ != *expected {
                    eprintln!("expected {expected}, got {} for {memo}", alert.type_);
                    std::process::exit(1);
                }
                println!("[{}] {} ({})", alert.type_, alert.title, alert.severity);
            }
            if let Some(last) = engine.list_alerts().unwrap().into_iter().next() {
                println!("\n{}", serde_json::to_string_pretty(&last).unwrap());
            }
        }
        Commands::Floor => {
            println!("{}", engine.floor_state_json().unwrap());
        }
        Commands::Alerts => {
            println!("{}", engine.list_alerts_json().unwrap());
        }
    }
}

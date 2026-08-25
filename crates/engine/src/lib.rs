use std::path::{Path, PathBuf};
use std::sync::Mutex;

use rusqlite::Connection;

use crate::store::Catalog;

pub mod classify;
pub mod model;
pub mod process;
pub mod store;

#[cfg(feature = "ffi")]
uniffi::setup_scaffolding!();

#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error("io: {0}")]
    Io(#[from] std::io::Error),
    #[error("json: {0}")]
    Json(#[from] serde_json::Error),
    #[error("db: {0}")]
    Db(#[from] rusqlite::Error),
    #[error("{0}")]
    Msg(String),
}

pub struct Engine {
    conn: Mutex<Connection>,
    catalog: Catalog,
}

impl Engine {
    pub fn open(data_dir: impl AsRef<Path>, db_path: &str) -> Result<Self, Error> {
        let data_dir = PathBuf::from(data_dir.as_ref());
        let catalog = Catalog::load(&data_dir)?;
        let conn = store::open_db(db_path)?;
        store::seed_if_empty(&conn, &data_dir, &catalog)?;
        Ok(Self {
            conn: Mutex::new(conn),
            catalog,
        })
    }

    pub fn process_transcript(&self, transcript: &str, source: &str) -> Result<model::Alert, Error> {
        let conn = self.conn.lock().expect("engine lock");
        process::process_transcript(&conn, &self.catalog, transcript, source)
    }

    pub fn apply_intent(
        &self,
        intent: model::ClassifiedIntent,
        transcript: &str,
        source: &str,
    ) -> Result<model::Alert, Error> {
        let conn = self.conn.lock().expect("engine lock");
        process::apply_intent(&conn, &self.catalog, intent, transcript, source)
    }

    pub fn apply_intent_json(&self, intent_json: &str, transcript: &str, source: &str) -> Result<model::Alert, Error> {
        let intent: model::ClassifiedIntent = serde_json::from_str(intent_json)?;
        self.apply_intent(intent, transcript, source)
    }

    pub fn list_alerts(&self) -> Result<Vec<model::Alert>, Error> {
        let conn = self.conn.lock().expect("engine lock");
        store::list_alerts(&conn)
    }

    pub fn resolve_alert(&self, id: &str, resolution: Option<&str>) -> Result<Option<model::Alert>, Error> {
        let conn = self.conn.lock().expect("engine lock");
        store::resolve_alert(&conn, id, resolution)
    }

    pub fn floor_state(&self) -> Result<model::FloorState, Error> {
        let conn = self.conn.lock().expect("engine lock");
        store::floor_state(&conn)
    }

    pub fn process_transcript_json(&self, transcript: &str, source: &str) -> Result<String, Error> {
        Ok(serde_json::to_string(&self.process_transcript(transcript, source)?)?)
    }

    pub fn floor_state_json(&self) -> Result<String, Error> {
        Ok(serde_json::to_string(&self.floor_state()?)?)
    }

    pub fn list_alerts_json(&self) -> Result<String, Error> {
        Ok(serde_json::to_string(&self.list_alerts()?)?)
    }
}

#[cfg(feature = "ffi")]
mod ffi {
    use std::sync::Arc;

    use super::Engine;

    #[derive(uniffi::Object)]
    pub struct KitchenPulseEngine {
        inner: Engine,
    }

    #[uniffi::export]
    impl KitchenPulseEngine {
        #[uniffi::constructor]
        pub fn new(data_dir: String, db_path: String) -> Arc<Self> {
            let inner = Engine::open(data_dir, &db_path).expect("failed to open engine");
            Arc::new(Self { inner })
        }

        pub fn process_transcript(&self, transcript: String, source: String) -> String {
            self.inner
                .process_transcript_json(&transcript, &source)
                .unwrap_or_else(|e| format!(r#"{{"error":"{e}"}}"#))
        }

        pub fn apply_intent(&self, intent_json: String, transcript: String, source: String) -> String {
            match self.inner.apply_intent_json(&intent_json, &transcript, &source) {
                Ok(alert) => serde_json::to_string(&alert).unwrap_or_else(|e| format!(r#"{{"error":"{e}"}}"#)),
                Err(e) => format!(r#"{{"error":"{e}"}}"#),
            }
        }

        pub fn list_alerts(&self) -> String {
            self.inner
                .list_alerts_json()
                .unwrap_or_else(|e| format!(r#"{{"error":"{e}"}}"#))
        }

        pub fn resolve_alert(&self, id: String, resolution: Option<String>) -> String {
            match self.inner.resolve_alert(&id, resolution.as_deref()) {
                Ok(Some(alert)) => serde_json::to_string(&alert).unwrap_or_else(|e| format!(r#"{{"error":"{e}"}}"#)),
                Ok(None) => "null".into(),
                Err(e) => format!(r#"{{"error":"{e}"}}"#),
            }
        }

        pub fn floor_state(&self) -> String {
            self.inner
                .floor_state_json()
                .unwrap_or_else(|e| format!(r#"{{"error":"{e}"}}"#))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::PACING_THRESHOLD_MINUTES;

    fn engine() -> Engine {
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../fixtures");
        Engine::open(root, ":memory:").expect("engine")
    }

    #[test]
    fn seats_anniversary_on_patio() {
        let e = engine();
        let alert = e
            .process_transcript(
                "Table for 4, no dietary restrictions, celebrating an anniversary.",
                "test",
            )
            .unwrap();
        assert_eq!(alert.type_, "seating");
        let assigned = &alert.details["assigned_table"];
        assert_eq!(assigned["table_id"], "T6");
        assert_eq!(assigned["section"], "patio");
    }

    #[test]
    fn pacing_flags_table_nine() {
        let e = engine();
        let alert = e
            .process_transcript("Table 9 has been waiting 25 minutes on their mains.", "test")
            .unwrap();
        assert_eq!(alert.type_, "course_timing");
        assert_eq!(alert.severity, "critical");
        assert_eq!(alert.details["pacing_alert"], true);
        assert!(PACING_THRESHOLD_MINUTES < 25.0);
    }

    #[test]
    fn shortage_86s_salmon_and_hides_from_suggestions() {
        let e = engine();
        let alert = e
            .process_transcript("We are completely out of salmon, none left in the walk-in.", "test")
            .unwrap();
        assert_eq!(alert.type_, "shortage");
        assert_eq!(alert.details["dishes_86d"], true);
        let floor = e.floor_state().unwrap();
        assert!(floor.unavailable_dish_ids.contains(&"d4".to_string()));
        let suggestion = e
            .process_transcript("Table 5 wants something light and gluten free.", "test")
            .unwrap();
        let matches = suggestion.details["matches"].as_array().unwrap();
        assert!(matches.iter().all(|m| m["id"] != "d4"));
    }

    #[test]
    fn replay_demo_memo_types() {
        let e = engine();
        let memos = [
            ("seating", "Table for 4, no dietary restrictions, celebrating an anniversary."),
            ("dish_suggestion", "Table 5 wants something light and gluten free."),
            ("course_timing", "Table 9 has been waiting 25 minutes on their mains."),
            ("course_timing", "Table 9 mains just came out."),
            ("shortage", "We are completely out of salmon, none left in the walk-in."),
            ("dish_suggestion", "What should we recommend at table 5 for dessert, something rich?"),
        ];
        for (expected, memo) in memos {
            let alert = e.process_transcript(memo, "test").unwrap();
            assert_eq!(alert.type_, expected, "memo {memo}");
        }
    }
}

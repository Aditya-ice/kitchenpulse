use std::path::Path;

use chrono::{Duration, Utc};
use rusqlite::{params, Connection, OptionalExtension};
use serde_json::Value;

use crate::model::{
    Dish, FloorState, Guest, TableSeed, TableState, PACING_THRESHOLD_MINUTES,
};

pub struct Catalog {
    pub dishes: Vec<Dish>,
    pub guests: Vec<Guest>,
    pub ingredients: Vec<String>,
}

impl Catalog {
    pub fn load(data_dir: &Path) -> Result<Self, crate::Error> {
        let dishes: Vec<Dish> = serde_json::from_str(&std::fs::read_to_string(data_dir.join("menu.json"))?)?;
        let guests: Vec<Guest> = serde_json::from_str(&std::fs::read_to_string(data_dir.join("guests.json"))?)?;
        let mut ingredients: Vec<String> = dishes
            .iter()
            .flat_map(|d| d.ingredients.iter().cloned())
            .collect();
        ingredients.sort();
        ingredients.dedup();
        ingredients.sort_by_key(|a| std::cmp::Reverse(a.len()));
        Ok(Self {
            dishes,
            guests,
            ingredients,
        })
    }

    pub fn guest_by_id(&self, id: &str) -> Option<&Guest> {
        self.guests.iter().find(|g| g.reservation_id == id)
    }

    pub fn dish_by_id(&self, id: &str) -> Option<&Dish> {
        self.dishes.iter().find(|d| d.id == id)
    }
}

pub fn open_db(path: &str) -> Result<Connection, crate::Error> {
    let conn = if path == ":memory:" {
        Connection::open_in_memory()?
    } else {
        if let Some(parent) = Path::new(path).parent() {
            if !parent.as_os_str().is_empty() {
                std::fs::create_dir_all(parent)?;
            }
        }
        Connection::open(path)?
    };
    conn.execute_batch(
        "
        CREATE TABLE IF NOT EXISTS tables (
            table_id TEXT PRIMARY KEY,
            section TEXT NOT NULL,
            capacity INTEGER NOT NULL,
            status TEXT NOT NULL,
            reservation_id TEXT,
            guest_name TEXT,
            party_size INTEGER,
            occasion TEXT,
            dietary_json TEXT NOT NULL DEFAULT '[]',
            current_course TEXT,
            course_started_at TEXT
        );
        CREATE TABLE IF NOT EXISTS unavailable_dishes (
            dish_id TEXT PRIMARY KEY
        );
        CREATE TABLE IF NOT EXISTS alerts (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL,
            payload TEXT NOT NULL
        );
        ",
    )?;
    Ok(conn)
}

pub fn seed_if_empty(conn: &Connection, data_dir: &Path, catalog: &Catalog) -> Result<(), crate::Error> {
    let count: i64 = conn.query_row("SELECT COUNT(*) FROM tables", [], |r| r.get(0))?;
    if count > 0 {
        return Ok(());
    }
    let seeds: Vec<TableSeed> = serde_json::from_str(&std::fs::read_to_string(data_dir.join("tables.json"))?)?;
    let now = Utc::now();
    let mut stmt = conn.prepare(
        "INSERT INTO tables (table_id, section, capacity, status, reservation_id, guest_name, party_size, occasion, dietary_json, current_course, course_started_at)
         VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11)",
    )?;
    for seed in seeds {
        let mut guest_name = None;
        let mut party_size = None;
        let mut current_course = None;
        let mut started = None;
        if seed.status == "occupied" {
            if let Some(rid) = &seed.reservation_id {
                if let Some(g) = catalog.guest_by_id(rid) {
                    guest_name = Some(g.guest_name.clone());
                    party_size = Some(g.party_size);
                }
            }
            if seed.table_id == "T9" {
                current_course = Some("main".to_string());
                started = Some((now - Duration::minutes(28)).to_rfc3339());
            } else {
                current_course = Some("appetizer".to_string());
                started = Some((now - Duration::minutes(3)).to_rfc3339());
            }
        }
        stmt.execute(params![
            seed.table_id,
            seed.section,
            seed.capacity,
            seed.status,
            seed.reservation_id,
            guest_name,
            party_size,
            None::<String>,
            "[]",
            current_course,
            started,
        ])?;
    }
    Ok(())
}

fn parse_dietary(raw: String) -> Vec<String> {
    serde_json::from_str(&raw).unwrap_or_default()
}

fn elapsed_from(started: &Option<String>) -> Option<f64> {
    let Some(s) = started else { return None };
    let ts = chrono::DateTime::parse_from_rfc3339(s).ok()?;
    Some((Utc::now() - ts.with_timezone(&Utc)).num_milliseconds() as f64 / 60_000.0)
}

pub fn load_table(conn: &Connection, table_id: &str) -> Result<Option<TableState>, crate::Error> {
    let row = conn
        .query_row(
            "SELECT table_id, section, capacity, status, reservation_id, guest_name, party_size, occasion, dietary_json, current_course, course_started_at
             FROM tables WHERE table_id = ?1",
            [table_id],
            |r| {
                Ok((
                    r.get::<_, String>(0)?,
                    r.get::<_, String>(1)?,
                    r.get::<_, i64>(2)?,
                    r.get::<_, String>(3)?,
                    r.get::<_, Option<String>>(4)?,
                    r.get::<_, Option<String>>(5)?,
                    r.get::<_, Option<i64>>(6)?,
                    r.get::<_, Option<String>>(7)?,
                    r.get::<_, String>(8)?,
                    r.get::<_, Option<String>>(9)?,
                    r.get::<_, Option<String>>(10)?,
                ))
            },
        )
        .optional()?;
    Ok(row.map(row_to_table))
}

fn row_to_table(
    row: (
        String,
        String,
        i64,
        String,
        Option<String>,
        Option<String>,
        Option<i64>,
        Option<String>,
        String,
        Option<String>,
        Option<String>,
    ),
) -> TableState {
    let (table_id, section, capacity, status, reservation_id, guest_name, party_size, occasion, dietary_json, current_course, course_started_at) = row;
    let elapsed = elapsed_from(&course_started_at);
    TableState {
        table_id,
        section,
        capacity,
        status,
        reservation_id,
        guest_name,
        party_size,
        occasion,
        dietary: parse_dietary(dietary_json),
        current_course,
        course_started_at,
        elapsed_minutes: elapsed.map(|m| (m * 10.0).round() / 10.0),
        pacing_alert: elapsed.map(|m| m > PACING_THRESHOLD_MINUTES).unwrap_or(false),
    }
}

pub fn all_tables(conn: &Connection) -> Result<Vec<TableState>, crate::Error> {
    let mut stmt = conn.prepare(
        "SELECT table_id, section, capacity, status, reservation_id, guest_name, party_size, occasion, dietary_json, current_course, course_started_at FROM tables ORDER BY table_id",
    )?;
    let rows = stmt.query_map([], |r| {
        Ok((
            r.get::<_, String>(0)?,
            r.get::<_, String>(1)?,
            r.get::<_, i64>(2)?,
            r.get::<_, String>(3)?,
            r.get::<_, Option<String>>(4)?,
            r.get::<_, Option<String>>(5)?,
            r.get::<_, Option<i64>>(6)?,
            r.get::<_, Option<String>>(7)?,
            r.get::<_, String>(8)?,
            r.get::<_, Option<String>>(9)?,
            r.get::<_, Option<String>>(10)?,
        ))
    })?;
    Ok(rows.filter_map(|r| r.ok()).map(row_to_table).collect())
}

pub fn open_tables(conn: &Connection, min_capacity: i64) -> Result<Vec<TableState>, crate::Error> {
    Ok(all_tables(conn)?
        .into_iter()
        .filter(|t| t.status == "open" && t.capacity >= min_capacity)
        .collect())
}

pub fn seat_party(
    conn: &Connection,
    table_id: &str,
    guest_name: &str,
    party_size: i64,
    occasion: Option<&str>,
    dietary: &[String],
) -> Result<Option<TableState>, crate::Error> {
    let n = conn.execute(
        "UPDATE tables SET status='occupied', guest_name=?1, party_size=?2, occasion=?3, dietary_json=?4, current_course='appetizer', course_started_at=?5
         WHERE table_id=?6",
        params![
            guest_name,
            party_size,
            occasion,
            serde_json::to_string(dietary).unwrap_or_else(|_| "[]".into()),
            Utc::now().to_rfc3339(),
            table_id
        ],
    )?;
    if n == 0 {
        return Ok(None);
    }
    load_table(conn, table_id)
}

pub fn mark_course_served(conn: &Connection, table_id: &str, served_course: &str) -> Result<Option<TableState>, crate::Error> {
    let next = crate::model::next_course(served_course);
    let n = conn.execute(
        "UPDATE tables SET current_course=?1, course_started_at=?2 WHERE table_id=?3",
        params![next, Utc::now().to_rfc3339(), table_id],
    )?;
    if n == 0 {
        return Ok(None);
    }
    load_table(conn, table_id)
}

pub fn mark_unavailable(conn: &Connection, dish_id: &str) -> Result<(), crate::Error> {
    conn.execute("INSERT OR IGNORE INTO unavailable_dishes (dish_id) VALUES (?1)", [dish_id])?;
    Ok(())
}

pub fn unavailable_ids(conn: &Connection) -> Result<Vec<String>, crate::Error> {
    let mut stmt = conn.prepare("SELECT dish_id FROM unavailable_dishes ORDER BY dish_id")?;
    let rows = stmt.query_map([], |r| r.get(0))?;
    Ok(rows.filter_map(|r| r.ok()).collect())
}

pub fn floor_state(conn: &Connection) -> Result<FloorState, crate::Error> {
    Ok(FloorState {
        tables: all_tables(conn)?,
        unavailable_dish_ids: unavailable_ids(conn)?,
        pacing_threshold_minutes: PACING_THRESHOLD_MINUTES,
    })
}

pub fn save_alert(conn: &Connection, alert: &crate::model::Alert) -> Result<(), crate::Error> {
    conn.execute(
        "INSERT OR REPLACE INTO alerts (id, created_at, status, payload) VALUES (?1, ?2, ?3, ?4)",
        params![alert.id, alert.created_at, alert.status, serde_json::to_string(alert)?],
    )?;
    Ok(())
}

pub fn list_alerts(conn: &Connection) -> Result<Vec<crate::model::Alert>, crate::Error> {
    let mut stmt = conn.prepare("SELECT payload FROM alerts ORDER BY created_at DESC")?;
    let rows = stmt.query_map([], |r| r.get::<_, String>(0))?;
    Ok(rows
        .filter_map(|r| r.ok())
        .filter_map(|s| serde_json::from_str(&s).ok())
        .collect())
}

pub fn resolve_alert(conn: &Connection, id: &str, resolution: Option<&str>) -> Result<Option<crate::model::Alert>, crate::Error> {
    let payload: Option<String> = conn
        .query_row("SELECT payload FROM alerts WHERE id = ?1", [id], |r| r.get(0))
        .optional()?;
    let Some(payload) = payload else {
        return Ok(None);
    };
    let mut alert: crate::model::Alert = serde_json::from_str(&payload)?;
    alert.status = "resolved".into();
    alert.resolution = resolution.map(|s| s.to_string());
    conn.execute(
        "UPDATE alerts SET status=?1, payload=?2 WHERE id=?3",
        params!["resolved", serde_json::to_string(&alert)?, id],
    )?;
    Ok(Some(alert))
}

pub fn find_best_table(candidates: &mut [TableState], party_size: i64, occasion: Option<&str>) -> Option<TableState> {
    if candidates.is_empty() {
        return None;
    }
    let celebratory = matches!(occasion, Some("anniversary" | "birthday" | "celebration"));
    candidates.sort_by_key(|t| {
        let waste = t.capacity - party_size;
        let bonus: i64 = if celebratory && (t.section == "patio" || t.section == "private") {
            -1
        } else {
            0
        };
        (waste, bonus)
    });
    candidates.first().cloned()
}

pub fn json_value<T: serde::Serialize>(v: &T) -> Value {
    serde_json::to_value(v).unwrap_or(Value::Null)
}

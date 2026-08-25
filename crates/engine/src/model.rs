use serde::{Deserialize, Serialize};
use serde_json::Value;

pub const PACING_THRESHOLD_MINUTES: f64 = 20.0;
pub const PORTION_ESCALATION_THRESHOLD: i64 = 6;

pub const COURSE_ORDER: [&str; 3] = ["appetizer", "main", "dessert"];

pub fn next_course(served: &str) -> Option<String> {
    match served {
        "appetizer" => Some("main".into()),
        "main" => Some("dessert".into()),
        "dessert" => None,
        other => Some(other.to_string()),
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Dish {
    pub id: String,
    pub name: String,
    pub course: String,
    pub tags: Vec<String>,
    pub avg_prep_minutes: i64,
    pub ingredients: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Guest {
    pub reservation_id: String,
    pub guest_name: String,
    pub room: Option<String>,
    pub party_size: i64,
    pub table: String,
    pub time: String,
    pub vip: bool,
    pub pre_ordered_dishes: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TableSeed {
    pub table_id: String,
    pub section: String,
    pub capacity: i64,
    pub status: String,
    #[serde(default)]
    pub reservation_id: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TableState {
    pub table_id: String,
    pub section: String,
    pub capacity: i64,
    pub status: String,
    pub reservation_id: Option<String>,
    pub guest_name: Option<String>,
    pub party_size: Option<i64>,
    pub occasion: Option<String>,
    pub dietary: Vec<String>,
    pub current_course: Option<String>,
    pub course_started_at: Option<String>,
    pub elapsed_minutes: Option<f64>,
    pub pacing_alert: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FloorState {
    pub tables: Vec<TableState>,
    pub unavailable_dish_ids: Vec<String>,
    pub pacing_threshold_minutes: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "snake_case")]
pub enum IntentKind {
    Seating,
    DishSuggestion,
    CourseTiming,
    Shortage,
    AllergenFlag,
    TicketNote,
    Unclassified,
}

impl IntentKind {
    pub fn as_str(&self) -> &'static str {
        match self {
            IntentKind::Seating => "seating",
            IntentKind::DishSuggestion => "dish_suggestion",
            IntentKind::CourseTiming => "course_timing",
            IntentKind::Shortage => "shortage",
            IntentKind::AllergenFlag => "allergen_flag",
            IntentKind::TicketNote => "ticket_note",
            IntentKind::Unclassified => "unclassified",
        }
    }

    pub fn parse(s: &str) -> Self {
        match s {
            "seating" => IntentKind::Seating,
            "dish_suggestion" => IntentKind::DishSuggestion,
            "course_timing" => IntentKind::CourseTiming,
            "shortage" => IntentKind::Shortage,
            "allergen_flag" => IntentKind::AllergenFlag,
            "ticket_note" => IntentKind::TicketNote,
            _ => IntentKind::Unclassified,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct ClassifiedIntent {
    pub intent: String,
    #[serde(default)]
    pub ingredient: Option<String>,
    #[serde(default)]
    pub severity: Option<String>,
    #[serde(default)]
    pub table_id: Option<String>,
    #[serde(default)]
    pub party_size: Option<i64>,
    #[serde(default)]
    pub occasion: Option<String>,
    #[serde(default)]
    pub dietary: Vec<String>,
    #[serde(default)]
    pub mood_tags: Vec<String>,
    #[serde(default)]
    pub course: Option<String>,
    #[serde(default)]
    pub wait_minutes: Option<f64>,
    #[serde(default)]
    pub just_served: bool,
    #[serde(default)]
    pub note: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Suggestion {
    pub label: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub detail: Option<String>,
    pub source: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NearbyOptions {
    pub options: Vec<Value>,
    pub source: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Alert {
    pub id: String,
    pub created_at: String,
    pub status: String,
    #[serde(rename = "type")]
    pub type_: String,
    pub title: String,
    pub severity: String,
    pub transcript: String,
    pub transcript_source: String,
    pub details: Value,
    pub suggestions: Vec<Suggestion>,
    pub nearby_options: Option<NearbyOptions>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub resolution: Option<String>,
}

pub fn static_nearby() -> NearbyOptions {
    NearbyOptions {
        source: "static_fallback".into(),
        note: None,
        options: vec![
            serde_json::json!({
                "name": "The Marlowe Rooftop Bar (in-hotel)",
                "distance": "same building",
                "note": "Can seat overflow guests for drinks + a light bites menu while the kitchen catches up."
            }),
            serde_json::json!({
                "name": "Fig & Salt Bistro",
                "distance": "0.2 mi",
                "note": "Partner venue, similar price point, can take walk-ins."
            }),
            serde_json::json!({
                "name": "Riverside Grill",
                "distance": "0.4 mi",
                "note": "Good fallback for larger groups (8+)."
            }),
        ],
    }
}

pub fn local_substitute(ingredient: &str) -> Suggestion {
    let options: &[&str] = match ingredient.to_lowercase().as_str() {
        "carrot" => &["parsnip", "sweet potato", "butternut squash"],
        "salmon" => &["arctic char", "trout"],
        "beef" => &["lamb shoulder", "bison"],
        "duck breast" => &["chicken thigh (skin-on)", "pork tenderloin"],
        _ => &["chef's discretion — no local match on file"],
    };
    Suggestion {
        label: format!("Try: {}.", options.join(", ")),
        detail: None,
        source: "local_fallback".into(),
    }
}

pub fn local_pairing(dish_name: &str) -> Suggestion {
    Suggestion {
        label: dish_name.to_string(),
        detail: Some(format!(
            "Pair {dish_name} with a crisp house white or the seasonal mocktail — confirm dietary needs before suggesting dessert wine."
        )),
        source: "local_fallback".into(),
    }
}

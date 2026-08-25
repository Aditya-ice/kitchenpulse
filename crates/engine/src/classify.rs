use regex::Regex;

use crate::model::{ClassifiedIntent, IntentKind};

const CRITICAL_PHRASES: &[&str] = &[
    "out of",
    "86",
    "ran out",
    "completely out",
    "none left",
    "zero left",
];
const WARNING_PHRASES: &[&str] = &[
    "running low",
    "almost out",
    "low on",
    "getting low",
    "down to",
];
const JUST_SERVED: &[&str] = &["just got", "just came out", "just served", "ready for"];
const TIMING_ONLY: &[&str] = &["waiting", "still waiting", "how long"];
const SUGGESTION_KEYWORDS: &[&str] = &[
    "recommend",
    "suggest",
    "wants something",
    "want something",
    "pairing",
    "what goes well",
    "what pairs",
    "gluten free",
    "vegetarian",
    "vegan",
    "pescatarian",
];
const CELEBRATION_WORDS: &[&str] = &["anniversary", "birthday", "celebration", "celebrating"];

pub fn extract_ingredient(text: &str, ingredients: &[String]) -> Option<String> {
    for ing in ingredients {
        let pattern = format!(r"\b{}(?:es|s)?\b", regex::escape(ing));
        if let Ok(re) = Regex::new(&pattern) {
            if re.is_match(text) {
                return Some(ing.clone());
            }
        }
    }
    None
}

pub fn shortage_severity(text: &str) -> &'static str {
    if CRITICAL_PHRASES.iter().any(|p| text.contains(p)) {
        "critical"
    } else if WARNING_PHRASES.iter().any(|p| text.contains(p)) {
        "warning"
    } else {
        "info"
    }
}

pub fn parse_table_ref(text: &str) -> Option<String> {
    let re = Regex::new(r"table\s*#?\s*(\d+)").ok()?;
    re.captures(text)
        .map(|c| format!("T{}", &c[1]))
}

pub fn parse_party_size(text: &str) -> Option<i64> {
    let re = Regex::new(r"(?:table for|party of|group of)\s*(\d+)").ok()?;
    re.captures(text)
        .and_then(|c| c[1].parse().ok())
}

pub fn parse_wait_minutes(text: &str) -> Option<f64> {
    let re = Regex::new(r"(\d+)\s*(?:minutes|mins|min)\b").ok()?;
    re.captures(text).and_then(|c| c[1].parse().ok())
}

pub fn parse_occasion(text: &str) -> Option<String> {
    for word in CELEBRATION_WORDS {
        if text.contains(word) {
            return Some(if *word == "anniversary" {
                "anniversary".into()
            } else if *word == "birthday" {
                "birthday".into()
            } else {
                "celebration".into()
            });
        }
    }
    None
}

pub fn parse_tags(text: &str) -> Vec<String> {
    let mut tags = Vec::new();
    let pairs = [
        ("gluten free", "gluten_free"),
        ("gluten-free", "gluten_free"),
        ("vegetarian", "vegetarian"),
        ("veggie", "vegetarian"),
        ("vegan", "vegan"),
        ("pescatarian", "pescatarian"),
        ("something light", "light"),
        ("light", "light"),
        ("rich", "rich"),
        ("decadent", "rich"),
        ("indulgent", "rich"),
    ];
    for (phrase, tag) in pairs {
        if text.contains(phrase) && !tags.contains(&tag.to_string()) {
            tags.push(tag.to_string());
        }
    }
    tags
}

pub fn parse_course(text: &str) -> Option<String> {
    if text.contains("dessert") {
        Some("dessert".into())
    } else if text.contains("appetizer") || text.contains("starter") {
        Some("appetizer".into())
    } else if text.contains("main") || text.contains("entree") || text.contains("entrée") {
        Some("main".into())
    } else {
        None
    }
}

pub fn classify(text: &str, ingredients: &[String]) -> ClassifiedIntent {
    let ingredient = extract_ingredient(text, ingredients);
    let severity = shortage_severity(text).to_string();
    if ingredient.is_some() && (severity == "critical" || severity == "warning") {
        return ClassifiedIntent {
            intent: IntentKind::Shortage.as_str().into(),
            ingredient,
            severity: Some(severity),
            ..Default::default()
        };
    }

    if let Some(party_size) = parse_party_size(text) {
        let tags = parse_tags(text);
        let dietary: Vec<String> = tags
            .iter()
            .filter(|t| ["vegetarian", "vegan", "gluten_free", "pescatarian"].contains(&t.as_str()))
            .cloned()
            .collect();
        return ClassifiedIntent {
            intent: IntentKind::Seating.as_str().into(),
            party_size: Some(party_size),
            occasion: parse_occasion(text),
            dietary,
            ..Default::default()
        };
    }

    let table_ref = parse_table_ref(text);
    let is_timing = JUST_SERVED.iter().any(|k| text.contains(k))
        || TIMING_ONLY.iter().any(|k| text.contains(k))
        || parse_wait_minutes(text).is_some();
    if table_ref.is_some() && is_timing {
        return ClassifiedIntent {
            intent: IntentKind::CourseTiming.as_str().into(),
            table_id: table_ref,
            wait_minutes: parse_wait_minutes(text),
            just_served: JUST_SERVED.iter().any(|k| text.contains(k)),
            ..Default::default()
        };
    }

    if SUGGESTION_KEYWORDS.iter().any(|k| text.contains(k)) {
        let tags = parse_tags(text);
        let dietary: Vec<String> = tags
            .iter()
            .filter(|t| ["vegetarian", "vegan", "gluten_free", "pescatarian"].contains(&t.as_str()))
            .cloned()
            .collect();
        let mood_tags: Vec<String> = tags
            .iter()
            .filter(|t| ["light", "rich"].contains(&t.as_str()))
            .cloned()
            .collect();
        return ClassifiedIntent {
            intent: IntentKind::DishSuggestion.as_str().into(),
            table_id: table_ref,
            dietary,
            mood_tags,
            course: parse_course(text),
            ..Default::default()
        };
    }

    if table_ref.is_some() && (text.contains("allergic") || text.contains("allergy") || text.contains("allergen")) {
        return ClassifiedIntent {
            intent: IntentKind::AllergenFlag.as_str().into(),
            table_id: table_ref,
            note: Some(text.to_string()),
            ..Default::default()
        };
    }

    if table_ref.is_some() && (text.contains("ticket note") || text.contains("note for table") || text.contains("add a note")) {
        return ClassifiedIntent {
            intent: IntentKind::TicketNote.as_str().into(),
            table_id: table_ref,
            note: Some(text.to_string()),
            ..Default::default()
        };
    }

    ClassifiedIntent {
        intent: IntentKind::Unclassified.as_str().into(),
        ..Default::default()
    }
}

use chrono::Utc;
use rusqlite::Connection;
use serde_json::json;
use uuid::Uuid;

use crate::classify::classify;
use crate::model::{
    Alert, ClassifiedIntent, IntentKind, Suggestion, local_pairing, local_substitute, static_nearby,
    PORTION_ESCALATION_THRESHOLD,
};
use crate::store::{self, Catalog};

fn new_alert(type_: &str, transcript: &str, source: &str, severity: &str, title: &str) -> Alert {
    Alert {
        id: Uuid::new_v4().to_string()[..8].to_string(),
        created_at: Utc::now().to_rfc3339(),
        status: "open".into(),
        type_: type_.into(),
        title: title.into(),
        severity: severity.into(),
        transcript: transcript.into(),
        transcript_source: source.into(),
        details: json!({}),
        suggestions: vec![],
        nearby_options: None,
        resolution: None,
    }
}

fn dietary_set() -> [&'static str; 4] {
    ["vegetarian", "vegan", "gluten_free", "pescatarian"]
}

pub fn suggest_dishes(
    catalog: &Catalog,
    unavailable: &[String],
    dietary: &[String],
    mood: &[String],
    course: Option<&str>,
    limit: usize,
) -> Vec<crate::model::Dish> {
    let wanted: std::collections::HashSet<&str> = dietary
        .iter()
        .chain(mood.iter())
        .map(|s| s.as_str())
        .collect();
    let mut candidates: Vec<_> = catalog
        .dishes
        .iter()
        .filter(|d| !unavailable.contains(&d.id))
        .cloned()
        .collect();
    if let Some(course) = course {
        candidates.retain(|d| d.course == course);
    }
    if !wanted.is_empty() {
        let strict: Vec<_> = candidates
            .iter()
            .filter(|d| wanted.iter().all(|t| d.tags.iter().any(|x| x == t)))
            .cloned()
            .collect();
        if !strict.is_empty() {
            candidates = strict;
        } else {
            candidates.retain(|d| wanted.iter().any(|t| d.tags.iter().any(|x| x == t)));
        }
    }
    candidates.truncate(limit);
    candidates
}

fn merge_from_transcript(intent: &mut ClassifiedIntent, transcript: &str, ingredients: &[String]) {
    let parsed = classify(&transcript.to_lowercase(), ingredients);
    if intent.ingredient.is_none() {
        intent.ingredient = parsed.ingredient;
    }
    if intent.severity.is_none() {
        intent.severity = parsed.severity;
    }
    if intent.table_id.is_none() {
        intent.table_id = parsed.table_id;
    }
    if intent.party_size.is_none() {
        intent.party_size = parsed.party_size;
    }
    if intent.occasion.is_none() {
        intent.occasion = parsed.occasion;
    }
    if intent.dietary.is_empty() {
        intent.dietary = parsed.dietary;
    }
    if intent.mood_tags.is_empty() {
        intent.mood_tags = parsed.mood_tags;
    }
    if intent.course.is_none() {
        intent.course = parsed.course;
    }
    if intent.wait_minutes.is_none() {
        intent.wait_minutes = parsed.wait_minutes;
    }
    if !intent.just_served {
        intent.just_served = parsed.just_served;
    }
}

pub fn apply_intent(
    conn: &Connection,
    catalog: &Catalog,
    mut intent: ClassifiedIntent,
    transcript: &str,
    source: &str,
) -> Result<Alert, crate::Error> {
    merge_from_transcript(&mut intent, transcript, &catalog.ingredients);
    let kind = IntentKind::parse(&intent.intent);
    let alert = match kind {
        IntentKind::Shortage => build_shortage(conn, catalog, &intent, transcript, source)?,
        IntentKind::Seating => build_seating(conn, catalog, &intent, transcript, source)?,
        IntentKind::CourseTiming => build_timing(conn, &intent, transcript, source)?,
        IntentKind::DishSuggestion => build_suggestion(conn, catalog, &intent, transcript, source)?,
        IntentKind::AllergenFlag => build_allergen(&intent, transcript, source),
        IntentKind::TicketNote => build_ticket(&intent, transcript, source),
        IntentKind::Unclassified => {
            let mut card = new_alert("unclassified", transcript, source, "info", "Couldn't classify this memo");
            card.details = json!({"note": "No shortage/seating/pacing/dish-suggestion signal recognized in this transcript."});
            card
        }
    };
    store::save_alert(conn, &alert)?;
    Ok(alert)
}

pub fn process_transcript(
    conn: &Connection,
    catalog: &Catalog,
    transcript: &str,
    source: &str,
) -> Result<Alert, crate::Error> {
    let intent = classify(&transcript.to_lowercase(), &catalog.ingredients);
    apply_intent(conn, catalog, intent, transcript, source)
}

fn build_shortage(
    conn: &Connection,
    catalog: &Catalog,
    intent: &ClassifiedIntent,
    transcript: &str,
    source: &str,
) -> Result<Alert, crate::Error> {
    let ingredient = intent.ingredient.clone();
    let severity = intent
        .severity
        .clone()
        .unwrap_or_else(|| "info".into());
    let affected_dishes: Vec<_> = catalog
        .dishes
        .iter()
        .filter(|d| ingredient.as_ref().map(|ing| d.ingredients.iter().any(|i| i == ing)).unwrap_or(false))
        .cloned()
        .collect();
    let affected_ids: std::collections::HashSet<_> = affected_dishes.iter().map(|d| d.id.clone()).collect();
    let mut affected_guests = Vec::new();
    for guest in &catalog.guests {
        let portions = guest
            .pre_ordered_dishes
            .iter()
            .filter(|d| affected_ids.contains(*d))
            .count() as i64;
        if portions > 0 {
            affected_guests.push(json!({
                "reservation_id": guest.reservation_id,
                "guest_name": guest.guest_name,
                "table": guest.table,
                "room": guest.room,
                "vip": guest.vip,
                "affected_portions": portions
            }));
        }
    }
    if severity == "critical" {
        for d in &affected_dishes {
            store::mark_unavailable(conn, &d.id)?;
        }
    }
    let total_portions: i64 = affected_guests
        .iter()
        .map(|g| g.get("affected_portions").and_then(|v| v.as_i64()).unwrap_or(0))
        .sum();
    let vip = affected_guests.iter().any(|g| g.get("vip").and_then(|v| v.as_bool()).unwrap_or(false));
    let escalated = severity == "critical" || total_portions >= PORTION_ESCALATION_THRESHOLD || vip;

    let title = format!("Shortage: {}", ingredient.as_deref().unwrap_or("unrecognized item"));
    let mut card = new_alert("shortage", transcript, source, &severity, &title);
    card.details = json!({
        "ingredient": ingredient,
        "affected_dishes": affected_dishes.iter().map(|d| json!({"id": d.id, "name": d.name})).collect::<Vec<_>>(),
        "affected_guests": affected_guests,
        "dishes_86d": severity == "critical",
    });
    if let (Some(ing), Some(dish)) = (ingredient.as_ref(), affected_dishes.first()) {
        let mut sub = local_substitute(ing);
        sub.label = if sub.label.starts_with("Try:") {
            sub.label.clone()
        } else {
            sub.label
        };
        let _ = dish;
        card.suggestions.push(sub);
    }
    if escalated {
        card.nearby_options = Some(static_nearby());
    }
    Ok(card)
}

fn build_seating(
    conn: &Connection,
    catalog: &Catalog,
    intent: &ClassifiedIntent,
    transcript: &str,
    source: &str,
) -> Result<Alert, crate::Error> {
    let party_size = intent.party_size.unwrap_or(2);
    let occasion = intent.occasion.clone();
    let dietary: Vec<String> = intent
        .dietary
        .iter()
        .filter(|t| dietary_set().contains(&t.as_str()))
        .cloned()
        .collect();
    let mut candidates = store::open_tables(conn, party_size)?;
    let table = store::find_best_table(&mut candidates, party_size, occasion.as_deref());
    let severity = if table.is_some() { "info" } else { "critical" };
    let title = match &occasion {
        Some(o) => format!("Seat party of {party_size} — {o}"),
        None => format!("Seat party of {party_size}"),
    };
    let mut card = new_alert("seating", transcript, source, severity, &title);
    card.details = json!({
        "party_size": party_size,
        "occasion": occasion,
        "dietary": dietary,
        "assigned_table": serde_json::Value::Null
    });
    if let Some(t) = table {
        store::seat_party(conn, &t.table_id, "Walk-in", party_size, occasion.as_deref(), &dietary)?;
        card.details["assigned_table"] = json!({
            "table_id": t.table_id,
            "section": t.section,
            "capacity": t.capacity
        });
        if occasion.is_some() {
            let unavailable = store::unavailable_ids(conn)?;
            let celebratory = suggest_dishes(catalog, &unavailable, &[], &["rich".into()], Some("dessert"), 1);
            if let Some(dish) = celebratory.first() {
                let pairing = local_pairing(&dish.name);
                card.suggestions.push(Suggestion {
                    label: format!(
                        "For the {}, consider comping or highlighting: {}",
                        occasion.as_deref().unwrap_or("celebration"),
                        dish.name
                    ),
                    detail: pairing.detail,
                    source: pairing.source,
                });
            }
        }
    } else {
        card.nearby_options = Some(static_nearby());
    }
    Ok(card)
}

fn build_timing(
    conn: &Connection,
    intent: &ClassifiedIntent,
    transcript: &str,
    source: &str,
) -> Result<Alert, crate::Error> {
    let Some(table_ref) = intent.table_id.clone() else {
        let mut card = new_alert("course_timing", transcript, source, "info", "Couldn't identify a seated table");
        card.details = json!({"table_id": serde_json::Value::Null});
        return Ok(card);
    };
    let Some(table) = store::load_table(conn, &table_ref)? else {
        let mut card = new_alert("course_timing", transcript, source, "info", "Couldn't identify a seated table");
        card.details = json!({"table_id": table_ref});
        return Ok(card);
    };

    if intent.just_served {
        let served = table.current_course.clone().unwrap_or_else(|| "appetizer".into());
        let updated = store::mark_course_served(conn, &table_ref, &served)?.unwrap_or(table);
        let mut card = new_alert(
            "course_timing",
            transcript,
            source,
            "info",
            &format!("Table {table_ref}: {served} served, timer reset"),
        );
        card.details = json!({
            "table_id": table_ref,
            "guest_name": updated.guest_name,
            "current_course": updated.current_course,
            "elapsed_minutes": 0,
            "pacing_alert": false
        });
        return Ok(card);
    }

    let elapsed = intent.wait_minutes.or(table.elapsed_minutes);
    let elapsed_source = if intent.wait_minutes.is_some() {
        "reported_by_staff"
    } else {
        "system_tracked"
    };
    let pacing_alert = elapsed.map(|m| m > crate::model::PACING_THRESHOLD_MINUTES).unwrap_or(false);
    let severity = if pacing_alert { "critical" } else { "info" };
    let mut card = new_alert(
        "course_timing",
        transcript,
        source,
        severity,
        &format!("Table {table_ref} pacing check"),
    );
    card.details = json!({
        "table_id": table_ref,
        "guest_name": table.guest_name,
        "current_course": table.current_course,
        "elapsed_minutes": elapsed,
        "elapsed_source": elapsed_source,
        "pacing_alert": pacing_alert
    });
    if pacing_alert {
        card.suggestions.push(Suggestion {
            label: "Check with the kitchen and consider a small make-good".into(),
            detail: Some("Elapsed time is past the pacing threshold — a quick kitchen check-in, or a complimentary bite/refill while they wait, keeps the table happy.".into()),
            source: "local_fallback".into(),
        });
    }
    Ok(card)
}

fn build_suggestion(
    conn: &Connection,
    catalog: &Catalog,
    intent: &ClassifiedIntent,
    transcript: &str,
    source: &str,
) -> Result<Alert, crate::Error> {
    let unavailable = store::unavailable_ids(conn)?;
    let matches = suggest_dishes(
        catalog,
        &unavailable,
        &intent.dietary,
        &intent.mood_tags,
        intent.course.as_deref(),
        3,
    );
    let severity = if matches.is_empty() { "warning" } else { "info" };
    let title = match &intent.table_id {
        Some(t) => format!("Dish suggestion for table {t}"),
        None => "Dish suggestion".into(),
    };
    let mut requested_tags = intent.dietary.clone();
    requested_tags.extend(intent.mood_tags.clone());
    requested_tags.sort();
    requested_tags.dedup();
    let mut card = new_alert("dish_suggestion", transcript, source, severity, &title);
    card.details = json!({
        "table_id": intent.table_id,
        "requested_tags": requested_tags,
        "matches": matches.iter().map(|d| json!({"id": d.id, "name": d.name, "course": d.course})).collect::<Vec<_>>()
    });
    for d in &matches {
        card.suggestions.push(local_pairing(&d.name));
    }
    Ok(card)
}

fn build_allergen(intent: &ClassifiedIntent, transcript: &str, source: &str) -> Alert {
    let table = intent.table_id.clone().unwrap_or_else(|| "unknown".into());
    let mut card = new_alert(
        "allergen_flag",
        transcript,
        source,
        "warning",
        &format!("Allergen flag for table {table}"),
    );
    card.details = json!({
        "table_id": intent.table_id,
        "note": intent.note.clone().unwrap_or_else(|| transcript.to_string())
    });
    card.suggestions.push(Suggestion {
        label: "Confirm with the guest and flag the ticket / expo".into(),
        detail: Some("Do not fire the next course until the allergen is acknowledged by the kitchen.".into()),
        source: "local_fallback".into(),
    });
    card
}

fn build_ticket(intent: &ClassifiedIntent, transcript: &str, source: &str) -> Alert {
    let table = intent.table_id.clone().unwrap_or_else(|| "unknown".into());
    let mut card = new_alert(
        "ticket_note",
        transcript,
        source,
        "info",
        &format!("Ticket note for table {table}"),
    );
    card.details = json!({
        "table_id": intent.table_id,
        "note": intent.note.clone().unwrap_or_else(|| transcript.to_string())
    });
    card
}

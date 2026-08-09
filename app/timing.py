"""Course-pacing engine — flags tables that have been waiting too long on
their next course."""
from app import floor_store


def check_pacing(table_id: str, reported_minutes: float | None = None) -> dict:
    table = floor_store.get_table(table_id)
    if not table:
        return {"table": None, "elapsed_minutes": None, "pacing_alert": False, "elapsed_source": None}

    if reported_minutes is not None:
        elapsed = reported_minutes
        elapsed_source = "reported_by_staff"
    else:
        elapsed = floor_store.elapsed_minutes(table_id)
        elapsed_source = "system_tracked"

    pacing_alert = elapsed is not None and elapsed > floor_store.PACING_THRESHOLD_MINUTES
    return {
        "table": table,
        "elapsed_minutes": round(elapsed, 1) if elapsed is not None else None,
        "pacing_alert": pacing_alert,
        "elapsed_source": elapsed_source,
    }

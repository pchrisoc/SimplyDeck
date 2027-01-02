"""Validated layout and shared display model; no UI or hardware dependencies."""
from dataclasses import dataclass
import math
import re

@dataclass(frozen=True)
class Card:
    id: str
    title: str
    metrics: tuple[str, ...]

@dataclass(frozen=True)
class Preferences:
    title: str = "SimplyDeck"
    refresh_seconds: float = 2
    auto_discover: bool = True
    cards: tuple[Card, ...] = ()
    login_default: str = "terminal"
    login_dashboard: bool = False
    login_info: bool = True

def label_ok(value, limit=80):
    return isinstance(value, str) and 0 < len(value) <= limit and value.isprintable()

def parse_preferences(data, units):
    dash = data.get("dashboard", {})
    login = data.get("login", {})
    if not isinstance(dash, dict) or set(dash) - {"title", "refresh_seconds", "auto_discover", "cards"}:
        raise ValueError("invalid dashboard keys")
    if not isinstance(login, dict) or set(login) - {"default", "terminal_dashboard", "show_system_info"}:
        raise ValueError("invalid login keys")
    title = dash.get("title", "SimplyDeck")
    refresh = dash.get("refresh_seconds", 2)
    auto = dash.get("auto_discover", True)
    default = login.get("default", "terminal")
    terminal = login.get("terminal_dashboard", False)
    info = login.get("show_system_info", True)
    if not label_ok(title) or type(refresh) not in (int,float) or not math.isfinite(refresh) or not .5 <= refresh <= 60:
        raise ValueError("invalid dashboard title or refresh interval (0.5–60 seconds)")
    if any(type(x) is not bool for x in (auto, terminal, info)) or default not in ("terminal", "gui"):
        raise ValueError("invalid dashboard/login options")
    entries = dash.get("cards", [])
    if not isinstance(entries, list) or len(entries) > 64:
        raise ValueError("dashboard cards must be an array of at most 64 tables")
    cards, ids = [], set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"id", "title", "metrics"}:
            raise ValueError("card requires id, title and metrics")
        cid, name, metrics = entry["id"], entry["title"], entry["metrics"]
        if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", cid) or cid in ids:
            raise ValueError("invalid or duplicate card ID")
        if not label_ok(name) or not isinstance(metrics, list) or not 1 <= len(metrics) <= 64:
            raise ValueError("invalid card title or metrics")
        if any(not isinstance(m,str) or m not in units for m in metrics) or len(set(metrics)) != len(metrics):
            raise ValueError("unknown or duplicate metric in dashboard card")
        ids.add(cid)
        cards.append(Card(cid, name, tuple(metrics)))
    return Preferences(title, refresh, auto, tuple(cards), default, terminal, info)

def preferences_from_dict(data):
    return Preferences(**dict(data, cards=tuple(Card(c["id"], c["title"], tuple(c["metrics"])) for c in data["cards"])))

def metric_label(cap):
    return cap.rsplit(".",1)[-1].replace("_"," ").title()

def metric_line(cap, row):
    if row is None:
        return f"{metric_label(cap)}: Unavailable [not configured]"
    r = row["reading"]
    value = "Unavailable"
    if r is not None:
        if r.unit == "K":
            value = f"{r.value-273.15:.1f} °C"
        elif cap == "system.uptime":
            value = f"{int(r.value)//3600}h {(int(r.value)//60)%60}m"
        else:
            value = f"{r.value:.4g}" + (f" {r.unit}" if r.unit != "1" else "")
    if row["simulated"]:
        value = "SIMULATED " + value
    return f"{metric_label(cap)}: {value}  [{row['quality']}; {row['source']}]"

def display_cards(rows, preferences):
    """Explicit cards retain order and show missing metrics. Auto cards append unseen metrics."""
    cards = list(preferences.cards)
    used = {m for c in cards for m in c.metrics}
    if preferences.auto_discover:
        groups = {}
        for cap in sorted(rows):
            if cap not in used:
                group = cap.rsplit(".",1)[0]
                groups.setdefault(group, []).append(cap)
        for group, metrics in groups.items():
            cards.append(Card("auto:"+group, group.replace("custom.","").replace("."," / ").replace("_"," ").title(),tuple(metrics)))
    return [(c.id,c.title,[metric_line(m,rows.get(m)) for m in c.metrics]) for c in cards]

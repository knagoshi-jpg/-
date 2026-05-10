import json
import zipfile
from datetime import datetime, timezone, timedelta
from io import BytesIO

import pandas as pd


def _ts_to_dt(ts: str) -> datetime:
    return datetime.fromtimestamp(float(ts), tz=timezone.utc)


def _load_users(zf: zipfile.ZipFile) -> dict[str, str]:
    try:
        with zf.open("users.json") as f:
            users = json.load(f)
        return {u["id"]: u.get("real_name") or u.get("name", u["id"]) for u in users}
    except KeyError:
        return {}


def _load_channels(zf: zipfile.ZipFile) -> dict[str, str]:
    try:
        with zf.open("channels.json") as f:
            channels = json.load(f)
        return {c["id"]: c.get("name", c["id"]) for c in channels}
    except KeyError:
        return {}


def _week_range(ref: datetime) -> tuple[datetime, datetime]:
    """Return (Monday 00:00 UTC, Sunday 23:59:59 UTC) for the week containing ref."""
    monday = ref - timedelta(days=ref.weekday())
    monday = monday.replace(hour=0, minute=0, second=0, microsecond=0)
    sunday = monday + timedelta(days=6, hours=23, minutes=59, seconds=59)
    return monday, sunday


def parse_slack_export(file_bytes: bytes, target_user_id: str | None = None) -> pd.DataFrame:
    """
    Parse a Slack export ZIP and return a DataFrame of messages for this week.

    Columns: timestamp, channel, user_id, user_name, text
    """
    rows = []
    now = datetime.now(tz=timezone.utc)
    week_start, week_end = _week_range(now)

    with zipfile.ZipFile(BytesIO(file_bytes)) as zf:
        users = _load_users(zf)
        channels = _load_channels(zf)

        for name in zf.namelist():
            # Slack export: <channel-name>/YYYY-MM-DD.json
            parts = name.split("/")
            if len(parts) != 2 or not parts[1].endswith(".json"):
                continue
            channel_folder = parts[0]

            # Resolve channel display name
            channel_name = next(
                (v for v in channels.values() if v == channel_folder),
                channel_folder,
            )

            with zf.open(name) as f:
                messages = json.load(f)

            for msg in messages:
                if msg.get("type") != "message":
                    continue
                if msg.get("subtype") in ("channel_join", "channel_leave", "bot_message"):
                    continue

                ts_str = msg.get("ts", "")
                if not ts_str:
                    continue

                dt = _ts_to_dt(ts_str)
                if not (week_start <= dt <= week_end):
                    continue

                user_id = msg.get("user", "")
                if target_user_id and user_id != target_user_id:
                    continue

                rows.append(
                    {
                        "timestamp": dt.astimezone(timezone(timedelta(hours=9))),  # JST
                        "channel": channel_name,
                        "user_id": user_id,
                        "user_name": users.get(user_id, user_id),
                        "text": msg.get("text", ""),
                    }
                )

    df = pd.DataFrame(rows, columns=["timestamp", "channel", "user_id", "user_name", "text"])
    if not df.empty:
        df = df.sort_values("timestamp").reset_index(drop=True)
    return df


def get_user_list(file_bytes: bytes) -> list[dict]:
    """Return list of {id, name} for all users in the export."""
    with zipfile.ZipFile(BytesIO(file_bytes)) as zf:
        users_map = _load_users(zf)
    return [{"id": uid, "name": name} for uid, name in sorted(users_map.items(), key=lambda x: x[1])]

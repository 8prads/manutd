"""Pengingat ulang tahun pemain dan tokoh klub.
Ulang tahun dihitung mulai 00.00 GMT pada tanggal lahir (= 07.00 WIB). Pengingat dikirim 24 jam dan 1 jam sebelumnya.
Daftar orang ada di config/birthdays.yaml."""
import html
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from .reminders import BULAN, WIB, _to_date

GMT = timezone.utc  # GMT tetap sepanjang tahun (bukan BST)
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
FILE = Path(__file__).resolve().parent.parent / "config" / "birthdays.yaml"
# Run bisa terlambat beberapa menit; lewat batas ini pengingat dilewati supaya tidak terkirim saat sudah tidak relevan.
DEFAULTS = {"grace_h24_minutes": 120, "grace_h1_minutes": 30}
STAGES = (("h24", timedelta(hours=24), "24 jam lagi ulang tahun"), ("h1", timedelta(hours=1), "1 jam lagi ulang tahun"))


def load_people(path=FILE):
    with open(path, encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("people", [])


def _events(people, now_ts):
    """Saat ulang tahun (00.00 GMT) tahun ini dan tahun depan: {saat: [(nama, peran, umur)]}."""
    year = datetime.fromtimestamp(now_ts, GMT).year
    out = {}
    for p in people:
        born = _to_date(p["lahir"])
        for y in (year, year + 1):
            try:
                at = datetime(y, born.month, born.day, tzinfo=GMT)
            except ValueError:  # lahir 29 Februari: di tahun biasa dirayakan 1 Maret
                at = datetime(y, 3, 1, tzinfo=GMT)
            out.setdefault(at, []).append((p["nama"], p.get("peran", ""), y - born.year))
    return out


def when(at):
    """'Rabu, 8 September 2027 pukul 00.00 GMT = 07.00 WIB' (WIB = GMT+7, jadi tanggalnya sama)."""
    return f"{HARI[at.weekday()]}, {at.day} {BULAN[at.month - 1]} {at.year} pukul {at:%H.%M} GMT = {at.astimezone(WIB):%H.%M} WIB"


def build_message(label, group, at):
    esc = html.escape
    lines = "\n".join(" · ".join([esc(name)] + ([esc(role)] if role else []) + [f"{age} tahun"]) for name, role, age in group)
    return f"<b>[ULANG TAHUN]</b>\n\n{label}:\n{lines}\n\nDimulai {when(at)}."


def run(tg, state, cfg, now_ts, people=None, log=print):
    """Kirim pengingat yang sudah waktunya, sekali per tanggal ulang tahun dan tahap. Orang di tanggal yang sama digabung."""
    c = {**DEFAULTS, **(cfg.get("birthdays") or {})}
    people = load_people() if people is None else people
    sent = state.setdefault("birthdays_sent", {})
    now = datetime.fromtimestamp(now_ts, GMT)
    grace = {"h24": c["grace_h24_minutes"], "h1": c["grace_h1_minutes"]}
    for at, group in sorted(_events(people, now_ts).items()):
        for stage, before, label in STAGES:
            start = at - before
            end = min(start + timedelta(minutes=grace[stage]), at)
            key = f"{stage}:{at:%Y-%m-%d}"
            if key in sent or not start <= now < end:
                continue
            if tg.send(build_message(label, group, at)) is not None:
                sent[key] = now_ts
                log(f"ulang tahun {stage}: {', '.join(n for n, _, _ in group)}")
    for k in [k for k, v in sent.items() if now_ts - v > 10 * 86400]:
        del sent[k]

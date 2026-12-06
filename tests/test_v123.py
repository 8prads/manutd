import os
import sys
import unittest
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from bot import birthdays as B  # noqa: E402
from bot import state as S  # noqa: E402

PEOPLE = [
    {"nama": "Bruno Fernandes", "peran": "Gelandang, kapten", "lahir": "1994-09-08"},
    {"nama": "Altay Bayındır", "peran": "Kiper", "lahir": "1998-04-14"},
    {"nama": "Shea Lacey", "peran": "Penyerang", "lahir": "2007-04-14"},
    {"nama": "Amad Diallo", "peran": "Penyerang", "lahir": "2002-07-11"},
]


class TG:
    def __init__(self, fail_first=False):
        self.sent, self.fail = [], fail_first

    def send(self, text, reply_to=None):
        if self.fail:
            self.fail = False
            return None
        self.sent.append(text)
        return len(self.sent)


def utc(y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=timezone.utc).timestamp()


def go(tg, st, now, people=PEOPLE, cfg=None):
    B.run(tg, st, cfg or {}, now, people=people, log=lambda *a: None)


class TestBirthdays(unittest.TestCase):
    def test_24h_is_0700_wib_and_1h_is_0600_wib_sent_once_each(self):
        st, tg = S.new_state(), TG()
        go(tg, st, utc(2027, 9, 6, 23, 59))          # 06.59 WIB, belum 24 jam
        self.assertEqual(tg.sent, [])
        go(tg, st, utc(2027, 9, 7, 0, 5))            # 07.05 WIB, 7 September
        self.assertEqual(len(tg.sent), 1)
        m = tg.sent[0]
        self.assertTrue(m.startswith("<b>[ULANG TAHUN]</b>"))
        self.assertIn("24 jam lagi ulang tahun", m)
        self.assertIn("Bruno Fernandes · Gelandang, kapten · 33 tahun", m)
        self.assertIn("Rabu, 8 September 2027 pukul 00.00 GMT = 07.00 WIB", m)
        go(tg, st, utc(2027, 9, 7, 0, 10))
        go(tg, st, utc(2027, 9, 7, 22, 59))          # 05.59 WIB, belum 1 jam
        self.assertEqual(len(tg.sent), 1)
        go(tg, st, utc(2027, 9, 7, 23, 5))           # 06.05 WIB, 8 September
        self.assertEqual(len(tg.sent), 2)
        self.assertIn("1 jam lagi ulang tahun", tg.sent[1])
        go(tg, st, utc(2027, 9, 7, 23, 10))
        go(tg, st, utc(2027, 9, 8, 0, 0))            # ulang tahun sudah mulai: tidak ada pesan lagi
        self.assertEqual(len(tg.sent), 2)

    def test_gmt_is_fixed_even_in_summer(self):
        st, tg = S.new_state(), TG()
        go(tg, st, utc(2027, 7, 10, 0, 5))
        self.assertIn("00.00 GMT = 07.00 WIB", tg.sent[0])
        self.assertNotIn("BST", tg.sent[0])

    def test_same_date_people_are_grouped(self):
        st, tg = S.new_state(), TG()
        go(tg, st, utc(2027, 4, 13, 0, 10))
        self.assertEqual(len(tg.sent), 1)
        self.assertIn("Altay Bayındır · Kiper · 29 tahun", tg.sent[0])
        self.assertIn("Shea Lacey · Penyerang · 20 tahun", tg.sent[0])

    def test_late_run_is_skipped(self):
        st, tg = S.new_state(), TG()
        go(tg, st, utc(2027, 9, 7, 3, 0))            # 3 jam lewat dari pengingat 24 jam
        go(tg, st, utc(2027, 9, 7, 23, 31))          # 31 menit lewat dari pengingat 1 jam
        self.assertEqual(tg.sent, [])
        go(tg, st, utc(2027, 9, 7, 2, 0), cfg={"birthdays": {"grace_h24_minutes": 300}})
        self.assertEqual(len(tg.sent), 1)

    def test_failed_send_is_retried_not_marked(self):
        st, tg = S.new_state(), TG(fail_first=True)
        go(tg, st, utc(2027, 9, 7, 0, 5))
        self.assertEqual((tg.sent, st["birthdays_sent"]), ([], {}))
        go(tg, st, utc(2027, 9, 7, 0, 10))
        self.assertEqual(len(tg.sent), 1)

    def test_new_year_boundary_and_leap_day(self):
        st, tg = S.new_state(), TG()
        go(tg, st, utc(2026, 12, 31, 0, 5), people=[{"nama": "A", "lahir": "1990-01-01"}])
        self.assertIn("A · 37 tahun", tg.sent[0])
        self.assertIn("Jumat, 1 Januari 2027", tg.sent[0])
        st, tg = S.new_state(), TG()
        go(tg, st, utc(2027, 2, 28, 0, 5), people=[{"nama": "B", "peran": "x", "lahir": "2000-02-29"}])
        self.assertIn("1 Maret 2027", tg.sent[0])
        self.assertIn("27 tahun", tg.sent[0])

    def test_html_escaped_and_old_keys_pruned(self):
        st, tg = S.new_state(), TG()
        st["birthdays_sent"] = {"h24:2020-01-01": utc(2020, 1, 1)}
        go(tg, st, utc(2027, 9, 7, 0, 5), people=[{"nama": "A & <B>", "lahir": "1994-09-08"}])
        self.assertIn("A &amp; &lt;B&gt; · 33 tahun", tg.sent[0])
        self.assertNotIn("h24:2020-01-01", st["birthdays_sent"])

    def test_real_file_is_valid(self):
        people = B.load_people()
        names = [p["nama"] for p in people]
        self.assertGreaterEqual(len(people), 35)
        self.assertEqual(len(names), len(set(names)))
        today = date(2026, 12, 4)
        for p in people:
            born = B._to_date(p["lahir"])
            self.assertTrue(15 <= (today - born).days // 365 <= 90, p["nama"])
            self.assertTrue(p.get("peran"), p["nama"])
        self.assertIn("Bruno Fernandes", names)
        self.assertIn("Mauricio Pochettino", names)


if __name__ == "__main__":
    unittest.main()

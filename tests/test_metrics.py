"""Reconciles metrics against independent pandas calculations on the raw workbook,
and checks point-in-time behaviour and that data edits flow through."""
import sqlite3

import pandas as pd
import pytest

from core import db, metrics as m


@pytest.fixture(scope="module")
def tmpdb(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "t.db"
    db.build_db(db_path=path)
    return path


@pytest.fixture(scope="module")
def d(tmpdb):
    return m.load(db.connect(tmpdb))


@pytest.fixture(scope="module")
def raw():
    x = pd.ExcelFile(db.RAW_XLSX)
    return {s: x.parse(s) for s in x.sheet_names}


def test_final_headline_matches_raw(d, raw):
    people = raw["People"].drop_duplicates("person_id")
    ext = set(people.loc[people.person_type == "external", "person_id"])
    ck = raw["Check-ins"].drop_duplicates("event_id")
    visitors = ck[(ck.result == "admitted") & (ck.verification == "verified") & ck.person_id.isin(ext)].person_id.nunique()
    o = m.overview(d, "2025-04-20")
    assert o["identified_people"] == len(ext) == 3625
    assert o["registered_people"] == raw["Registrations"].person_id.isin(ext).sum() == 2800
    assert o["visitors"] == visitors == 2050
    assert o["spend_inr"] == raw["Daily Marketing"].drop_duplicates("activity_id").marketing_spend_inr.sum() == 274000
    assert o["targets"]["target_version"] == "Attendee revised plan"


def test_campaign_rows_sum_to_overview(d):
    o = m.overview(d, "2025-04-20")
    t = m.campaign_table(d, "2025-04-20")
    assert t.visitors.sum() == o["visitors"]
    assert t.registered.sum() == o["registered_people"]
    assert t.spend_inr.sum() == o["spend_inr"]


def test_point_in_time_no_leakage(d):
    before = m.overview(d, "2025-03-14")
    on = m.overview(d, "2025-03-15")
    assert before["targets"]["target_version"] == "Attendee launch plan"
    assert on["targets"]["target_version"] == "Attendee revised plan"
    assert m.overview(d, "2025-04-11")["visitors"] == 0  # event starts 12 Apr
    # status as of a past date must not reflect later changes
    rh = d.reg_history.sort_values("effective_at")
    reg = rh[rh.registration_id.duplicated(keep=False)].registration_id.iloc[0]
    first = rh[rh.registration_id == reg].iloc[0]
    snap = m.person_snapshot(d, first.effective_at)
    assert snap.set_index("person_id").loc[first.person_id, "reg_status"] == first.status


def test_edit_flows_through(tmpdb):
    con = db.connect(tmpdb)
    con.execute("INSERT INTO daily_marketing (campaign_name, owner_name, activity_date, impressions, clicks, reported_reach, "
                "landing_page_sessions, registration_starts, marketing_spend_inr, platform, activity_id, campaign_id, owner_id) "
                "VALUES ('Paid Social','Arjun Verma','2025-04-19',0,0,0,0,0,5000,'test','TEST-1','C02','T04')")
    con.commit()
    d2 = m.load(con)
    assert m.spend_asof(d2, "2025-04-20") == 279000
    assert m.spend_asof(d2, "2025-04-18") == 274000

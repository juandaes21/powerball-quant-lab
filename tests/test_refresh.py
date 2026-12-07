from datetime import datetime,timezone
import pytest
from app import data
from scripts.refresh_results import HEADER,parse_official_csv,expected_last_draw,checked_merge

H=data.load_draws()
def sample(rs):
    return "\n".join([",".join(HEADER)]+[
        ",".join([str(r["draw"]),datetime.fromisoformat(r["date"]).strftime("%d/%m/%Y"),
          *map(str,r["main"]),str(r["powerball"])]) for r in rs])

def test_new_draws_and_integrity():
    assert len(H)==451 and H[0]["draw"]==1144 and H[-1]["draw"]==1594
    assert H[-1]["main"]==[1,2,5,8,10,21,33] and H[-1]["powerball"]==15
    assert all(b["draw"]==a["draw"]+1 for a,b in zip(H,H[1:]))

def test_parse_and_reimport_are_idempotent():
    recent=H[-12:]
    assert parse_official_csv(sample(recent))==recent
    merged,added=checked_merge(H,recent,1594)
    assert merged==H and added==0

def test_block_conflicts_and_stale_data():
    recent=[dict(r) for r in H[-12:]]
    wrong=[dict(r) for r in recent]
    wrong[-1]["powerball"]=7
    with pytest.raises(ValueError,match="Conflicto"):checked_merge(H,wrong,1594)
    with pytest.raises(ValueError,match="atrasado"):checked_merge(H,recent[:-1],1594)

def test_schema_change_is_error():
    with pytest.raises(ValueError,match="esquema"):parse_official_csv("Draw number,bad\n1594,x")

def test_brisbane_schedule():
    assert expected_last_draw(datetime(2026,12,3,13,45,tzinfo=timezone.utc))==1594
    assert expected_last_draw(datetime(2026,12,3,8,0,tzinfo=timezone.utc))==1593
    assert expected_last_draw(datetime(2026,12,4,2,15,tzinfo=timezone.utc))==1594

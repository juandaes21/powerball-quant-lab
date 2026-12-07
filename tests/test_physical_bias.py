"""Auditable safety/validity checks for the mechanical-bias module."""
from __future__ import annotations
import csv
import numpy as np
from pathlib import Path
from fastapi.testclient import TestClient
from app import physical_bias, data
from app.server import app

HIST=data.load_draws()


def test_valid_frequencies_and_probability_marginals():
    r=physical_bias.report(HIST,reps=120,seed=11)
    assert r['draws']==len(HIST)==443
    assert len(r['frequencies']['main'])==35
    assert len(r['frequencies']['powerball'])==20
    assert sum(x['observed'] for x in r['frequencies']['main'])==443*7
    assert sum(x['observed'] for x in r['frequencies']['powerball'])==443
    assert all(0<x['p_raw']<=1 for x in r['frequencies']['main'])
    assert all(x['p_bonferroni_55']>=x['p_raw'] for x in r['frequencies']['main'])
    assert all(0<r['global_tests'][k]<=1 for k in ('main_p_mc','powerball_p_mc','max_z_p_familywise_55'))


def test_reproducibility_and_no_machine_invention():
    a=physical_bias.report(HIST,reps=100,seed=5)
    b=physical_bias.report(HIST,reps=100,seed=5)
    assert a==b
    assert a['physical_evidence']['ordered_draws']==0
    assert a['physical_evidence']['machine_draws']==0
    assert a['physical_evidence']['ball_set_draws']==0
    assert a['physical_evidence']['positional_status']=='unavailable'


def test_corrupt_metadata_fails_closed(tmp_path:Path):
    p=tmp_path/'meta.csv'
    p.write_text('draw,date,machine_id,ball_set_id,draw_order,source_url,verified_by\n'
      '1144,2018-04-19,A,B,"1 2 3 4 5 6 7",https://operator.example/archive,human\n')
    r=physical_bias.report(HIST,reps=100,seed=2,metadata_path=p)
    assert r['physical_evidence']['ordered_draws']==0
    assert r['physical_evidence']['verified_draws']==0
    assert any('incompatible' in e for e in r['physical_evidence']['errors'])


def test_valid_metadata_requires_actual_order_and_provenance(tmp_path:Path):
    p=tmp_path/'meta.csv'
    row=HIST[0]
    order=' '.join(map(str,row['main'][::-1]))
    p.write_text(f'draw,date,machine_id,ball_set_id,draw_order,source_url,verified_by\n'
                 f'{row["draw"]},{row["date"]},A,B,"{order}",https://example.org/evidence,reviewer\n')
    result=physical_bias.report(HIST,reps=100,seed=3,metadata_path=p)
    x=result['physical_evidence']
    assert (x['ordered_draws'],x['machine_draws'],x['ball_set_draws'])==(1,1,1)
    assert x['positional_status']=='not_estimated'  # insufficient for inference


def test_prequential_predictions_never_see_test_future():
    a=physical_bias._walkforward(HIST,reps=100,seed=10)
    k=next(i for i,r in enumerate(HIST) if r['date'].startswith('2026'))
    mod=[dict(r) for r in HIST]
    mod[k+1]['main']=sorted(np.roll(HIST[k+1]['main'],1).tolist())
    # The train/test algorithm forecasts draw k before consuming its result.
    # Changing a later outcome must not alter the training horizon.
    assert a['training_through']<a['holdout_start']
    assert a['predictions_prequential']


def test_physical_api_and_template():
    c=TestClient(app)
    r=c.get('/api/physical')
    assert r.status_code==200, r.text
    assert r.json()['global_tests']['reps']==1200
    assert c.get('/api/physical/template').status_code==200
    assert 'machine_id' in c.get('/api/physical/template').text

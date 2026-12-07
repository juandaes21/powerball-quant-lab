"""Mechanical-bias audit: calibrated diagnostics for actual Australian Powerball results.

Observational results only. A sorted combination is NOT draw order. Machine/ball-set
IDs are not inferable from results, and must never be silently synthesized.
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path
import os
import numpy as np
from scipy.stats import binomtest

from app import data

BASE = data.ROOT / 'data'
METADATA_COLUMNS = ('draw', 'date', 'machine_id', 'ball_set_id', 'draw_order', 'source_url', 'verified_by')
MAIN_N, PB_N, MAIN_K = 35, 20, 7


def _counts(draws):
    a = np.zeros((len(draws), MAIN_N), dtype=np.int8)
    b = np.zeros((len(draws), PB_N), dtype=np.int8)
    for idx, row in enumerate(draws):
        a[idx, np.asarray(row['main'], dtype=np.int32)-1] = 1
        b[idx, int(row['powerball'])-1] = 1
    return a, b


def _stat(counts, n, p):
    # Use simulated null for calibration; individual balls are dependent per draw.
    return float(np.sum((counts - n * p) ** 2 / (n * p)))


def _maxz(counts, n, p):
    return float(np.max(np.abs((counts - n*p) / np.sqrt(n * p * (1-p)))))


def _metadata(draws, path=None):
    target = Path(path) if path else Path(os.getenv('POWERBALL_PHYSICAL_METADATA_FILE', str(BASE/'physical_metadata.csv')))
    status = {'path': 'data/physical_metadata.csv (o POWERBALL_PHYSICAL_METADATA_FILE)',
              'verified_draws': 0, 'ordered_draws': 0, 'machine_draws': 0,
              'ball_set_draws': 0, 'total_rows': 0, 'errors': [],
              'machine_groups': {}, 'ball_set_groups': {},
              'positional_status': 'unavailable', 'machine_status': 'unavailable', 'ball_set_status': 'unavailable'}
    if not target.is_file():
        status['errors'].append('No existe un archivo complementario de evidencia física. El histórico base solo contiene combinaciones ordenadas.')
        return status
    known = {int(r['draw']): r for r in draws}
    used = set()
    with target.open(encoding='utf-8-sig', newline='') as fp:
        reader=csv.DictReader(fp)
        if not set(METADATA_COLUMNS).issubset(reader.fieldnames or []):
            status['errors'].append('El archivo de evidencia no tiene todas las columnas requeridas.')
            return status
        for line, rec in enumerate(reader, start=2):
            if not any((v or '').strip() for v in rec.values()):
                continue
            status['total_rows']+=1
            try:
                num=int(rec['draw'])
                if num in used: raise ValueError('Número de sorteo repetido')
                used.add(num)
                if num not in known: raise ValueError('Sorteo inexistente en histórico')
                if rec['date'].strip()!=known[num]['date']:raise ValueError('Fecha distinta de la base')
                url=(rec.get('source_url') or '').strip()
                by=(rec.get('verified_by') or '').strip()
                if not url.startswith('https://') or not by:
                    raise ValueError('Se requiere fuente https:// y nombre del verificador')
                status['verified_draws']+=1
                sequence=(rec.get('draw_order') or '').replace(',', ' ').replace(';',' ').split()
                if sequence:
                    seq=[int(s) for s in sequence]
                    if len(seq)!=7 or len(set(seq))!=7 or sorted(seq)!=known[num]['main']:
                        raise ValueError('Orden de extracción incompatible con resultado publicado')
                    status['ordered_draws']+=1
                for field, key in (('machine_id','machine_groups'),('ball_set_id','ball_set_groups')):
                    value=(rec.get(field) or '').strip()
                    if value:
                        if len(value)>80:raise ValueError('Identificador demasiado largo')
                        status[key][value]=status[key].get(value,0)+1
                        if field=='machine_id':status['machine_draws']+=1
                        else:status['ball_set_draws']+=1
            except (ValueError, TypeError, KeyError) as exc:
                # Fail closed for inferential uses. Count only previous verified rows;
                # any conflicting row invalidates the entire metadata dataset.
                status['errors'].append(f'Fila {line}: {exc}')
    if status['errors']:
        status.update(verified_draws=0, ordered_draws=0, machine_draws=0, ball_set_draws=0,
                      machine_groups={}, ball_set_groups={})
    for field, count_field, label in (
        ('positional_status','ordered_draws','orden real'),
        ('machine_status','machine_draws','ID de máquina'),
        ('ball_set_status','ball_set_draws','lote de bolas')):
        count=status[count_field]
        status[field]='not_estimated' if count else 'unavailable'
    return status


def _family_stats(counts, n, p, offset, total_tests):
    expected=n*p
    out=[]
    for i,v in enumerate(counts):
        pv=float(binomtest(int(v),int(n),p,alternative='two-sided').pvalue)
        low,hi=binomtest(int(v),int(n),p).proportion_ci(confidence_level=.95,method='wilson')
        out.append({'number':i+offset, 'observed':int(v), 'expected':round(expected,3),
                    'rate':float(v/n), 'fair_rate':p,
                    'deviation_pp':float((v/n-p)*100),
                    'z':float((v-expected)/np.sqrt(n*p*(1-p))),
                    'p_raw':pv, 'p_bonferroni_55':min(1.0,pv*total_tests),
                    'individual_ci95':[float(low),float(hi)]})
    return out


def _simulate_null(n:int,reps:int,rng):
    """Respect 7/35 without replacement and one independent 1/20 draw."""
    main_chi=np.empty(reps);pb_chi=np.empty(reps)
    all_max=np.empty(reps)
    index=0
    while index<reps:
        batch=min(32,reps-index)
        # Each draw consists of the indexes of the smallest seven iid uniforms.
        chosen=np.argpartition(rng.random((batch,n,MAIN_N)),MAIN_K-1,axis=2)[:,:,:MAIN_K]
        mc=np.zeros((batch,MAIN_N),dtype=np.int32)
        np.add.at(mc,(np.repeat(np.arange(batch),n*MAIN_K),chosen.reshape(-1)),1)
        pb=rng.integers(0,PB_N,size=(batch,n))
        bc=np.zeros((batch,PB_N),dtype=np.int32)
        np.add.at(bc,(np.repeat(np.arange(batch),n),pb.reshape(-1)),1)
        main_chi[index:index+batch]=np.sum((mc-n*.2)**2/(n*.2),axis=1)
        pb_chi[index:index+batch]=np.sum((bc-n*.05)**2/(n*.05),axis=1)
        mz=np.max(np.abs((mc-n*.2)/np.sqrt(n*.2*.8)),axis=1)
        pz=np.max(np.abs((bc-n*.05)/np.sqrt(n*.05*.95)),axis=1)
        all_max[index:index+batch]=np.maximum(mz,pz)
        index+=batch
    return main_chi,pb_chi,all_max


def _time_shift(a,b,reps,seed):
    n=len(a); cut=n//2
    if cut<24:return {'status':'insufficient_data'}
    def score(aa,bb):
        first=aa[:cut].mean(axis=0);second=aa[cut:].mean(axis=0)
        f=bb[:cut].mean(axis=0);s=bb[cut:].mean(axis=0)
        se_main=np.sqrt(.2*.8*(1/cut+1/(n-cut)))
        se_pb=np.sqrt(.05*.95*(1/cut+1/(n-cut)))
        return max(float(np.max(abs((second-first)/se_main))),float(np.max(abs((s-f)/se_pb))))
    observed=score(a,b)
    rng=np.random.default_rng(seed)
    more=0
    for _ in range(reps):
        perm=rng.permutation(n)
        more+=(score(a[perm],b[perm])>=observed-1e-12)
    return {'status':'evaluated','split_after_draw':int(cut), 'first_half_last_draw_date':None,
            'statistic_max_abs_z':observed,'p_permutation_familywise':(1+more)/(reps+1),
            'method':'Corte cronológico fijo al 50%; permutación conjunta de sorteos (55 números y dos familias). No busca retrospectivamente el mejor punto de ruptura.'}


def _walkforward(draws, prior=100, reps=1500, seed=25):
    # Fixed shrinkage, not tuned using test outcomes.
    yrs=sorted({int(x['date'][:4]) for x in draws})
    test_year=yrs[-1] if yrs else None
    train=[r for r in draws if int(r['date'][:4])<test_year]
    test=[r for r in draws if int(r['date'][:4])==test_year]
    if len(train)<60 or len(test)<10:return {'status':'insufficient_data'}
    a,b=_counts(train)
    count=a.sum(axis=0).astype(float);pbcount=b.sum(axis=0).astype(float)
    deltas_main=[];deltas_pb=[]
    for i, r in enumerate(test):
        q=(count+prior*.2)/(len(train)+i+prior)
        v=(pbcount+prior*.05)/(len(train)+i+prior)
        y=np.zeros(MAIN_N);y[np.asarray(r['main'])-1]=1
        pb=int(r['powerball'])-1
        brier=float(np.mean((q-y)**2))
        deltas_main.append(.16-brier)
        deltas_pb.append(float(np.log(max(v[pb],1e-15)) - np.log(.05)))
        count+=y;pbcount[pb]+=1
    dm=np.asarray(deltas_main); dp=np.asarray(deltas_pb)
    rng=np.random.default_rng(seed)
    idx=rng.integers(0,len(test),size=(reps,len(test)))
    mlo,mhi=np.quantile(dm[idx].mean(axis=1),[.025,.975])
    plo,phi=np.quantile(dp[idx].mean(axis=1),[.025,.975])
    return {'status':'evaluated','training_through':train[-1]['date'],
            'holdout_year':test_year,'holdout_start':test[0]['date'],'holdout_end':test[-1]['date'],
            'holdout_n':len(test),'prior_K':prior,'predictions_prequential':True,
            'main_brier_gain':float(dm.mean()), 'main_brier_gain_ci95':[float(mlo),float(mhi)],
            'powerball_logloss_gain':float(dp.mean()), 'powerball_logloss_gain_ci95':[float(plo),float(phi)],
            'main_outperforms_uniform':bool(mlo>0), 'powerball_outperforms_uniform':bool(plo>0),
            'method':'Suavizado estacionario fijo K=100, actualizado antes de cada sorteo de prueba; intervalo bootstrap pareado exploratorio. El año más reciente disponible puede ser parcial.'}


def report(draws:list[dict], reps:int=1200, seed:int=731, metadata_path=None):
    if not 100<=reps<=5000:raise ValueError('reps debe estar entre 100 y 5000')
    if len(draws)<30:raise ValueError('Se necesitan al menos 30 sorteos')
    a,b=_counts(draws);n=len(draws)
    main_count=a.sum(axis=0);pb_count=b.sum(axis=0)
    stat_main=_stat(main_count,n,.2);stat_pb=_stat(pb_count,n,.05)
    peak=max(_maxz(main_count,n,.2),_maxz(pb_count,n,.05))
    rng=np.random.default_rng(seed)
    null_m,null_p,null_peak=_simulate_null(n,reps,rng)
    p_m=float((1+np.count_nonzero(null_m>=stat_main-1e-12))/(reps+1))
    p_p=float((1+np.count_nonzero(null_p>=stat_pb-1e-12))/(reps+1))
    p_peak=float((1+np.count_nonzero(null_peak>=peak-1e-12))/(reps+1))
    main=_family_stats(main_count,n,.2,1,55)
    pb=_family_stats(pb_count,n,.05,1,55)
    shift=_time_shift(a,b,min(reps,1500),seed+1)
    if shift['status']=='evaluated':
        shift['first_half_last_draw_date']=draws[n//2-1]['date']
    meta=_metadata(draws,metadata_path)
    return {'version':'4.0.0', 'game':'Powerball Australia 7/35 + 1/20', 'draws':n,
            'period':{'start':draws[0]['date'],'end':draws[-1]['date'],
                      'first_draw':draws[0]['draw'],'last_draw':draws[-1]['draw']},
            'fair_rates':{'main':.2,'powerball':.05},
            'global_tests':{'reps':reps,'seed':seed,'main_chi':stat_main,'powerball_chi':stat_pb,
                            'main_p_mc':p_m,'powerball_p_mc':p_p,'max_abs_z':peak,
                            'max_z_p_familywise_55':p_peak,
                            'any_bonferroni55_significant':any(z['p_bonferroni_55']<.05 for z in main+pb)},
            'frequencies':{'main':main,'powerball':pb},
            'extremes':sorted([{'family':'Principal',**v} for v in main]+[{'family':'Powerball',**v} for v in pb],key=lambda r:abs(r['z']),reverse=True)[:12],
            'temporal':shift, 'holdout':_walkforward(draws,100,min(reps,2000),seed+2),
            'physical_evidence':meta,
            'limitations':[
                'Los siete números principales de la base están ORDENADOS DE MENOR A MAYOR: no se dispone de su orden real de extracción.',
                'Sin IDs verificados de máquinas, lotes de bolas y orden real no se puede probar un mecanismo físico concreto.',
                'Las pruebas sobre resultados no permiten inferir el peso, el diámetro ni el desgaste de cada bola.',
                'Los p-valores Monte Carlo se calibran para un sorteo 7 de 35 sin reemplazo; las diferencias individuales están corregidas por 55 comparaciones (Bonferroni).',
                'No hallazgo no demuestra uniformidad perfecta; se necesita evidencia y capacidad predictiva prospectiva.',
                'El histórico es una transcripción secundaria pendiente de cotejo completo con el operador.'
            ]}

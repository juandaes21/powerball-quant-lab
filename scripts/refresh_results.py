"""Update the Powerball Australia historical CSV from the public Lotterywest operator feed.
Fail closed on any missing draw, old/changed data, invalid range or source outage.
"""
from __future__ import annotations
import csv
import io
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import requests
from app import data

OFFICIAL_URL = "https://www.lotterywest.wa.gov.au/api/games/5132/results-csv"
HEADER = ["Draw number","Draw date"]+[f"Winning Number {i}" for i in range(1,8)]+["Powerball Number"]

def parse_official_csv(source: str) -> list[dict]:
    if not source or not source.strip() or source.lstrip().startswith("<"):
        raise ValueError("CSV vacío o documento HTML inesperado")
    reader=csv.DictReader(io.StringIO(source.lstrip("\ufeff")))
    if not set(HEADER).issubset(reader.fieldnames or []):
        raise ValueError(f"El operador cambió el esquema CSV: {reader.fieldnames}")
    draws=[]
    for line,rec in enumerate(reader,2):
        try:
            draw=int(rec["Draw number"])
            if draw<1144:
                continue
            day=datetime.strptime(rec["Draw date"].strip(),"%d/%m/%Y").date()
            entry={"draw":draw,"date":day.isoformat(),
                   **{f"n{i}":int(rec[f"Winning Number {i}"]) for i in range(1,8)},
                   "powerball":int(rec["Powerball Number"])}
            draws.append(data.validate_row(entry))
        except (ValueError,TypeError,KeyError,AttributeError) as e:
            raise ValueError(f"CSV oficial fila {line}: {e}") from e
    draws=data.dedupe(draws)
    if len(draws)<10:
        raise ValueError("Archivo oficial insuficiente o incompatible")
    if any(b["draw"]!=a["draw"]+1 for a,b in zip(draws,draws[1:])):
        raise ValueError("Faltan identificadores en el archivo oficial")
    return draws

def expected_last_draw(now:datetime|None=None) -> int:
    now=(now or datetime.now(timezone.utc)).astimezone(ZoneInfo("Australia/Brisbane"))
    day=now.date()-timedelta(days=(now.weekday()-3)%7)
    if now.weekday()==3 and (now.hour,now.minute)<(22,30):
        day-=timedelta(weeks=1)
    return 1144+(day-data.MODERN_START).days//7

def checked_merge(local:list[dict],official:list[dict],expected:int):
    if not local or local[0]["draw"]!=1144 or any(b["draw"]!=a["draw"]+1 for a,b in zip(local,local[1:])):
        raise ValueError("Histórico local incompleto")
    if official[0]["draw"]>local[-1]["draw"]:
        raise ValueError("El archivo oficial no se solapa con el histórico")
    if official[-1]["draw"]<expected:
        raise ValueError(f"Resultado oficial atrasado: {official[-1]['draw']}, esperado {expected}")
    if official[-1]["draw"]>expected:
        raise ValueError("Resultado oficial con fecha futura")
    merged,added=data.merge_draws(local,official)
    if any(b["draw"]!=a["draw"]+1 for a,b in zip(merged,merged[1:])):
        raise ValueError("La actualización deja huecos")
    return merged,added

def update():
    response=requests.get(OFFICIAL_URL,headers={
        "User-Agent":"PowerballQuantLab/4.1 (public statistical research)",
        "Accept":"text/csv,text/plain,*/*"
    },timeout=30)
    response.raise_for_status()
    if len(response.content)>8_000_000:
        raise ValueError("Respuesta oficial excede tamaño permitido")
    remote=parse_official_csv(response.content.decode("utf-8-sig"))
    local=data.load_draws()
    updated,added=checked_merge(local,remote,expected_last_draw())
    print(f"Lotterywest: {remote[-1]['draw']} / Local: {local[-1]['draw']} / Añadidos: {added}")
    if added:
        data.save_draws(updated)
        print(f"Actualizado: {len(updated)} sorteos, último {updated[-1]['date']}")

if __name__=="__main__":
    update()

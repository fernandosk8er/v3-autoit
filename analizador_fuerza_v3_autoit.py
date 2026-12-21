"""
analizador_fuerza_v3_autoit.py - V3 con integración AutoIt
Escribe señales en JSON para que Monitor las ejecute con AutoIt
"""

import argparse
import csv
import json
import logging
import os
import sys
import time
import threading
from datetime import datetime, timezone
from getpass import getpass

from iqoptionapi.stable_api import IQ_Option

CARPETA = "v3_autoit_datos"
os.makedirs(CARPETA, exist_ok=True)

CUENTA = "PRACTICE"
MIN_PIPS = 2.0
PIP = 100000

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(CARPETA, "v3_autoit.log"), encoding='utf-8'),
    ],
)
log = logging.getLogger("v3_autoit")


def conectar():
    em = os.environ.get("IQ_EMAIL") or input("Email: ")
    pw = os.environ.get("IQ_PASSWORD") or getpass("Password: ")
    q = IQ_Option(em, pw)
    ok, _ = q.connect()
    if not ok:
        raise RuntimeError("No conectado")
    q.change_balance(CUENTA)
    log.info("[OK] Conectado")
    return q


class Vela:
    def __init__(self, op):
        self.op = op
        self.ts = datetime.now(timezone.utc)
        self.pp = op
        self.fc = 0.0
        self.fv = 0.0
        self.md = 0.0
        self.mr = 0.0
        self.sig = {}
        self.hist_dif = []
        self.retros = 0
        self.ultimo_dif = 0.0

    def tick(self, pr):
        if pr is None or pr == self.pp:
            return
        
        d = (pr - self.pp) * PIP
        if abs(d) >= MIN_PIPS:
            if d > 0:
                self.fc += abs(d)
            else:
                self.fv += abs(d)
        
        self.pp = pr
        
        dif = abs(self.fc - self.fv)
        
        if dif < self.ultimo_dif:
            self.retros += 1
        self.ultimo_dif = dif
        self.hist_dif.append(dif)
        
        if dif > self.md:
            self.md = dif
        else:
            r = self.md - dif
            self.mr = max(self.mr, r)
        
        el = (datetime.now(timezone.utc) - self.ts).total_seconds()
        self.eval(dif, el)

    def eval(self, dif, el):
        if el < 5:
            return
        
        lado = 1 if self.fc > self.fv else -1
        
        # V3: dif >= 50, retro <= 10
        if 'v3' not in self.sig and dif >= 50 and self.mr <= 10:
            self.sig['v3'] = {
                'l': lado,
                'd': dif,
                'r': self.mr,
            }


def escribir_señal(lado, dif, retro):
    """Escribe señal en JSON para que Monitor la ejecute"""
    señal = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'lado': 'CALL' if lado > 0 else 'PUT',
        'dif': round(dif, 1),
        'retro': round(retro, 1),
        'estado': 'esperando',
    }
    
    with open(os.path.join(CARPETA, 'señal.json'), 'w') as f:
        json.dump(señal, f)
    
    log.info(f"SEÑAL ESCRITA: {señal['lado']}, dif={señal['dif']}, retro={señal['retro']}")


def bot(q, act, mto):
    log.info(f"Iniciando con {act}")
    
    try:
        q.start_candles_stream(act, 60, 1)
    except Exception as e:
        log.error(f"Stream error: {e}")
        return
    
    op_act = None
    for i in range(30):
        try:
            raw = q.get_realtime_candles(act, 60)
            if raw:
                v = list(raw.values())
                if v and v[0].get("open"):
                    op_act = float(v[0]["open"])
                    if op_act:
                        break
        except:
            pass
        time.sleep(0.5)
    
    if not op_act:
        log.error("No sincronizado")
        return
    
    vl = Vela(op_act)
    vi = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    log.info(f"Sincronizado open={op_act:.5f}")
    
    cnt_velas = 0
    while True:
        try:
            if not q.check_connect():
                q.connect()
                q.start_candles_stream(act, 60, 1)
                time.sleep(1)
                continue
            
            raw = q.get_realtime_candles(act, 60)
            if not raw:
                time.sleep(0.05)
                continue
            
            vv = list(raw.values())
            if not vv:
                time.sleep(0.05)
                continue
            
            v = vv[0]
            ot = v.get("open")
            ct = v.get("close")
            cf = v.get("cierre_final_vela")
            
            if ot is None or ct is None or cf is None:
                time.sleep(0.05)
                continue
            
            ot = float(ot)
            ct = float(ct)
            cf = float(cf)
            
            # Cambio de vela
            if ot != op_act:
                # Vela cerrada
                if vl.sig:
                    for est_k, s in vl.sig.items():
                        escribir_señal(s['l'], s['d'], s['r'])
                        log.info(f"VELA #{cnt_velas}: OPERACIÓN LISTA")
                
                # Nueva vela
                cnt_velas += 1
                op_act = ot
                vl = Vela(op_act)
                vi = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
            
            vl.tick(ct)
            time.sleep(0.05)
        
        except KeyboardInterrupt:
            log.info("Detenido por usuario")
            break
        except Exception as e:
            log.error(f"Error: {str(e)[:80]}")
            time.sleep(1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--monto", type=float, default=1.0)
    p.add_argument("--activo", default="EURUSD-OTC")
    a = p.parse_args()
    
    log.info("="*80)
    log.info("V3 CON AUTOIT - Escritor de Señales")
    log.info("="*80)
    
    def t_bot():
        try:
            q = conectar()
            bot(q, a.activo, a.monto)
        except Exception as e:
            log.error(f"Fatal: {e}")
    
    t = threading.Thread(target=t_bot, daemon=False)
    t.start()
    
    try:
        t.join()
    except KeyboardInterrupt:
        log.info("Interrupción del usuario")


if __name__ == "__main__":
    main()

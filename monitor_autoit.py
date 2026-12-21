"""
monitor_autoit.py - Ejecuta scripts AutoIt y valida operaciones
Lee señal.json → Ejecuta call.exe/put.exe → Valida con API → Log en CSV
"""

import argparse
import csv
import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from getpass import getpass

from iqoptionapi.stable_api import IQ_Option

CARPETA = "v3_autoit_datos"
os.makedirs(CARPETA, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(CARPETA, "monitor.log"), encoding='utf-8'),
    ],
)
log = logging.getLogger("monitor")


def conectar():
    """Conecta a IQ Option"""
    em = os.environ.get("IQ_EMAIL") or input("Email: ")
    pw = os.environ.get("IQ_PASSWORD") or getpass("Password: ")
    q = IQ_Option(em, pw)
    ok, _ = q.connect()
    if not ok:
        raise RuntimeError("No conectado")
    q.change_balance("PRACTICE")
    log.info("[OK] Conectado")
    return q


def ejecutar_autoit(lado):
    """Ejecuta script AutoIt (call.exe o put.exe)"""
    if lado == 'CALL':
        script = 'call.exe'
    else:
        script = 'put.exe'
    
    try:
        resultado = subprocess.run([script], timeout=5)
        log.info(f"AutoIt {script} ejecutado (retcode={resultado.returncode})")
        return True
    except Exception as e:
        log.error(f"Error ejecutando {script}: {e}")
        return False


def validar_operacion(iq, lado, timestamp_click):
    """Valida si la operación ganó o perdió"""
    
    for intento in range(12):  # 120 segundos máximo
        try:
            posiciones = iq.get_positions()
            
            for pos in posiciones:
                # Buscar operación reciente (dentro de 120s del click)
                ts_op = pos.get('created_at', 0)
                
                if abs(ts_op - timestamp_click) <= 120:
                    # Encontramos la operación
                    if pos.get('status') == 'closed':
                        entrada = float(pos.get('open_price', 0))
                        salida = float(pos.get('close_price', 0))
                        
                        # Validar resultado
                        if lado == 'CALL':
                            ganó = salida > entrada
                        else:
                            ganó = salida < entrada
                        
                        profit = pos.get('profit', 0)
                        
                        log.info(f"OPERACIÓN CERRADA: {lado}, entrada={entrada:.5f}, salida={salida:.5f}, {'GANÓ' if ganó else 'PERDIÓ'}, profit={profit}")
                        
                        return {
                            'lado': lado,
                            'entrada': entrada,
                            'salida': salida,
                            'ganó': ganó,
                            'profit': profit,
                        }
                    else:
                        # Aún abierta
                        log.info(f"Operación abierta ({pos['status']}), esperando... ({intento+1}/12)")
        
        except Exception as e:
            log.warning(f"Error validando: {e}")
        
        time.sleep(10)
    
    log.warning("No se encontró operación después de 120s")
    return None


def procesar_señal(iq):
    """Procesa una señal: ejecuta AutoIt y valida"""
    
    json_path = os.path.join(CARPETA, 'señal.json')
    
    if not os.path.exists(json_path):
        return False
    
    try:
        with open(json_path, 'r') as f:
            señal = json.load(f)
    except Exception as e:
        log.error(f"Error leyendo señal: {e}")
        return False
    
    if señal.get('estado') != 'esperando':
        return False
    
    # Extraer datos
    lado = señal['lado']
    dif = señal['dif']
    retro = señal['retro']
    timestamp_señal = datetime.fromisoformat(señal['timestamp']).timestamp()
    
    log.info(f"PROCESANDO SEÑAL: {lado}, dif={dif}, retro={retro}")
    
    # Ejecutar AutoIt
    if not ejecutar_autoit(lado):
        log.error("AutoIt falló, abortando operación")
        return False
    
    # Registrar timestamp del click
    timestamp_click = time.time()
    
    # Esperar a que se cierre la vela (60s)
    log.info("Esperando 60s a que cierre la vela...")
    time.sleep(60)
    
    # Validar operación
    resultado = validar_operacion(iq, lado, timestamp_click)
    
    if resultado:
        # Registrar en CSV
        csv_path = os.path.join(CARPETA, 'operaciones.csv')
        
        archivo_existe = os.path.exists(csv_path)
        with open(csv_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            if not archivo_existe:
                writer.writerow([
                    'timestamp',
                    'lado',
                    'dif',
                    'retro',
                    'entrada',
                    'salida',
                    'resultado',
                    'profit'
                ])
            
            ts_str = datetime.fromtimestamp(timestamp_click, tz=timezone.utc).isoformat()
            writer.writerow([
                ts_str,
                resultado['lado'],
                dif,
                retro,
                round(resultado['entrada'], 5),
                round(resultado['salida'], 5),
                'GANÓ' if resultado['ganó'] else 'PERDIÓ',
                round(resultado['profit'], 2),
            ])
        
        # Calcular WR
        calcular_wr(csv_path)
    
    # Marcar señal como procesada
    señal['estado'] = 'procesado'
    with open(json_path, 'w') as f:
        json.dump(señal, f)
    
    return True


def calcular_wr(csv_path):
    """Calcula y imprime WR desde el CSV"""
    try:
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            ops = list(reader)
        
        if not ops:
            return
        
        wins = sum(1 for o in ops if o['resultado'] == 'GANÓ')
        total = len(ops)
        wr = 100 * wins / total
        
        print("\n" + "="*80)
        print(f"📊 STATS: {wins}W/{total}T ({wr:.1f}% WR)")
        print("="*80 + "\n")
        
        log.info(f"STATS: {wins}W/{total}T ({wr:.1f}%)")
    
    except Exception as e:
        log.warning(f"Error calculando WR: {e}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--email", default=None)
    p.add_argument("--password", default=None)
    a = p.parse_args()
    
    log.info("="*80)
    log.info("MONITOR AUTOIT - Ejecutor y Validador de Operaciones")
    log.info("="*80)
    
    try:
        iq = conectar()
    except Exception as e:
        log.error(f"Fatal: {e}")
        return
    
    log.info("Esperando señales en señal.json...")
    log.info("Asegúrate de que v3_autoit.py esté corriendo en otra terminal")
    
    try:
        while True:
            if procesar_señal(iq):
                log.info("Operación completada, esperando siguiente señal...")
                time.sleep(5)
            else:
                time.sleep(2)
    
    except KeyboardInterrupt:
        log.info("Detenido por usuario")


if __name__ == "__main__":
    main()

# Sistema V3 + AutoIt

## 📋 Setup

### **Paso 1: Compilar scripts AutoIt**

Descargá:
- `call.au3` → Abre con AutoIt y compila a `call.exe`
- `put.au3` → Abre con AutoIt y compila a `put.exe`

**Menu en AutoIt:** Tools → Compile Script

Guarda ambos `.exe` **en la misma carpeta que los scripts Python**.

---

## 🚀 Ejecución

Necesitas **dos terminales**:

### **Terminal 1: V3 (Detector de señales)**

```bash
python analizador_fuerza_v3_autoit.py --monto 1 --activo "EURUSD-OTC"
```

**Qué hace:**
- Conecta a IQ Option
- Analiza cada vela
- Cuando detecta: dif≥50 y retro≤10
- Escribe `v3_autoit_datos/señal.json`

**Output esperado:**
```
2026-08-14 23:05:32 - INFO - [OK] Conectado
2026-08-14 23:05:33 - INFO - Sincronizado open=1.15342
2026-08-14 23:06:10 - INFO - SEÑAL ESCRITA: CALL, dif=52.1, retro=8.2
```

---

### **Terminal 2: Monitor (Ejecutor y Validador)**

```bash
python monitor_autoit.py
```

**Qué hace:**
- Lee `señal.json`
- Ejecuta `call.exe` o `put.exe` (hace el click)
- Espera 60s (cierre de vela)
- Llama API para validar: ¿ganó o perdió?
- Registra en `v3_autoit_datos/operaciones.csv`
- Calcula WR en tiempo real

**Output esperado:**
```
2026-08-14 23:06:10 - INFO - PROCESANDO SEÑAL: CALL, dif=52.1, retro=8.2
2026-08-14 23:06:12 - INFO - AutoIt call.exe ejecutado (retcode=0)
2026-08-14 23:07:10 - INFO - Esperando 60s a que cierre la vela...
2026-08-14 23:08:10 - INFO - OPERACIÓN CERRADA: CALL, entrada=1.15342, salida=1.15348, GANÓ, profit=0.60

================================================================================
📊 STATS: 1W/1T (100.0% WR)
================================================================================
```

---

## 📊 Output: CSV con Resultados

Archivo: `v3_autoit_datos/operaciones.csv`

```
timestamp,lado,dif,retro,entrada,salida,resultado,profit
2026-08-14T23:06:10+00:00,CALL,52.1,8.2,1.15342,1.15348,GANÓ,0.60
2026-08-14T23:07:05+00:00,PUT,48.5,7.1,1.15348,1.15340,GANÓ,0.60
2026-08-14T23:08:15+00:00,CALL,61.3,9.0,1.15340,1.15332,PERDIÓ,-1.00
```

El Monitor imprime WR actualizado después de cada operación:
```
📊 STATS: 2W/3T (66.7% WR)
```

---

## ⚠️ Troubleshooting

### **"AutoIt call.exe ejecutado (retcode=1)"**
- AutoIt se ejecutó pero no encontró las coordenadas
- **Solución:** Abre IQ Option, posiciona manualmente botones en pantalla
- Usa Window Spy de AutoIt para obtener nuevas coordenadas
- Edita `call.au3` y `put.au3` con nuevas coords
- Recompila

### **"No se encontró operación después de 120s"**
- API no devolvió la operación en el tiempo esperado
- **Solución:** Monitor aún registra en CSV como "DESCONOCIDO"
- Verifica log en `monitor.log` para más detalles
- Posible problema: conexión lenta, operación rechazada

### **"SEÑAL ESCRITA pero Monitor no procesa"**
- Asegúrate que Monitor esté corriendo en otra terminal
- Verifica que ambos vean la misma carpeta: `v3_autoit_datos/`

### **"Error leyendo señal.json"**
- Problema de permisos o archivo corrupto
- **Solución:** Borra `señal.json` y vuelve a empezar

---

## 🔍 Logs

Dos archivos de log:
1. **`v3_autoit_datos/v3_autoit.log`** - Señales detectadas
2. **`v3_autoit_datos/monitor.log`** - Ejecuciones y validaciones

Para debugging:
```bash
tail -f v3_autoit_datos/monitor.log
```

---

## ✅ Workflow Resumido

1. **Abre IQ Option** en navegador (EURUSD-OTC disponible)
2. **Terminal 1:** `python analizador_fuerza_v3_autoit.py ...`
3. **Terminal 2:** `python monitor_autoit.py`
4. **Observa:**
   - Terminal 1 imprime señales detectadas
   - Terminal 2 ejecuta clicks y valida
   - `operaciones.csv` se llena con resultados
   - WR se actualiza en tiempo real

---

## 📈 Métricas Esperadas

Basado en backtest (49 ops, 100% WR):
- **Win Rate:** 100% en backtest → ~70-80% en vivo (desconexiones)
- **Operaciones:** 0.33% de densidad (~1 op cada 5 min en promedio)
- **Mejor hora:** 23:00 UTC (pero todas tienen 100% en backtest)

**Threshold break-even:** 53.8%
- Cualquier WR > 53.8% es profitable
- Apuntamos a 60%+


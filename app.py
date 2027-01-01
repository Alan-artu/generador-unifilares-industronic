import os
import io
import re
import json
import zlib
import math
import zipfile
from pathlib import Path
from datetime import datetime

import streamlit as st
import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy, ColorPolicy
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.backends.backend_pdf import PdfPages

# Fallback seguro si la versión instalada de Streamlit no soporta st.fragment
if hasattr(st, "fragment"):
    fragmento_ui = st.fragment
elif hasattr(st, "experimental_fragment"):
    fragmento_ui = st.experimental_fragment
else:
    def fragmento_ui(func):
        return func

# ==========================================
#   BASE DE DATOS TÉCNICA (CALIBRES Y NOM)
# ==========================================
TABLA_FASE_NEUTRO = [
    ("14 AWG", 35), ("12 AWG", 40), ("10 AWG", 55), ("8 AWG", 80),
    ("6 AWG", 105), ("4 AWG", 140), ("2 AWG", 190), ("1/0 AWG", 260),
    ("2/0 AWG", 300), ("3/0 AWG", 350), ("4/0 AWG", 405),
    ("250 KCMIL", 455), ("300 KCMIL", 505), ("350 KCMIL", 570),
    ("400 KCMIL", 615), ("500 KCMIL", 700)
]

# --- NUEVAS TABLAS 75°C PARA CÁLCULO MULTIVOLTAJE ---
TABLA_FASE_CHAROLA_75 = [
    ("14 AWG", 20), ("12 AWG", 25), ("10 AWG", 35), ("8 AWG", 50),
    ("6 AWG", 65), ("4 AWG", 85), ("2 AWG", 115),
    ("1/0 AWG", 150), ("2/0 AWG", 175), ("3/0 AWG", 200),
    ("4/0 AWG", 230), ("250 KCMIL", 255), ("300 KCMIL", 285), 
    ("350 KCMIL", 310), ("400 KCMIL", 335), ("500 KCMIL", 380)
]

TABLA_FASE_LIBRE_75 = [
    ("14 AWG", 30), ("12 AWG", 35), ("10 AWG", 50), ("8 AWG", 70),
    ("6 AWG", 95), ("4 AWG", 125), ("2 AWG", 170),
    ("1/0 AWG", 230), ("2/0 AWG", 265), ("3/0 AWG", 310),
    ("4/0 AWG", 360), ("250 KCMIL", 405), ("300 KCMIL", 445), 
    ("350 KCMIL", 505), ("400 KCMIL", 545), ("500 KCMIL", 620)
]

TABLA_TIERRA = [
    ("14 AWG", 15), ("12 AWG", 20), ("10 AWG", 60), ("8 AWG", 100),
    ("6 AWG", 200), ("4 AWG", 300), ("2 AWG", 500), 
    ("1/0 AWG", 800), ("2/0 AWG", 1000), ("3/0 AWG", 1200), 
    ("4/0 AWG", 1600), ("250 KCMIL", 2000), ("350 KCMIL", 2500), 
    ("400 KCMIL", 3000), ("500 KCMIL", 4000)
]
VOLTAJES_ESTRELLA = ["110/190V", "115/200V", "120/208V", "127/220V", "139/240V", "220/380V", "230/400V", "254/440V", "265/460V", "266/460V", "277/480V"]
VOLTAJES_DELTA = ["208D", "220D", "380D", "400D", "440D", "460D", "480D"]
TODOS_LOS_VOLTAJES = VOLTAJES_ESTRELLA + VOLTAJES_DELTA

CAPACIDADES_UPS = ["10 KVA", "15 KVA", "20 KVA", "30 KVA", "40 KVA", "50 KVA", "60 KVA", "80 KVA", "100 KVA", "120 KVA", "140 KVA", "150 KVA", "160 KVA", "200 KVA", "250 KVA", "300 KVA", "400 KVA", "500 KVA", "600 KVA", "800 KVA", "1000 KVA", "1200 KVA"]
CAPACIDADES_UPS_LIBRES = {50, 150, 250}

CATALOGO_VOLTAJES_NATIVOS_UPS = {
    ("M1", 10): ["120/208V", "127/220V"],
    ("M1", 15): ["120/208V", "127/220V"],
    ("M1", 20): ["120/208V", "127/220V"],
    ("M1", 30): ["120/208V", "127/220V"],
    ("M1", 40): ["230/400V"],
    ("M1", 60): ["120/208V", "127/220V", "230/400V"],
    ("M1", 80): ["120/208V", "127/220V", "230/400V"],
    ("M1", 100): ["120/208V", "127/220V", "230/400V"],
    ("M1", 120): ["230/400V"],
    ("M1", 160): ["230/400V"],
    ("M1", 200): ["230/400V"],
    ("HF", 300): ["230/400V"],
    ("HF", 400): ["230/400V"],
    ("HF", 500): ["230/400V"],
    ("HF", 600): ["230/400V"],
    ("HF", 800): ["230/400V"],
    ("HF", 1000): ["230/400V"],
    ("HF", 1200): ["230/400V"],
    ("N1", 300): ["277/480V"],
    ("N1", 400): ["277/480V"],
    ("N1", 500): ["277/480V"],
    ("N1", 600): ["277/480V"],
    ("N1", 800): ["277/480V"],
    ("N1", 1000): ["277/480V"],
    ("N1", 1200): ["277/480V"],
    ("R1", 80): ["230/400V"],
    ("R1", 120): ["230/400V"],
    ("R1", 200): ["230/400V"],
    ("MR1", 20): ["120/208V", "127/220V"],
    ("MR1", 40): ["120/208V", "127/220V"],
    ("MR1", 60): ["120/208V", "127/220V"],
    ("MR1", 80): ["120/208V", "127/220V"],
    ("MR1", 100): ["120/208V", "127/220V"],
    ("MR1", 120): ["120/208V", "127/220V"],
    ("MR1", 140): ["120/208V", "127/220V"],
}


def _extraer_v_ll_num(voltaje_str: str) -> float:
    try:
        return float(str(voltaje_str).split("/")[-1].replace("D", "").replace("V", "").strip())
    except Exception:
        return 220.0


def obtener_familias_ups_por_kva(kva_num: int, es_cap_libre: bool = False) -> list:
    todas = ["M1", "N1", "R1", "MR1", "HF"]
    if es_cap_libre or kva_num in CAPACIDADES_UPS_LIBRES:
        return todas
    validas = [f for f in todas if (f, kva_num) in CATALOGO_VOLTAJES_NATIVOS_UPS]
    return validas if validas else todas


def resolver_config_nativa_ups(familia: str, kva_num: int, v_in_req: str, v_out_req: str, es_cap_libre: bool = False) -> dict:
    if es_cap_libre or kva_num in CAPACIDADES_UPS_LIBRES or (familia, kva_num) not in CATALOGO_VOLTAJES_NATIVOS_UPS:
        return {
            "activo": False,
            "v_nativo": None,
            "nativos_disponibles": [],
            "req_trafo_in": False,
            "tipo_trafo_in": "AT (Autotransformador)",
            "forzar_ta_in": False,
            "req_trafo_out": False,
            "tipo_trafo_out": "AT (Autotransformador)",
            "forzar_ta_out": False,
        }

    nativos = CATALOGO_VOLTAJES_NATIVOS_UPS[(familia, kva_num)]
    v_ll_in = _extraer_v_ll_num(v_in_req)
    v_ll_out = _extraer_v_ll_num(v_out_req)

    if len(nativos) == 1:
        v_nativo = nativos[0]
    elif "230/400V" in nativos and (v_ll_in >= 380.0 or v_ll_out >= 380.0):
        # Si cualquiera de los extremos solicita 220/380V, 230/400V, 254/440V, 265/460V, 277/480V o Deltas >= 380D,
        # el equipo trabaja obligatoriamente con el chasis nativo 230/400V.
        v_nativo = "230/400V"
    else:
        # En baja tensión opera nativo en 120/208V o 127/220V; para 110/190V, 115/200V y 139/240V usa base 127/220V + AT.
        if v_in_req == "120/208V" and v_out_req == "120/208V":
            v_nativo = "120/208V"
        elif v_in_req == "208D" and v_out_req in ("208D", "120/208V"):
            v_nativo = "120/208V"
        elif v_out_req == "208D" and v_in_req == "120/208V":
            v_nativo = "120/208V"
        elif v_in_req in ("120/208V", "208D") and v_out_req not in ("127/220V", "110/190V", "115/200V", "139/240V", "220D"):
            v_nativo = "120/208V"
        elif v_out_req in ("120/208V", "208D") and v_in_req not in ("127/220V", "110/190V", "115/200V", "139/240V", "220D"):
            v_nativo = "120/208V"
        else:
            v_nativo = "127/220V"

    es_delta_in = "D" in str(v_in_req).upper()
    es_delta_out = "D" in str(v_out_req).upper()

    return {
        "activo": True,
        "v_nativo": v_nativo,
        "nativos_disponibles": nativos,
        "req_trafo_in": v_in_req != v_nativo,
        "tipo_trafo_in": "TA (Transformador de Aislamiento)" if es_delta_in else "AT (Autotransformador)",
        "forzar_ta_in": es_delta_in,
        "req_trafo_out": v_out_req != v_nativo,
        "tipo_trafo_out": "TA (Transformador de Aislamiento)" if es_delta_out else "AT (Autotransformador)",
        "forzar_ta_out": es_delta_out,
    }
CAPACIDADES_CFR = ["10 KVA", "15 KVA", "20 KVA", "30 KVA", "40 KVA", "60 KVA", "80 KVA", "100 KVA", "120 KVA", "160 KVA", "180 KVA", "200 KVA", "300 KVA", "400 KVA", "500 KVA", "600 KVA", "800 KVA", "1000 KVA"]
CAPACIDADES_AMCR = ["6 KVA", "10 KVA", "15 KVA", "20 KVA", "30 KVA", "45 KVA", "60 KVA", "80 KVA", "100 KVA", "150 KVA", "200 KVA", "300 KVA", "400 KVA", "500 KVA", "800 KVA", "1000 KVA"]

# --- NUEVOS EQUIPOS (FILTROS ACTIVOS) ---
CAPACIDADES_FAA_L = ["90", "180", "270", "360", "450"]
CAPACIDADES_FAA_H = ["120", "240", "360", "480", "600"]
CAPACIDADES_CRFA_L = ["35", "70", "105", "140", "175"]
CAPACIDADES_CRFA_H = ["100", "200", "300", "400", "500"]

# ==========================================
#   VARIABLES DE AJUSTE GEOMÉTRICO
# ==========================================
FACTOR_HOLGURA_MARCO = 1.15  
COORD_X_INICIO_TABLA = 19.13   
COORD_Y_INICIO_TABLA = 395.78   
TABLA_ANCHO_TOTAL = 186.3     
TABLA_ANCHO_COL_1 = 15.0       
TABLA_ALTO_RENGLON = 8.0       
TABLA_TAMANO_TEXTO = 3.5

COORD_X_CAJETIN_NUMERO = 509.31  
COORD_Y_CAJETIN_NUMERO = 28.0   
COORD_X_CAJETIN_NUMERO_TOP = 50.7988   
COORD_Y_CAJETIN_NUMERO_TOP = 419.6769  
TAMANO_TEXTO_NUMERO = 4.5       

COORD_X_CAJETIN_NOMBRE = 441.0  
COORD_Y_CAJETIN_NOMBRE = 38  
COORD_X_CAJETIN_DIBUJO = 324.54  
COORD_Y_CAJETIN_DIBUJO = 37.92   
COORD_X_CAJETIN_FECH_D = 349.69  
COORD_Y_CAJETIN_FECH_D = 37.92   
COORD_X_CAJETIN_REVISO = 324.54  
COORD_Y_CAJETIN_REVISO = 29.72   
COORD_X_CAJETIN_FECH_R = 349.69  
COORD_Y_CAJETIN_FECH_R = 29.72   
COORD_X_CAJETIN_APROBO = 324.54  
COORD_Y_CAJETIN_APROBO = 21.52    
COORD_X_CAJETIN_FECH_A = 349.69  
COORD_Y_CAJETIN_FECH_A = 21.52    
TAMANO_TEXTO_FIRMAS = 2.8

# --- COORDENADAS EXACTAS DE REVISIÓN (EXTRAÍDAS DE MARCO_INDUSTRONIC.DXF) ---
COORD_X_CAJETIN_REV = 544.11          # Centro casilla REVISIÓN inferior derecha [538.71, 549.51]
COORD_Y_CAJETIN_REV = 27.60
COORD_X_CAJETIN_REV_TOP = 15.55       # Centro casilla REVISIÓN superior izquierda invertida [10.00, 21.10]
COORD_Y_CAJETIN_REV_TOP = 419.6769
TAMANO_TEXTO_REV = 4.5

COORD_X_HIST_REV_AUTOR = 392.16       # Centro columna autor de revisión [381.42, 402.91]
COORD_X_HIST_REV_FECHA = 425.63       # Centro columna fecha de revisión [413.09, 438.16]
TAMANO_TEXTO_HIST_REV  = 2.35
RADIO_CIRCULO_REV      = 1.45

# Centros exactos de las filas A -> F (apiladas de abajo hacia arriba en el marco)
MAPA_FILAS_REVISION_MARCO = {
    "A": {"y_celda": 18.3024, "centro_circulo": (375.118, 18.3024)},
    "B": {"y_celda": 22.2907, "centro_circulo": (375.158, 22.3875)},
    "C": {"y_celda": 26.2789, "centro_circulo": (375.118, 26.5693)},
    "D": {"y_celda": 30.2671, "centro_circulo": (375.123, 30.4584)},
    "E": {"y_celda": 34.2554, "centro_circulo": (375.118, 34.1586)},
    "F": {"y_celda": 38.2436, "centro_circulo": (375.123, 38.0500)},
}

ESPACIO_BREAKER_PRINCIPAL = 18.17  
ESPACIO_BREAKER_CARGA = 18.17      
ALTO_UPS = 130.00       
ALTO_BPE = 152.84 
SEPARACION_UPS_BPE = 7.68 
ALTO_SPV = 40.00
ALTO_FAP = 33.68 
ESPACIO_PARALELO = 141.99 
ALTO_GAB_CONEXION = 122.36 
ALTO_CONEXION_DIRECTA = 68  #----------
ALTO_GAB_PARALELO_STD = -59.37   
ALTO_GAB_PARALELO_TRAFO = 0  
SEPARACION_UPS_GABPAR = 185.28 
OFFSET_X_TEXTO_IND = 0.0    
OFFSET_Y_TEXTO_IND = 30.0   
ALTO_TRAFO_EXTERNO = 68.83
DISTANCIA_X_BAT = 60    
DISTANCIA_Y_BAT = 61.56 
CABLE_SALIDA = 30.00    
TAMANO_TEXTO = 5
TAMANO_TITULO = 6
SEPARACION_TEXTO_X = 12  
CARPETA_BLOQUES = "bloques/"
SEPARACION_CONEXION_A_TRAFO = 40 #  -------------
SEPARACION_TRAFO_A_UPS = -70.0 # ---------- 
OFFSET_X_CHASIS = 39.4691  
OFFSET_Y_CHASIS = 14.16   

# --- VARIABLE EXCLUSIVA PARA CENTRAR DIAGRAMAS MULTIVOLTAJE ---
# Si el dibujo queda muy a la derecha, disminuye el valor (ej. -25, -30, -35).
# Si queda muy a la izquierda, auméntalo hacia 0 (ej. -15, -10, 0).
OFFSET_X_CENTRADO_MULTIVOLTAJE = -80.0

# ==========================================
#   AJUSTE MANUAL DE GLOBOS
# ==========================================
OFFSET_GLOBO_SPV               = (-98, -27)
OFFSET_GLOBO_ENTRADA_PRINCIPAL = (0, 25)   
OFFSET_GLOBO_ENTRADA_UPS_IND   = (-15, -20)  
OFFSET_GLOBO_ENTRADA_UPS_PAR   = (-15, 9)   
OFFSET_GLOBO_GABCONX           = (-60, -47)  
OFFSET_GLOBO_BPE               = (-177, -47)  
OFFSET_GLOBO_UPS               = (13, -18)  
OFFSET_GLOBO_BATERIAS          = (-20, -40)   
OFFSET_GLOBO_SALIDA_UPS        = (-15, -15)  
OFFSET_GLOBO_GABPAR_STD        = (-60, 105)   
OFFSET_GLOBO_GABPAR_TRAFO      = (-60, 80)  
OFFSET_GLOBO_FILTRO            = (-22, -15)  
OFFSET_GLOBO_SALIDA_FINAL      = (0, -40)   

# ==========================================
#   MOTOR DE CÁLCULO DE INGENIERÍA MEJORADO
# ==========================================
@st.cache_data(show_spinner=False)
def obtener_familia_voltajes(voltaje_str):
    v_str = voltaje_str.upper()
    es_delta = "D" in v_str

    if any(v in v_str for v in ["254", "440", "266", "460", "277", "480"]):
        return ["440D", "460D", "480D"] if es_delta else ["254/440V", "266/460V", "277/480V"]
    elif any(v in v_str for v in ["220", "380", "230", "400"]):
        return ["380D", "400D"] if es_delta else ["220/380V", "230/400V"]
    elif any(v in v_str for v in ["115", "200", "120", "208", "127", "220", "139", "240"]):
        return ["208D", "220D"] if es_delta else ["115/200V", "120/208V", "127/220V"]

    return [voltaje_str]

@st.cache_data(show_spinner=False)
def calcular_ingenieria_pura(kva_total, voltaje_str, es_entrada=False, tipo_eq="UPS", tipo_instalacion="Defecto"):
    v_ll = float(voltaje_str.split("/")[-1].replace("D", "").replace("V", "").strip())
    corriente = (kva_total * 1000) / (math.sqrt(3) * v_ll)

    if es_entrada and tipo_eq == "UPS":
        corriente *= 1.25
    proteccion = math.ceil(corriente / 10) * 10

    tabla_fase = TABLA_FASE_CHAROLA_75 if tipo_instalacion == "Charola" else (TABLA_FASE_LIBRE_75 if tipo_instalacion == "Libre" else TABLA_FASE_NEUTRO)
    max_amp = tabla_fase[-1][1]

    num_conductores = math.ceil(proteccion / max_amp) if proteccion >= max_amp else 1
    if (max_amp * num_conductores) <= proteccion:
        num_conductores += 1
    proteccion_fase_por_hilo = proteccion / num_conductores

    calibre_fase = tabla_fase[-1][0]
    for awg, amp in tabla_fase:
        if amp > proteccion_fase_por_hilo:
            calibre_fase = awg
            break

    num_conductores_tierra = math.ceil(proteccion / 4000) if proteccion > 4000 else 1
    if (4000 * num_conductores_tierra) <= proteccion:
        num_conductores_tierra += 1
    proteccion_tierra_por_hilo = proteccion / num_conductores_tierra

    calibre_tierra = "500 KCMIL"
    for awg, amp in TABLA_TIERRA:
        if amp > proteccion_tierra_por_hilo:
            calibre_tierra = awg
            break

    return {
        "corriente": round(corriente, 2),
        "proteccion": int(proteccion),
        "calibre_fase": calibre_fase,
        "hilos_fase": num_conductores,
        "calibre_neutro": calibre_fase,
        "hilos_neutro": num_conductores,
        "tierra": calibre_tierra,
        "hilos_tierra": num_conductores_tierra,
        "kva_sistema": kva_total,
    }

@st.cache_data(show_spinner=False)
def calcular_ingenieria_filtros(capacidad_str, voltaje_str, tipo_eq, tipo_instalacion="Defecto"):
    v_ll = float(voltaje_str.split("/")[-1].replace("D", "").replace("V", "").strip())
    capacidad_num = float(capacidad_str)

    corriente_base = (capacidad_num * 1000) / (math.sqrt(3) * v_ll) if tipo_eq == "CR FA" else capacidad_num
    corriente_fase = corriente_base * 1.25
    proteccion = math.ceil(corriente_fase / 10) * 10
    corriente_neutro = corriente_fase * 2 if tipo_eq == "FAA" else corriente_fase

    tabla_fase = TABLA_FASE_CHAROLA_75 if tipo_instalacion == "Charola" else (TABLA_FASE_LIBRE_75 if tipo_instalacion == "Libre" else TABLA_FASE_NEUTRO)
    max_amp = tabla_fase[-1][1]

    num_conductores_fase = math.ceil(proteccion / max_amp) if proteccion >= max_amp else 1
    if (max_amp * num_conductores_fase) <= proteccion:
        num_conductores_fase += 1
    amp_por_hilo_fase = proteccion / num_conductores_fase

    calibre_fase = tabla_fase[-1][0]
    for awg, amp in tabla_fase:
        if amp > amp_por_hilo_fase:
            calibre_fase = awg
            break

    prot_req_neutro = proteccion * 2 if tipo_eq == "FAA" else proteccion
    num_conductores_neutro = math.ceil(prot_req_neutro / max_amp) if prot_req_neutro >= max_amp else 1
    if (max_amp * num_conductores_neutro) <= prot_req_neutro:
        num_conductores_neutro += 1
    amp_por_hilo_neutro = prot_req_neutro / num_conductores_neutro

    calibre_neutro = tabla_fase[-1][0]
    for awg, amp in tabla_fase:
        if amp > amp_por_hilo_neutro:
            calibre_neutro = awg
            break

    num_conductores_tierra = math.ceil(proteccion / 4000) if proteccion > 4000 else 1
    if (4000 * num_conductores_tierra) <= proteccion:
        num_conductores_tierra += 1
    amp_por_hilo_tierra = proteccion / num_conductores_tierra

    calibre_tierra = "500 KCMIL"
    for awg, amp in TABLA_TIERRA:
        if amp > amp_por_hilo_tierra:
            calibre_tierra = awg
            break

    return {
        "corriente": round(corriente_base, 2),
        "corriente_fase": round(corriente_fase, 2),
        "corriente_neutro": round(corriente_neutro, 2),
        "proteccion": int(proteccion),
        "calibre_fase": calibre_fase,
        "hilos_fase": num_conductores_fase,
        "calibre_neutro": calibre_neutro,
        "hilos_neutro": num_conductores_neutro,
        "tierra": calibre_tierra,
        "hilos_tierra": num_conductores_tierra,
    }

@st.cache_data(show_spinner=False)
def calcular_ingenieria_trafo_puro(kva_total, voltaje_str, tipo_instalacion="Defecto"):
    v_ll = float(voltaje_str.split("/")[-1].replace("D", "").replace("V", "").strip())
    corriente = (kva_total * 1000) / (math.sqrt(3) * v_ll)
    proteccion = math.ceil(corriente / 10) * 10

    tabla_fase = TABLA_FASE_CHAROLA_75 if tipo_instalacion == "Charola" else (TABLA_FASE_LIBRE_75 if tipo_instalacion == "Libre" else TABLA_FASE_NEUTRO)
    max_amp = tabla_fase[-1][1]

    num_conductores = math.ceil(proteccion / max_amp) if proteccion >= max_amp else 1
    if (max_amp * num_conductores) <= proteccion:
        num_conductores += 1
    amp_por_hilo = proteccion / num_conductores

    calibre_fase = tabla_fase[-1][0]
    for awg, amp in tabla_fase:
        if amp > amp_por_hilo:
            calibre_fase = awg
            break

    num_tierra = math.ceil(proteccion / 4000) if proteccion > 4000 else 1
    if (4000 * num_tierra) <= proteccion:
        num_tierra += 1
    amp_tierra = proteccion / num_tierra

    calibre_tierra = "500 KCMIL"
    for awg, amp in TABLA_TIERRA:
        if amp > amp_tierra:
            calibre_tierra = awg
            break

    return {
        "corriente": round(corriente, 2),
        "proteccion": int(proteccion),
        "calibre_fase": calibre_fase,
        "hilos_fase": num_conductores,
        "calibre_neutro": calibre_fase,
        "hilos_neutro": num_conductores,
        "tierra": calibre_tierra,
        "hilos_tierra": num_tierra,
    }

@st.cache_data(show_spinner=False)
def obtener_modelo_filtro(tipo_filtro, kva):
    if tipo_filtro == "FAP":
        modelos = [30, 45, 50, 100, 150, 200, 300, 500]
        for mod in modelos:
            if mod >= kva:
                return f"FAP-IND 53{mod}"
        return f"FAP-IND 53{modelos[-1]}"
    elif tipo_filtro == "FAPA":
        modelos = [50, 100, 200, 300, 400, 500, 600, 800, 900, 1000]
        for mod in modelos:
            if mod >= kva:
                return f"FAPA-IND 53{mod}"
        return f"FAPA-IND 53{modelos[-1]}"
    return ""


# ==========================================
#   CONTROL DE REVISIONES (.JSON) Y MIGRACIÓN (.PDF / .DWG / .DXF)
# ==========================================
ORDEN_REVISIONES = ["0"] + [chr(c) for c in range(ord("A"), ord("Z") + 1)]


def calcular_siguiente_revision(rev_actual: str) -> str:
    rev = (rev_actual or "").strip().upper()
    if not rev or rev == "0":
        return "A"
    if len(rev) == 1 and "A" <= rev <= "Y":
        return chr(ord(rev) + 1)
    return "A"


def separar_nombre_y_revision(nombre_archivo_o_texto: str):
    """
    Separa número de diagrama, nombre base limpio (sin extensión ni sufijo REV)
    y detecta la revisión previa del archivo para sugerir la siguiente.
    """
    limpio = (nombre_archivo_o_texto or "").strip()
    limpio = os.path.basename(limpio)
    limpio = re.sub(r"\.(pdf|dwg|dxf|json|zip)$", "", limpio, flags=re.IGNORECASE).strip()

    rev_detectada = "0"
    patron_rev = re.compile(r"[\s_-]*[\(\[]?\bREV(?:ISI[OÓ]N)?\.?\s*[-_:]?\s*([0-9A-Z]{1,2})[\)\]]?\s*$", re.IGNORECASE)
    m_rev = patron_rev.search(limpio)
    if m_rev:
        rev_detectada = m_rev.group(1).upper()
        limpio = limpio[:m_rev.start()].strip()

    numero_diag = None
    m_num = re.match(r"^(\d{5,7})[\s_-]+(.*)$", limpio)
    if m_num:
        numero_diag = m_num.group(1)
        nombre_base = m_num.group(2).strip()
    else:
        nombre_base = limpio

    return {
        "numero_diagrama": numero_diag,
        "nombre_base": nombre_base,
        "rev_detectada": rev_detectada,
        "rev_sugerida": calcular_siguiente_revision(rev_detectada),
    }


def construir_nombre_entrega(numero_diag: str, titulo_base: str, revision: str) -> str:
    """Construye el nombre final de archivo agregando ' REV X' (sin punto) cuando la revisión no es 0."""
    num = (numero_diag or "000000").strip()
    base = (titulo_base or "").strip()
    rev = (revision or "0").strip().upper()
    prefijo = f"{num} {base}".strip() if num else base
    if rev and rev != "0":
        return f"{prefijo} REV {rev}"
    return prefijo


def _normalizar_voltaje_texto(v_crudo: str):
    if not v_crudo:
        return None
    v = v_crudo.upper().replace("VCA", "").replace("VAC", "").replace(" ", "").strip()
    v = v.replace("-", "/")
    if v.endswith("D"):
        return v if v in VOLTAJES_DELTA else None
    if "/" in v:
        if not v.endswith("V"):
            v += "V"
        return v if v in VOLTAJES_ESTRELLA else None
    num_solo = v.replace("V", "")
    for cand in VOLTAJES_ESTRELLA:
        if cand.endswith(f"/{num_solo}V"):
            return cand
    return None


PALABRAS_EXCLUIDAS_INICIALES = {
    "UPS", "CFR", "AMCR", "KVA", "KVAR", "AMP", "AMPS", "AWG", "VCA", "VAC", "VDC", "VCD",
    "NOM", "IND", "BPE", "SPV", "FAP", "FAPA", "FAA", "CRFA", "GABPAR", "GABCONX", "CHASIS",
    "HOJA", "FECHA", "FECH", "REV", "CANT", "MARCA", "MCA", "MOD", "CARGA", "NOTAS", "NOTA",
    "FASE", "FASES", "LNT", "LLNT", "BUS", "BAT", "BBIL", "PTO", "RED", "DEL", "LOS", "LAS",
    "POR", "CON", "SIN", "PARA", "UNA", "UNO", "DOS", "TRES", "MAS", "SON", "SOLO", "COMO",
    "CASO", "USAR", "VALOR", "TIPO", "AIRE", "LIBRE", "DUCTO", "TABLA", "TABLAS", "SEDE",
    "MTS", "FT", "MAX", "MIN", "EST", "EXT", "INT", "OUT", "TOP", "BOT", "BLK", "TXT",
    "ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC",
    "JAN", "APR", "AUG", "DEC", "DIBUJO", "DIB", "REVISO", "APROBO", "CAMBIO", "NOMBRE",
    "ESCALA", "NUMERO", "TAMANO", "NORTEC", "KALOS", "MEXICO", "MIGUEL", "ALEMAN", "BODEGA",
    "USA", "PIE", "IND", "TOLERANCIAS", "GENERALES", "ANGULARES", "PANDURA", "ACABADOS",
    "RADIOS", "MATERIAL", "REFERENCIA", "REGISTRO", "REVISION", "REVISIONES", "DIAGRAMA",
    "UNIFILAR", "ENTRADA", "SALIDA", "VOLTAJE", "CORRIENTE", "PROTECCION", "CABLE", "CABLES",
    "CAL", "NEUTRO", "TIERRA", "USUARIO", "INCLUIDO", "BANCO", "BATERIAS", "LITIO", "EXTERNO",
    "INTERNO", "PARALELO", "SISTEMA", "TOTAL", "CAPACIDAD", "FILTRO", "ACTIVO", "LINEAL",
    "CENTRO", "DATOS", "MAYOR", "MENOR", "SEGUN", "TIEMPO", "RESPALDO", "ENTRE", "BASADO",
    "AMBIENTE", "CERCANO", "INDICADO", "DONAS", "LADO", "POSIBLE", "COLOCAR", "VERIFIQUE",
    "CONEXION", "CORRECTA", "ESTE", "CAUSAR", "DANOS", "EQUIPO", "PARQUE", "COLONIA",
    "JARDINES", "VICTORIA", "GUADALUPE", "KCMIL", "MCM", "PROT", "ENT", "SAL", "TENSION",
}

PATRON_FECHA_CAJETIN = re.compile(
    r"(?<![A-Z0-9])(?:"
    r"\d{1,2}[/\-\.](?:0?[1-9]|1[0-2])[/\-\.](?:20(?:0\d|1\d|2\d|3[0-5])|(?:0\d|1\d|2\d|3[0-5]))"
    r"|\d{1,2}[/\-\.\s](?:ENE|FEB|MAR|ABR|MAY|JUN|JUL|AGO|SEP|OCT|NOV|DIC|JAN|APR|AUG|DEC)[/\-\.\s](?:20\d{2}|\d{2})"
    r"|(?:0?[1-9]|1[0-2])[/\-\.](?:20(?:0\d|1\d|2\d|3[0-5])|(?:0\d|1\d|2\d|3[0-5]))"
    r"|(?:ENE|FEB|MAR|ABR|MAY|JUN|JUL|AGO|SEP|OCT|NOV|DIC|JAN|APR|AUG|DEC)[/\-\.\s]?(?:20(?:0\d|1\d|2\d|3[0-5])|(?:0\d|1\d|2\d|3[0-5]))"
    r"|(?:20(?:0\d|1\d|2\d|3[0-5]))[/\-\.](?:0?[1-9]|1[0-2])(?:[/\-\.]\d{1,2})?"
    r")(?![A-Z0-9])",
    re.IGNORECASE,
)

MAPA_NOMBRES_GLIFOS_PDF = {
    "space": " ", "slash": "/", "hyphen": "-", "minus": "-", "endash": "-", "period": ".",
    "comma": ",", "colon": ":", "semicolon": ";", "parenleft": "(", "parenright": ")",
    "plus": "+", "equal": "=", "underscore": "_", "degree": "°",
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "Aacute": "Á", "Eacute": "É", "Iacute": "Í", "Oacute": "Ó", "Uacute": "Ú", "Ntilde": "Ñ",
    "aacute": "á", "eacute": "é", "iacute": "í", "oacute": "ó", "uacute": "ú", "ntilde": "ñ",
}


def _limpiar_fecha_extraida(fecha_raw: str) -> str:
    f = re.sub(r"\s+", "", (fecha_raw or "").strip().upper()).rstrip("-.")
    f = f.replace(".", "/")
    mapa_mes = {
        "ENE": "01", "JAN": "01", "FEB": "02", "MAR": "03", "ABR": "04", "APR": "04",
        "MAY": "05", "JUN": "06", "JUL": "07", "AGO": "08", "AUG": "08", "SEP": "09",
        "OCT": "10", "NOV": "11", "DIC": "12", "DEC": "12",
    }
    m_mes_pegado = re.match(r"^([A-Z]{3})[/\-]?(\d{2,4})$", f)
    if m_mes_pegado and m_mes_pegado.group(1) in mapa_mes:
        return f"{m_mes_pegado.group(1)}-{m_mes_pegado.group(2)[-2:]}"

    m_dd_mmm_yy = re.match(r"^\d{1,2}[/\-]([A-Z]{3})[/\-](\d{2,4})$", f)
    if m_dd_mmm_yy and m_dd_mmm_yy.group(1) in mapa_mes:
        return f"{mapa_mes[m_dd_mmm_yy.group(1)]}/{m_dd_mmm_yy.group(2)[-2:]}"

    m_yyyy_mm = re.match(r"^(20\d{2})[/\-](\d{1,2})(?:[/\-]\d{1,2})?$", f)
    if m_yyyy_mm:
        return f"{int(m_yyyy_mm.group(2)):02d}/{m_yyyy_mm.group(1)[-2:]}"

    m_dd_mm_yy = re.match(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{2,4})$", f)
    if m_dd_mm_yy:
        return f"{int(m_dd_mm_yy.group(2)):02d}/{m_dd_mm_yy.group(3)[-2:]}"

    m_mm_yy = re.match(r"^(\d{1,2})[/\-](\d{2,4})$", f)
    if m_mm_yy:
        return f"{int(m_mm_yy.group(1)):02d}/{m_mm_yy.group(2)[-2:]}"

    return f[:8]


def _normalizar_candidato_inicial(token: str) -> str:
    t = (token or "").strip().upper()
    # Si viene con puntos tipo "J.C.T.F.", los compactamos a "JCTF"
    if re.match(r"^(?:[A-Z]\.){2,5}[A-Z]?$", t):
        t = t.replace(".", "")
    return t.strip(".:;,()[]")


def _es_inicial_valida(token: str) -> bool:
    t = _normalizar_candidato_inicial(token)
    if not re.match(r"^[A-Z]{2,5}$", t):
        return False
    if t in PALABRAS_EXCLUIDAS_INICIALES:
        return False
    return True


def _decodificar_literal_pdf(raw_b: bytes) -> str:
    if not raw_b:
        return ""
    # Quitar continuaciones de línea con backslash
    b_proc = re.sub(rb"\\\r?\n", b"", raw_b)
    out = bytearray()
    i = 0
    n = len(b_proc)
    mapa_esc = {
        ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8,
        ord("f"): 12, ord("("): 40, ord(")"): 41, ord("\\"): 92,
    }
    while i < n:
        ch = b_proc[i]
        if ch == 92 and i + 1 < n:
            nxt = b_proc[i + 1]
            if 48 <= nxt <= 55:
                oct_s = bytes([nxt])
                i += 2
                for _ in range(2):
                    if i < n and 48 <= b_proc[i] <= 55:
                        oct_s += bytes([b_proc[i]])
                        i += 1
                    else:
                        break
                out.append(int(oct_s, 8) & 0xFF)
                continue
            out.append(mapa_esc.get(nxt, nxt))
            i += 2
        else:
            out.append(ch)
            i += 1

    datos = bytes(out)
    if datos.startswith(b"\xfe\xff"):
        return datos[2:].decode("utf-16-be", errors="ignore").strip()
    if datos.startswith(b"\xff\xfe"):
        return datos[2:].decode("utf-16-le", errors="ignore").strip()
    return datos.decode("latin-1", errors="ignore").strip()


def _aplicar_mapa_fuente_bytes(datos: bytes, font_info: dict) -> str:
    if not datos:
        return ""
    if font_info:
        cmap = font_info.get("cmap")
        key_bytes = font_info.get("key_bytes", 1)
        diff = font_info.get("diff")
        if cmap:
            chars = []
            paso = 2 if (key_bytes == 2 and len(datos) >= 2) else 1
            for i in range(0, len(datos), paso):
                trozo = datos[i:i + paso]
                code = int.from_bytes(trozo, "big")
                if code in cmap:
                    chars.append(cmap[code])
                elif paso == 1 and diff and code in diff:
                    chars.append(diff[code])
                elif 32 <= code <= 255:
                    chars.append(chr(code))
            return "".join(chars)
        if diff:
            return "".join(diff.get(b_val, chr(b_val) if 32 <= b_val <= 255 else "") for b_val in datos)

    if datos.startswith(b"\xfe\xff"):
        return datos[2:].decode("utf-16-be", errors="ignore")
    if len(datos) >= 2 and len(datos) % 2 == 0 and all(datos[k] == 0 for k in range(0, len(datos), 2)):
        return datos.decode("utf-16-be", errors="ignore")
    return datos.decode("latin-1", errors="ignore")


def _decodificar_hex_pdf(hex_b: bytes, font_info: dict = None) -> str:
    limpio = re.sub(rb"\s+", b"", hex_b)
    if not limpio:
        return ""
    if len(limpio) % 2 == 1:
        limpio += b"0"
    try:
        datos = bytes.fromhex(limpio.decode("ascii", errors="ignore"))
    except Exception:
        return ""
    return _aplicar_mapa_fuente_bytes(datos, font_info).strip()


def _parsear_tounicode_cmap(stream_b: bytes) -> dict:
    texto = stream_b.decode("latin-1", errors="ignore")
    cmap = {}
    key_bytes = 1

    for bloque in re.findall(r"beginbfchar(.*?)endbfchar", texto, re.DOTALL):
        for m in re.finditer(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", bloque):
            s_hex, d_hex = m.group(1), m.group(2)
            if len(s_hex) >= 4:
                key_bytes = 2
            code = int(s_hex, 16)
            if len(d_hex) % 2 == 1:
                d_hex = "0" + d_hex
            raw_d = bytes.fromhex(d_hex)
            val = raw_d.decode("utf-16-be", errors="ignore") if len(raw_d) >= 2 else raw_d.decode("latin-1", errors="ignore")
            if val:
                cmap[code] = val

    for bloque in re.findall(r"beginbfrange(.*?)endbfrange", texto, re.DOTALL):
        for m_arr in re.finditer(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", bloque, re.DOTALL):
            s_hex, e_hex, arr_s = m_arr.group(1), m_arr.group(2), m_arr.group(3)
            if len(s_hex) >= 4:
                key_bytes = 2
            c_ini, c_fin = int(s_hex, 16), int(e_hex, 16)
            destinos = re.findall(r"<([0-9A-Fa-f]+)>", arr_s)
            for idx_d, d_hex in enumerate(destinos):
                if c_ini + idx_d > c_fin:
                    break
                if len(d_hex) % 2 == 1:
                    d_hex = "0" + d_hex
                raw_d = bytes.fromhex(d_hex)
                val = raw_d.decode("utf-16-be", errors="ignore") if len(raw_d) >= 2 else raw_d.decode("latin-1", errors="ignore")
                if val:
                    cmap[c_ini + idx_d] = val

        for m_lin in re.finditer(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", bloque):
            s_hex, e_hex, d_hex = m_lin.group(1), m_lin.group(2), m_lin.group(3)
            if len(s_hex) >= 4:
                key_bytes = 2
            c_ini, c_fin = int(s_hex, 16), int(e_hex, 16)
            if c_fin - c_ini > 2048:
                continue
            d_ini = int(d_hex, 16)
            for offset_c in range((c_fin - c_ini) + 1):
                cp = d_ini + offset_c
                if 0 < cp <= 0x10FFFF:
                    cmap[c_ini + offset_c] = chr(cp)

    return {"cmap": cmap, "key_bytes": key_bytes} if cmap else {}


def _parsear_differences_pdf(dict_b: bytes) -> dict:
    m_diff = re.search(rb"/Differences\s*\[(.*?)\]", dict_b, re.DOTALL)
    if not m_diff:
        return {}
    diff = {}
    codigo_actual = 0
    for tok in re.findall(rb"\d+|/[A-Za-z0-9_\.]+", m_diff.group(1)):
        if tok.startswith(b"/"):
            nombre = tok[1:].decode("latin-1", errors="ignore")
            if nombre in MAPA_NOMBRES_GLIFOS_PDF:
                diff[codigo_actual] = MAPA_NOMBRES_GLIFOS_PDF[nombre]
            elif len(nombre) == 1:
                diff[codigo_actual] = nombre
            elif nombre.startswith("uni") and len(nombre) == 7:
                try:
                    diff[codigo_actual] = chr(int(nombre[3:], 16))
                except Exception:
                    pass
            codigo_actual += 1
        else:
            codigo_actual = int(tok)
    return diff


def _mult_matriz_pdf(m1: list, m2: list) -> list:
    return [
        m1[0] * m2[0] + m1[1] * m2[2],
        m1[0] * m2[1] + m1[1] * m2[3],
        m1[2] * m2[0] + m1[3] * m2[2],
        m1[2] * m2[1] + m1[3] * m2[3],
        m1[4] * m2[0] + m1[5] * m2[2] + m2[4],
        m1[4] * m2[1] + m1[5] * m2[3] + m2[5],
    ]


def _normalizar_rotacion_pdf(x: float, y: float, rot: int, mbox: tuple) -> tuple:
    x0, y0, x1, y1 = mbox
    w = (x1 - x0) or 1.0
    h = (y1 - y0) or 1.0
    lx = x - x0
    ly = y - y0
    r = rot % 360
    if r == 90:
        return ly, w - lx, h, w
    if r == 180:
        return w - lx, h - ly, w, h
    if r == 270:
        return h - ly, lx, h, w
    return lx, ly, w, h


def _agrupar_items_en_palabras(items: list) -> list:
    """Une letras individuales consecutivas ('J','C','T','F' o '0','3','/','2','6') en palabras sin mezclar columnas."""
    limpios = [it for it in items if str(it.get("t", "")).strip()]
    if not limpios:
        return []

    ordenados = sorted(limpios, key=lambda a: (-round(a["y"], 1), a["x"]))
    lineas = []
    for it in ordenados:
        if not lineas or abs(it["y"] - lineas[-1]["y_ref"]) > 2.6:
            lineas.append({"y_ref": it["y"], "its": [it]})
        else:
            lineas[-1]["its"].append(it)

    agrupados = []
    for lin in lineas:
        fila = sorted(lin["its"], key=lambda a: a["x"])
        curr = dict(fila[0])
        for sig in fila[1:]:
            t_prev = curr["t"]
            t_sig = sig["t"]
            dx = sig["x"] - curr["x"]
            # Si es exactamente el mismo texto duplicado en la misma posición (sombra/SHX+texto), lo omitimos
            if t_prev == t_sig and abs(dx) < 1.5:
                continue
            ancho_est = max(len(t_prev), 1) * 4.8
            brecha = dx - ancho_est
            # Unimos solo glifos sueltos muy pegados (ej. letras individuales o barras de fecha)
            es_fragmento = (len(t_prev) <= 3 or len(t_sig) <= 2 or t_prev.endswith(("/", "-")) or t_sig.startswith(("/", "-")))
            if dx >= -0.8 and brecha <= (4.5 if es_fragmento else 1.5):
                curr["t"] = t_prev + t_sig
            else:
                curr["t"] = re.sub(r"\s*([/\-])\s*", r"\1", curr["t"]).strip()
                agrupados.append(curr)
                curr = dict(sig)
        curr["t"] = re.sub(r"\s*([/\-])\s*", r"\1", curr["t"]).strip()
        agrupados.append(curr)

    return agrupados


def _extraer_datos_pdf_nativo(contenido_bytes: bytes) -> tuple:
    """
    Motor nativo en Python puro para PDF: lee /MediaBox, /Rotate, anotaciones /Annots (AutoCAD SHX Text),
    objetos comprimidos /ObjStm, mapas /ToUnicode CMap, /Differences y flujos BT..ET / Form XObjects.
    Devuelve (items_con_xy, mbox_visual).
    """
    objetos = {}
    patron_stream = re.compile(rb"<<(.*?)>>\s*stream[ \t]*\r?\n(.*?)\r?\n?endstream", re.DOTALL)

    for m_obj in re.finditer(rb"(\d+)\s+\d+\s+obj\b(.*?)endobj", contenido_bytes, re.DOTALL):
        oid = int(m_obj.group(1))
        cuerpo_obj = m_obj.group(2)
        m_st = patron_stream.search(cuerpo_obj)
        if m_st:
            dict_b, raw_st = m_st.group(1), m_st.group(2)
            dec_st = None
            if b"/FlateDecode" in dict_b or b"/Fl" in dict_b:
                if b"/DCTDecode" not in dict_b and b"/JPXDecode" not in dict_b:
                    for wb in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
                        try:
                            dec_st = zlib.decompress(raw_st, wb)
                            break
                        except Exception:
                            continue
            else:
                dec_st = raw_st
            objetos[oid] = (dict_b, dec_st)
        else:
            objetos[oid] = (cuerpo_obj, None)

    # Desempaquetar /Type /ObjStm (PDF 1.5+)
    for oid, (dict_b, dec_st) in list(objetos.items()):
        if dec_st and re.search(rb"/Type\s*/ObjStm\b", dict_b):
            m_first = re.search(rb"/First\s+(\d+)", dict_b)
            if not m_first:
                continue
            first_off = int(m_first.group(1))
            cab = dec_st[:first_off].decode("latin-1", errors="ignore")
            pares = [int(x) for x in re.findall(r"\d+", cab)]
            lista_pos = [(pares[k], first_off + pares[k + 1]) for k in range(0, len(pares) - 1, 2)]
            for idx_p, (sub_oid, ini_b) in enumerate(lista_pos):
                fin_b = lista_pos[idx_p + 1][1] if idx_p + 1 < len(lista_pos) else len(dec_st)
                if sub_oid not in objetos:
                    objetos[sub_oid] = (dec_st[ini_b:fin_b], None)

    # 1. Construir mapas de fuentes (/ToUnicode y /Differences)
    cmaps_por_oid = {}
    diffs_por_oid = {}
    for oid, (dict_b, dec_st) in objetos.items():
        if dec_st and (b"beginbfchar" in dec_st or b"beginbfrange" in dec_st):
            info_c = _parsear_tounicode_cmap(dec_st)
            if info_c:
                cmaps_por_oid[oid] = info_c
        if b"/Differences" in dict_b:
            d_map = _parsear_differences_pdf(dict_b)
            if d_map:
                diffs_por_oid[oid] = d_map

    info_fuente_por_oid = {}
    cmap_global_respaldo = next(iter(cmaps_por_oid.values()), {}) if len(cmaps_por_oid) == 1 else {}
    for oid, (dict_b, _) in objetos.items():
        if b"/Font" in dict_b or b"/BaseFont" in dict_b or b"/ToUnicode" in dict_b:
            f_entry = {}
            m_tu = re.search(rb"/ToUnicode\s+(\d+)\s+\d+\s+R", dict_b)
            if m_tu and int(m_tu.group(1)) in cmaps_por_oid:
                f_entry.update(cmaps_por_oid[int(m_tu.group(1))])
            if oid in diffs_por_oid:
                f_entry["diff"] = diffs_por_oid[oid]
            else:
                m_enc = re.search(rb"/Encoding\s+(\d+)\s+\d+\s+R", dict_b)
                if m_enc and int(m_enc.group(1)) in diffs_por_oid:
                    f_entry["diff"] = diffs_por_oid[int(m_enc.group(1))]
            if f_entry:
                info_fuente_por_oid[oid] = f_entry

    # 2. Localizar Página 1, su MediaBox y su Rotación
    mbox = (0.0, 0.0, 1190.55, 841.89)
    rotacion = 0
    page1_oid = None
    for oid in sorted(objetos.keys()):
        dict_b, _ = objetos[oid]
        if re.search(rb"/Type\s*/Page\b", dict_b):
            page1_oid = oid
            break

    for oid_busq in ([page1_oid] if page1_oid else []) + list(objetos.keys()):
        if oid_busq is None or oid_busq not in objetos:
            continue
        db, _ = objetos[oid_busq]
        m_mb = re.search(rb"/MediaBox\s*\[\s*([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s*\]", db)
        if m_mb:
            mbox = (float(m_mb.group(1)), float(m_mb.group(2)), float(m_mb.group(3)), float(m_mb.group(4)))
            m_rot = re.search(rb"/Rotate\s+(\d+)", db)
            if m_rot:
                rotacion = int(m_rot.group(1))
            break

    if page1_oid and page1_oid in objetos:
        m_rot_p = re.search(rb"/Rotate\s+(\d+)", objetos[page1_oid][0])
        if m_rot_p:
            rotacion = int(m_rot_p.group(1))

    _, _, w_vis, h_vis = _normalizar_rotacion_pdf(mbox[0], mbox[1], rotacion, mbox)
    items = []

    # 3. Extraer TODAS las anotaciones /Annots (donde AutoCAD guarda los textos SHX con coordenadas exactas /Rect)
    oids_annots = set()
    if page1_oid and page1_oid in objetos:
        db_p1 = objetos[page1_oid][0]
        m_an_arr = re.search(rb"/Annots\s*\[(.*?)\]", db_p1, re.DOTALL)
        if m_an_arr:
            oids_annots.update(int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", m_an_arr.group(1)))
        else:
            m_an_ref = re.search(rb"/Annots\s+(\d+)\s+\d+\s+R", db_p1)
            if m_an_ref and int(m_an_ref.group(1)) in objetos:
                oids_annots.update(int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", objetos[int(m_an_ref.group(1))][0]))

    candidatos_annot = [objetos[i][0] for i in oids_annots if i in objetos] if oids_annots else [db for db, _ in objetos.values() if b"/Annot" in db or b"AutoCAD SHX" in db]
    for db_a in candidatos_annot:
        m_rect = re.search(rb"/Rect\s*\[\s*([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s*\]", db_a)
        if not m_rect:
            continue
        m_cnt_lit = re.search(rb"/Contents\s*\(((?:\\.|[^\(\)])*)\)", db_a, re.DOTALL)
        m_cnt_hex = re.search(rb"/Contents\s*<([0-9A-Fa-f\s]+)>", db_a)
        txt_a = ""
        if m_cnt_lit:
            txt_a = _decodificar_literal_pdf(m_cnt_lit.group(1))
        elif m_cnt_hex:
            txt_a = _decodificar_hex_pdf(m_cnt_hex.group(1))
        if txt_a:
            cx = (float(m_rect.group(1)) + float(m_rect.group(3))) / 2.0
            cy = (float(m_rect.group(2)) + float(m_rect.group(4))) / 2.0
            vx, vy, _, _ = _normalizar_rotacion_pdf(cx, cy, rotacion, mbox)
            items.append({"t": txt_a, "x": vx, "y": vy})

    # 4. Resolver recursos de fuentes por etiqueta (/F1, /TT0, /C2_0...)
    def _mapa_fuentes_de_dict(db_res: bytes) -> dict:
        mapa_local = {}
        bloques_f = [db_res]
        for ref_r in re.findall(rb"/(?:Resources|Font)\s+(\d+)\s+\d+\s+R", db_res):
            rid = int(ref_r)
            if rid in objetos:
                bloques_f.append(objetos[rid][0])
                for sub_r in re.findall(rb"/Font\s+(\d+)\s+\d+\s+R", objetos[rid][0]):
                    if int(sub_r) in objetos:
                        bloques_f.append(objetos[int(sub_r)][0])
        for bf in bloques_f:
            for m_ft in re.finditer(rb"/([A-Za-z0-9_\-\+\.]+)\s+(\d+)\s+\d+\s+R", bf):
                tag_f, f_oid = m_ft.group(1).decode("latin-1"), int(m_ft.group(2))
                if f_oid in info_fuente_por_oid:
                    mapa_local[tag_f] = info_fuente_por_oid[f_oid]
        return mapa_local

    def _xobjects_de_dict(db_res: bytes) -> dict:
        mapa_xo = {}
        bloques_x = [db_res]
        for ref_r in re.findall(rb"/(?:Resources|XObject)\s+(\d+)\s+\d+\s+R", db_res):
            rid = int(ref_r)
            if rid in objetos:
                bloques_x.append(objetos[rid][0])
                for sub_x in re.findall(rb"/XObject\s+(\d+)\s+\d+\s+R", objetos[rid][0]):
                    if int(sub_x) in objetos:
                        bloques_x.append(objetos[int(sub_x)][0])
        for bx in bloques_x:
            for m_xt in re.finditer(rb"/([A-Za-z0-9_\-\+\.]+)\s+(\d+)\s+\d+\s+R", bx):
                tag_x, x_oid = m_xt.group(1).decode("latin-1"), int(m_xt.group(2))
                if x_oid in objetos and objetos[x_oid][1] and b"/Form" in objetos[x_oid][0]:
                    mapa_xo[tag_x] = x_oid
        return mapa_xo

    token_stream_re = re.compile(
        rb"([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+(cm|Tm)\b"
        rb"|([-\d\.]+)\s+([-\d\.]+)\s+(Td|TD)\b"
        rb"|([-\d\.]+)\s+TL\b"
        rb"|/(?P<ftag>[A-Za-z0-9_\-\+\.]+)\s+[-\d\.]+\s+Tf\b"
        rb"|/(?P<xtag>[A-Za-z0-9_\-\+\.]+)\s+Do\b"
        rb"|\b(?P<cmd>BT|ET|q|Q|T\*)\b"
        rb"|\[(?P<tj_arr>.*?)\]\s*TJ"
        rb"|\((?P<tj_lit>(?:\\.|[^\(\)])*)\)\s*(?:Tj|'|\"\s*)"
        rb"|<(?P<tj_hex>[0-9A-Fa-f\s]+)>\s*Tj",
        re.DOTALL,
    )

    def _procesar_content_stream(stream_data: bytes, mapa_f: dict, mapa_xo: dict, ctm_inicial: list, nivel: int = 0):
        if not stream_data or nivel > 3:
            return
        pila_ctm = [list(ctm_inicial)]
        tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        tlm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
        leading = 0.0
        fuente_act = cmap_global_respaldo

        for m in token_stream_re.finditer(stream_data):
            op_m = m.group(7)
            op_td = m.group(10)
            cmd = m.group("cmd")

            if op_m == b"cm":
                mat = [float(m.group(k)) for k in range(1, 7)]
                pila_ctm[-1] = _mult_matriz_pdf(mat, pila_ctm[-1])
            elif op_m == b"Tm":
                tm = [float(m.group(k)) for k in range(1, 7)]
                tlm = list(tm)
            elif op_td in (b"Td", b"TD"):
                tx, ty = float(m.group(8)), float(m.group(9))
                if op_td == b"TD":
                    leading = -ty
                tlm = _mult_matriz_pdf([1.0, 0.0, 0.0, 1.0, tx, ty], tlm)
                tm = list(tlm)
            elif m.group(11) is not None:
                leading = float(m.group(11))
            elif m.group("ftag") is not None:
                ft = m.group("ftag").decode("latin-1")
                fuente_act = mapa_f.get(ft, cmap_global_respaldo)
            elif cmd == b"q":
                pila_ctm.append(list(pila_ctm[-1]))
            elif cmd == b"Q" and len(pila_ctm) > 1:
                pila_ctm.pop()
            elif cmd == b"BT":
                tm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
                tlm = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
            elif cmd == b"T*":
                tlm = _mult_matriz_pdf([1.0, 0.0, 0.0, 1.0, 0.0, -leading], tlm)
                tm = list(tlm)
            elif m.group("xtag") is not None:
                xt = m.group("xtag").decode("latin-1")
                if xt in mapa_xo:
                    db_xo, st_xo = objetos[mapa_xo[xt]]
                    ctm_xo = list(pila_ctm[-1])
                    m_mx = re.search(rb"/Matrix\s*\[\s*([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s+([-\d\.]+)\s*\]", db_xo)
                    if m_mx:
                        ctm_xo = _mult_matriz_pdf([float(m_mx.group(k)) for k in range(1, 7)], ctm_xo)
                    _procesar_content_stream(st_xo, {**mapa_f, **_mapa_fuentes_de_dict(db_xo)}, _xobjects_de_dict(db_xo), ctm_xo, nivel + 1)
            elif m.group("tj_lit") is not None or m.group("tj_hex") is not None or m.group("tj_arr") is not None:
                texto_out = ""
                if m.group("tj_lit") is not None:
                    raw_l = m.group("tj_lit")
                    lit_b = _decodificar_literal_pdf(raw_l).encode("latin-1", errors="ignore")
                    texto_out = _aplicar_mapa_fuente_bytes(lit_b, fuente_act).strip() if fuente_act else _decodificar_literal_pdf(raw_l)
                elif m.group("tj_hex") is not None:
                    texto_out = _decodificar_hex_pdf(m.group("tj_hex"), fuente_act)
                else:
                    partes_arr = []
                    for sub_m in re.finditer(rb"\(((?:\\.|[^\(\)])*)\)|<([0-9A-Fa-f\s]+)>|([-\d\.]+)", m.group("tj_arr")):
                        if sub_m.group(1) is not None:
                            lit_s = _decodificar_literal_pdf(sub_m.group(1))
                            if fuente_act:
                                lit_s = _aplicar_mapa_fuente_bytes(lit_s.encode("latin-1", errors="ignore"), fuente_act)
                            partes_arr.append(lit_s)
                        elif sub_m.group(2) is not None:
                            partes_arr.append(_decodificar_hex_pdf(sub_m.group(2), fuente_act))
                        elif sub_m.group(3) is not None:
                            try:
                                if float(sub_m.group(3)) < -180.0:
                                    partes_arr.append(" ")
                            except Exception:
                                pass
                    texto_out = "".join(partes_arr).strip()

                if texto_out:
                    m_pos = _mult_matriz_pdf(tm, pila_ctm[-1])
                    vx, vy, _, _ = _normalizar_rotacion_pdf(m_pos[4], m_pos[5], rotacion, mbox)
                    items.append({"t": texto_out, "x": vx, "y": vy})
                    tm = _mult_matriz_pdf([1.0, 0.0, 0.0, 1.0, len(texto_out) * 4.5, 0.0], tm)

    # Ejecutar sobre los flujos de contenido de Página 1
    if page1_oid and page1_oid in objetos:
        db_p1, st_p1 = objetos[page1_oid]
        mapa_f_p1 = _mapa_fuentes_de_dict(db_p1)
        mapa_xo_p1 = _xobjects_de_dict(db_p1)
        oids_cnt = []
        m_c_arr = re.search(rb"/Contents\s*\[(.*?)\]", db_p1, re.DOTALL)
        if m_c_arr:
            oids_cnt = [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", m_c_arr.group(1))]
        else:
            m_c_ref = re.search(rb"/Contents\s+(\d+)\s+\d+\s+R", db_p1)
            if m_c_ref:
                oids_cnt = [int(m_c_ref.group(1))]

        if oids_cnt:
            concat_stream = b"\n".join(objetos[i][1] for i in oids_cnt if i in objetos and objetos[i][1])
            _procesar_content_stream(concat_stream, mapa_f_p1, mapa_xo_p1, [1.0, 0.0, 0.0, 1.0, 0.0, 0.0])
        elif st_p1:
            _procesar_content_stream(st_p1, mapa_f_p1, mapa_xo_p1, [1.0, 0.0, 0.0, 1.0, 0.0, 0.0])
    else:
        for _, (db_any, st_any) in objetos.items():
            if st_any and b"BT" in st_any:
                _procesar_content_stream(st_any, _mapa_fuentes_de_dict(db_any), {}, [1.0, 0.0, 0.0, 1.0, 0.0, 0.0])

    return _agrupar_items_en_palabras(items), (0.0, 0.0, w_vis, h_vis)


def _extraer_items_posicionales_pdf(contenido_bytes: bytes) -> tuple:
    """Devuelve (lista_items_xy, (0, 0, ancho_vis, alto_vis)) combinando texto de página + anotaciones SHX."""
    if not contenido_bytes:
        return [], (0.0, 0.0, 1190.55, 841.89)

    # 1. PyMuPDF (fitz) si está instalado
    try:
        fitz = __import__("fitz")
        doc_f = fitz.open(stream=contenido_bytes, filetype="pdf")
        if len(doc_f) > 0:
            p0 = doc_f[0]
            w_p, h_p = float(p0.rect.width), float(p0.rect.height)
            its_f = []
            for w_tup in p0.get_text("words"):
                cx = (float(w_tup[0]) + float(w_tup[2])) / 2.0
                cy = h_p - ((float(w_tup[1]) + float(w_tup[3])) / 2.0)
                its_f.append({"t": str(w_tup[4]).strip(), "x": cx, "y": cy})
            if p0.annots():
                for an in p0.annots():
                    cnt = (an.info.get("content") or "").strip()
                    if cnt:
                        rc = an.rect
                        its_f.append({"t": cnt, "x": (rc.x0 + rc.x1) / 2.0, "y": h_p - ((rc.y0 + rc.y1) / 2.0)})
            if its_f:
                return _agrupar_items_en_palabras(its_f), (0.0, 0.0, w_p, h_p)
    except Exception:
        pass

    # 2. pypdf / PyPDF2 (multiplicando cm x tm, respetando /Rotate y sumando /Annots SHX)
    items_pypdf = []
    mbox_vis = None
    for lib_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(lib_name)
            lector = mod.PdfReader(io.BytesIO(contenido_bytes))
            if not lector.pages:
                continue
            pagina = lector.pages[0]
            mb = pagina.mediabox
            mbox_raw = (float(mb.left), float(mb.bottom), float(mb.right), float(mb.top))
            rot_p = int(pagina.get("/Rotate", 0) or 0)
            _, _, w_v, h_v = _normalizar_rotacion_pdf(mbox_raw[0], mbox_raw[1], rot_p, mbox_raw)
            mbox_vis = (0.0, 0.0, w_v, h_v)

            def _visitor(text, cm, tm, font_dict, font_size):
                txt_s = (text or "").strip()
                if txt_s:
                    m_c = list(cm) if (cm and len(cm) >= 6) else [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
                    m_t = list(tm) if (tm and len(tm) >= 6) else [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
                    m_f = _mult_matriz_pdf(m_t, m_c)
                    vx, vy, _, _ = _normalizar_rotacion_pdf(float(m_f[4]), float(m_f[5]), rot_p, mbox_raw)
                    items_pypdf.append({"t": txt_s, "x": vx, "y": vy})

            pagina.extract_text(visitor_text=_visitor)

            # Sumar anotaciones /Annots (AutoCAD SHX Text) que extract_text() ignora
            annots = pagina.get("/Annots")
            if annots:
                lista_an = annots.get_object() if hasattr(annots, "get_object") else annots
                for an_ref in lista_an:
                    try:
                        an_obj = an_ref.get_object() if hasattr(an_ref, "get_object") else an_ref
                        cnt = str(an_obj.get("/Contents", "")).strip()
                        rc = an_obj.get("/Rect")
                        if cnt and rc and len(rc) >= 4:
                            cx = (float(rc[0]) + float(rc[2])) / 2.0
                            cy = (float(rc[1]) + float(rc[3])) / 2.0
                            vx, vy, _, _ = _normalizar_rotacion_pdf(cx, cy, rot_p, mbox_raw)
                            items_pypdf.append({"t": cnt, "x": vx, "y": vy})
                    except Exception:
                        continue
            if items_pypdf:
                return _agrupar_items_en_palabras(items_pypdf), mbox_vis
        except Exception:
            items_pypdf = []

    # 3. Motor nativo completo en Python puro
    return _extraer_datos_pdf_nativo(contenido_bytes)


def extraer_texto_archivo_plano(nombre_archivo: str, contenido_bytes: bytes) -> str:
    """Extrae texto completo de archivos .pdf, .dxf o .dwg."""
    if not contenido_bytes:
        return ""
    ext = Path(nombre_archivo).suffix.lower()

    if ext == ".pdf":
        items_pos, _ = _extraer_items_posicionales_pdf(contenido_bytes)
        partes_txt = [it["t"] for it in items_pos if it.get("t")]
        for lib_name in ("pypdf", "PyPDF2"):
            try:
                mod = __import__(lib_name)
                lector = mod.PdfReader(io.BytesIO(contenido_bytes))
                txt_p = "\n".join((p.extract_text() or "") for p in lector.pages).strip()
                if txt_p:
                    partes_txt.append(txt_p)
                break
            except Exception:
                continue
        return "\n".join(partes_txt).strip()

    if ext == ".dxf":
        for enc in ("utf-8", "latin-1"):
            try:
                texto_dxf = contenido_bytes.decode(enc, errors="ignore")
                doc_tmp = ezdxf.read(io.StringIO(texto_dxf))
                lineas = []
                for layout in [doc_tmp.modelspace()] + list(doc_tmp.blocks):
                    for ent in layout.query("TEXT MTEXT ATTRIB"):
                        if ent.dxftype() in ("TEXT", "ATTRIB") and hasattr(ent.dxf, "text"):
                            lineas.append(str(ent.dxf.text))
                        elif ent.dxftype() == "MTEXT" and hasattr(ent, "text"):
                            lineas.append(str(ent.text))
                return "\n".join(lineas)
            except Exception:
                continue

    if ext == ".dwg":
        # Escaneo completo del binario DWG (UTF-16LE + cadenas ASCII útiles en todo el archivo)
        utf16_hits = []
        for m in re.finditer(rb"(?:[\x20-\x7e\xc0-\xff]\x00){3,120}", contenido_bytes):
            try:
                s_u = m.group(0).decode("utf-16le", errors="ignore").strip()
                if len(s_u) >= 3:
                    utf16_hits.append(s_u)
            except Exception:
                continue
        ascii_hits = [
            m.group(0).decode("latin-1", errors="ignore").strip()
            for m in re.finditer(rb"[A-Z0-9][A-Za-z0-9/\-\+:\.,\s]{2,100}", contenido_bytes)
        ]
        filtrados = [
            s for s in ascii_hits
            if PATRON_FECHA_CAJETIN.search(s) or any(k in s.upper() for k in ("KVA", "UPS", "CFR", "AMCR", "DIBUJ", "REVIS", "GAB", "SPV", "BPE", "IND"))
            or _es_inicial_valida(s)
        ]
        return "\n".join(utf16_hits + filtrados[:2500])

    return ""


def _tokenizar_item_cajetin(texto: str) -> tuple:
    """Extrae fechas e iniciales válidas dentro de un fragmento de texto (incluso pegadas como 'DIBUJO:JCTF')."""
    s = (texto or "").strip().upper()
    s = re.sub(r"\b(?:DIBUJ[OÓ]?|REVIS[OÓ]?|APROB[OÓ]?|FECH[A]?)\s*[:=\-]\s*", " ", s)
    fechas = [_limpiar_fecha_extraida(m.group(0)) for m in PATRON_FECHA_CAJETIN.finditer(s)]
    s_sin_fechas = PATRON_FECHA_CAJETIN.sub(" ", s)
    iniciales = []
    for tok in re.split(r"[\s\|\(\)\[\],;:/\-]+", s_sin_fechas):
        cand = _normalizar_candidato_inicial(tok)
        if _es_inicial_valida(cand):
            iniciales.append(cand)
    return iniciales, fechas


def extraer_firmas_y_fechas_cajetin(nombre_archivo: str, contenido_bytes: bytes, texto_plano: str, rev_detectada: str = "0") -> dict:
    """
    Extrae Dibujó Original, Revisó Original, Fecha Original y filas previas de revisión (A..F)
    soportando cajetines verticales (marco_industronic) y horizontales (DIBUJO|FECHA|REVISO|FECHA).
    """
    resultado = {
        "dibujo_original": None,
        "reviso_original": None,
        "fecha_original": None,
        "revisiones_previas": [],
        "sin_texto_seleccionable": False,
    }
    ext = Path(nombre_archivo).suffix.lower()

    # --- 1. EXTRACCIÓN GEOMÉTRICA EN .DXF (SOPORTA TEXT, MTEXT Y ATTRIB EN INSERT) ---
    if ext == ".dxf" and contenido_bytes:
        for enc in ("utf-8", "latin-1"):
            try:
                doc_tmp = ezdxf.read(io.StringIO(contenido_bytes.decode(enc, errors="ignore")))
                msp_tmp = doc_tmp.modelspace()
                items_dxf = []
                for e in msp_tmp.query("TEXT MTEXT"):
                    t_v = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
                    if t_v:
                        items_dxf.append({"t": t_v, "x": float(e.dxf.insert.x), "y": float(e.dxf.insert.y)})
                for ins in msp_tmp.query("INSERT"):
                    if hasattr(ins, "attribs"):
                        for att in ins.attribs:
                            t_a = str(getattr(att.dxf, "text", "")).strip()
                            if t_a:
                                items_dxf.append({"t": t_a, "x": float(att.dxf.insert.x), "y": float(att.dxf.insert.y)})

                marcos = [e for e in msp_tmp.query("INSERT") if "MARCO" in e.dxf.name.upper()]
                if marcos:
                    marcos.sort(key=lambda m: m.dxf.insert.x)
                    x_m, y_m = float(marcos[0].dxf.insert.x), float(marcos[0].dxf.insert.y)
                    esc = float(marcos[0].dxf.xscale or 1.0)
                    revs_por_letra = {}
                    for it in items_dxf:
                        xr = (it["x"] - x_m) / esc
                        yr = (it["y"] - y_m) / esc
                        if not (290 <= xr <= 445 and 12 <= yr <= 45):
                            continue
                        inis, fecs = _tokenizar_item_cajetin(it["t"])
                        if xr < 368.8:
                            if inis:
                                if yr >= 35.0 or not resultado["dibujo_original"]:
                                    resultado["dibujo_original"] = inis[0]
                                elif 27.0 <= yr < 35.0 and not resultado["reviso_original"]:
                                    resultado["reviso_original"] = inis[0]
                            if fecs and (yr >= 35.0 or not resultado["fecha_original"]):
                                resultado["fecha_original"] = fecs[0]
                        elif 378.0 <= xr <= 439.0 and 16.0 <= yr <= 40.5:
                            letra_f = min(MAPA_FILAS_REVISION_MARCO.keys(), key=lambda k: abs(MAPA_FILAS_REVISION_MARCO[k]["y_celda"] - yr))
                            reg = revs_por_letra.setdefault(letra_f, {"rev": letra_f, "autor": "", "fecha": "", "descripcion": f"REV {letra_f}"})
                            if xr < 408 and inis:
                                reg["autor"] = inis[0]
                            if xr >= 408 and fecs:
                                reg["fecha"] = fecs[0]
                    resultado["revisiones_previas"] = [revs_por_letra[k] for k in sorted(revs_por_letra.keys()) if revs_por_letra[k]["autor"] or revs_por_letra[k]["fecha"]]
                    if resultado["dibujo_original"] or resultado["fecha_original"]:
                        if not resultado["reviso_original"]:
                            resultado["reviso_original"] = "JAAB"
                        return resultado
                break
            except Exception:
                continue

    # --- 2. EXTRACCIÓN ESPACIAL 2D EN .PDF (VERTICAL Y HORIZONTAL) ---
    if ext == ".pdf" and contenido_bytes:
        items_pdf, (_, _, w_pag, h_pag) = _extraer_items_posicionales_pdf(contenido_bytes)
        if not items_pdf and not (texto_plano or "").strip():
            resultado["sin_texto_seleccionable"] = True
            return resultado

        if items_pdf and w_pag > 50 and h_pag > 50:
            # Acotamos la esquina inferior derecha del cajetín usando el tamaño real de la hoja
            cajetin_its = [
                it for it in items_pdf
                if (it["x"] / w_pag) >= 0.35 and (it["y"] / h_pag) <= 0.28
            ]
            # Si la hoja tenía orientación atípica y no hubo candidatos abajo a la derecha, evaluamos toda la hoja
            if len(cajetin_its) < 2:
                cajetin_its = list(items_pdf)

            lbl_dib = next((it for it in cajetin_its if re.search(r"\bDIBUJ[OÓ]?\b", it["t"].upper())), None)
            lbl_rev = next((it for it in cajetin_its if re.search(r"\bREVIS[OÓ]?\b", it["t"].upper())), None)
            lbl_hoja = next((it for it in cajetin_its if re.search(r"\bHOJA\b", it["t"].upper())), None)
            lbl_cambio = next((it for it in cajetin_its if re.search(r"\b(?:CAMBIO|REVISIONES|REGISTRO)\b", it["t"].upper())), None)

            # Detectar columna vertical de letras preimpresas A, B, C, D... (firma universal de la tabla de revisiones)
            letras_sueltas = [
                it for it in cajetin_its
                if it["t"].strip().upper() in ("A", "B", "C", "D", "E", "F") and (it["x"] / w_pag) >= 0.50
            ]
            x_col_letras = None
            for base_l in letras_sueltas:
                misma_col = [o for o in letras_sueltas if abs(o["x"] - base_l["x"]) <= (w_pag * 0.015)]
                if len({o["t"].strip().upper() for o in misma_col}) >= 2:
                    x_col_letras = sum(o["x"] for o in misma_col) / len(misma_col)
                    break

            # Límite izquierdo de la tabla de revisiones (separa Originales vs Revisiones)
            if x_col_letras is not None:
                x_split = x_col_letras - (w_pag * 0.008)
            elif lbl_cambio is not None:
                x_split = lbl_cambio["x"] - (w_pag * 0.02)
            elif lbl_dib and lbl_rev and abs(lbl_dib["y"] - lbl_rev["y"]) < (h_pag * 0.02):
                # Cajetín horizontal (DIBUJO | FECHA | REVISO | FECHA | HOJA)
                x_split = lbl_hoja["x"] if (lbl_hoja and lbl_hoja["x"] > lbl_rev["x"]) else (lbl_rev["x"] + (w_pag * 0.095))
            elif lbl_dib:
                # Cajetín vertical (DIBUJÓ / REVISÓ / APROBÓ)
                x_split = lbl_dib["x"] + (w_pag * 0.09)
            else:
                x_split = w_pag * 0.658

            # Límite derecho de la tabla de revisiones (excluye NOMBRE / ESCALA / NORTEC / NÚMERO)
            anclas_fin = [
                it["x"] for it in cajetin_its
                if it["x"] > (x_split + w_pag * 0.04)
                and re.search(r"\b(?:NOMBRE|ESCALA|MATERIAL|NORTEC|KALOS|TAMA[ÑN]O)\b", it["t"].upper())
            ]
            x_fin_rev = (min(anclas_fin) - (w_pag * 0.005)) if anclas_fin else (w_pag * 0.96)

            # Límite izquierdo del bloque de firmas originales
            x_min_firmas = (lbl_dib["x"] - (w_pag * 0.03)) if lbl_dib else (w_pag * 0.44)

            ini_izq, fec_izq = [], []
            ini_der, fec_der = [], []

            for it in cajetin_its:
                if it["x"] < x_min_firmas:
                    continue
                inis, fecs = _tokenizar_item_cajetin(it["t"])
                if not inis and not fecs:
                    continue
                if it["x"] < x_split:
                    for v_i in inis:
                        ini_izq.append((v_i, it["x"], it["y"]))
                    for v_f in fecs:
                        fec_izq.append((v_f, it["x"], it["y"]))
                elif it["x"] <= x_fin_rev:
                    for v_i in inis:
                        ini_der.append((v_i, it["x"], it["y"]))
                    for v_f in fecs:
                        fec_der.append((v_f, it["x"], it["y"]))

            # Regla de seguridad: si el plano era emisión original (REV 0) y el bloque izquierdo quedó vacío,
            # las firmas encontradas pertenecen a la emisión original.
            if rev_detectada == "0" and not ini_izq and ini_der:
                ini_izq, fec_izq = list(ini_der), list(fec_der)
                ini_der, fec_der = [], []

            es_horizontal = False
            if lbl_dib and lbl_rev:
                es_horizontal = abs(lbl_dib["y"] - lbl_rev["y"]) < abs(lbl_dib["x"] - lbl_rev["x"]) * 0.5
            elif len(ini_izq) >= 2:
                rango_x = max(c[1] for c in ini_izq) - min(c[1] for c in ini_izq)
                rango_y = max(c[2] for c in ini_izq) - min(c[2] for c in ini_izq)
                es_horizontal = rango_x > (rango_y * 1.5)

            if ini_izq:
                if es_horizontal:
                    orden_i = sorted(ini_izq, key=lambda c: c[1])
                    if lbl_dib:
                        cerca_d = [c for c in orden_i if not lbl_rev or c[1] < lbl_rev["x"]]
                        resultado["dibujo_original"] = cerca_d[0][0] if cerca_d else orden_i[0][0]
                    else:
                        resultado["dibujo_original"] = orden_i[0][0]

                    if lbl_rev:
                        cerca_r = [c for c in orden_i if c[1] >= (lbl_rev["x"] - w_pag * 0.02)]
                        if cerca_r:
                            resultado["reviso_original"] = cerca_r[0][0]
                    if not resultado["reviso_original"] and len(orden_i) >= 2:
                        seg = next((c[0] for c in orden_i[1:] if c[0] != resultado["dibujo_original"]), orden_i[1][0])
                        resultado["reviso_original"] = seg
                else:
                    # Cajetín vertical: fila superior = Dibujó, fila intermedia = Revisó
                    orden_i = sorted(ini_izq, key=lambda c: -c[2])
                    resultado["dibujo_original"] = orden_i[0][0]
                    y_top = orden_i[0][2]
                    filas_abajo = [c for c in orden_i[1:] if (y_top - c[2]) > (h_pag * 0.008)]
                    if filas_abajo:
                        resultado["reviso_original"] = filas_abajo[0][0]
                    elif len(orden_i) >= 2:
                        resultado["reviso_original"] = orden_i[1][0]

            if fec_izq:
                orden_f = sorted(fec_izq, key=lambda c: c[1] if es_horizontal else -c[2])
                resultado["fecha_original"] = orden_f[0][0]

            if ini_der:
                ini_der.sort(key=lambda c: c[2])  # De abajo hacia arriba (A -> B -> C)
                letras_cat = ["A", "B", "C", "D", "E", "F"]
                usadas_f = set()
                mapa_y_letras = {
                    o["t"].strip().upper(): o["y"]
                    for o in letras_sueltas
                    if x_col_letras is not None and abs(o["x"] - x_col_letras) <= (w_pag * 0.015)
                }
                for idx_r, (aut_r, _, y_r) in enumerate(ini_der[:6]):
                    fec_asig = ""
                    mejor_j, menor_dy = None, 99999.0
                    for j, (f_val, _, y_f) in enumerate(fec_der):
                        dy = abs(y_f - y_r)
                        if j not in usadas_f and dy <= (h_pag * 0.022) and dy < menor_dy:
                            menor_dy = dy
                            mejor_j = j
                    if mejor_j is not None:
                        usadas_f.add(mejor_j)
                        fec_asig = fec_der[mejor_j][0]

                    if mapa_y_letras:
                        letra_r = min(mapa_y_letras.keys(), key=lambda k: abs(mapa_y_letras[k] - y_r))
                    elif len(ini_der) == 1 and rev_detectada in letras_cat:
                        letra_r = rev_detectada
                    else:
                        letra_r = letras_cat[idx_r]

                    resultado["revisiones_previas"].append({
                        "rev": letra_r,
                        "autor": aut_r,
                        "fecha": fec_asig or (resultado["fecha_original"] or ""),
                        "descripcion": f"REV {letra_r} IMPORTADA",
                    })

            if resultado["dibujo_original"] or resultado["fecha_original"]:
                if not resultado["reviso_original"]:
                    resultado["reviso_original"] = "JAAB"
                return resultado

    # --- 3. RESPALDO EN TEXTO COMPLETO (SIN RECORTES DESTRUCTIVOS DE NOTAS) ---
    cuerpo = (texto_plano or "").upper()
    if not cuerpo.strip():
        resultado["sin_texto_seleccionable"] = True
        return resultado

    # Buscamos pares (INICIALES, FECHA) en todo el documento
    eventos = []
    for linea in cuerpo.splitlines():
        inis_l, fecs_l = _tokenizar_item_cajetin(linea)
        for v_i in inis_l:
            eventos.append(("INI", v_i))
        for v_f in fecs_l:
            eventos.append(("FEC", v_f))

    fechas_todas = [v for t, v in eventos if t == "FEC"]
    inis_todas = [v for t, v in eventos if t == "INI"]

    if not fechas_todas and not inis_todas and ext in (".dwg", ".pdf"):
        resultado["sin_texto_seleccionable"] = True
        return resultado

    if fechas_todas and not resultado["fecha_original"]:
        conteo = {}
        for f_v in fechas_todas:
            conteo[f_v] = conteo.get(f_v, 0) + 1
        # Priorizamos la fecha repetida (Dibujó + Revisó tienen la misma fecha original) o la primera aparición
        resultado["fecha_original"] = max(conteo.keys(), key=lambda k: conteo[k])

    # Intentar anclaje directo después de la palabra DIBUJO / DIBUJÓ
    m_dib_txt = re.search(r"\bDIBUJ[OÓ]?\b(.{1,120})", cuerpo, re.DOTALL)
    if m_dib_txt:
        inis_d, fecs_d = _tokenizar_item_cajetin(m_dib_txt.group(1))
        if inis_d:
            resultado["dibujo_original"] = inis_d[0]
        if fecs_d and not resultado["fecha_original"]:
            resultado["fecha_original"] = fecs_d[0]

    m_rev_txt = re.search(r"\bREVIS[OÓ]?\b(.{1,120})", cuerpo, re.DOTALL)
    if m_rev_txt:
        inis_r, _ = _tokenizar_item_cajetin(m_rev_txt.group(1))
        if inis_r:
            cand_r = next((x for x in inis_r if x != resultado["dibujo_original"]), inis_r[0])
            resultado["reviso_original"] = cand_r

    # Emparejar eventos (INI + FEC adyacentes) si no había etiquetas explícitas
    pares_if = []
    idx_e = 0
    while idx_e < len(eventos):
        if eventos[idx_e][0] == "INI":
            ini_v = eventos[idx_e][1]
            fec_v = ""
            if idx_e + 1 < len(eventos) and eventos[idx_e + 1][0] == "FEC":
                fec_v = eventos[idx_e + 1][1]
                idx_e += 1
            elif idx_e > 0 and eventos[idx_e - 1][0] == "FEC":
                fec_v = eventos[idx_e - 1][1]
            pares_if.append((ini_v, fec_v))
        idx_e += 1

    if pares_if and not resultado["dibujo_original"]:
        con_fecha = [p for p in pares_if if p[1]] or pares_if
        primera = next((p for p in con_fecha if p[0] != "JAAB"), con_fecha[0])
        resultado["dibujo_original"] = primera[0]
        if primera[1]:
            resultado["fecha_original"] = primera[1]
        otras = [p[0] for p in con_fecha if p[0] != resultado["dibujo_original"]]
        resultado["reviso_original"] = "JAAB" if "JAAB" in otras else (otras[0] if otras else "JAAB")

    return resultado


def decodificar_plano_existente(nombre_archivo: str, texto_interno: str = "", contenido_bytes: bytes = b"") -> dict:
    """Reconstruye configuración eléctrica, firmas originales, fechas e historial desde un plano antiguo."""
    meta = separar_nombre_y_revision(nombre_archivo)
    cabecera = meta["nombre_base"].upper()
    cuerpo = (texto_interno or "").upper()
    todo = f"{cabecera}\n{cuerpo}"

    # Estándar actual obligatorio: siempre migrar a 75°C (formato de 2 hojas: Ducto + Aire Libre),
    # ignorando si las notas del plano viejo mencionaban 90°C.
    es_multi_importado = bool(re.search(r"\bVN[:\s]+[0-9/\-VD]+,\s*[0-9/\-VD]+", cabecera))

    cfg = {
        "modo_calculo": "Multivoltaje 75°C" if es_multi_importado else "Estándar 75°C (Un solo voltaje)",
        "tipo_equipo": "UPS",
        "capacidad": "10 KVA",
        "cap_custom": "",
        "familia": "M1",
        "conn_in": "Estrella",
        "conn_out": "Estrella",
        "voltaje_in": "127/220V",
        "voltaje_out": "127/220V",
        "voltaje_red": "127/220V",
        "bat_tipo": "Plomo-ácido",
        "bat_ubi": "Interno" if "INTERNO" in todo and "EXTERNO" not in todo else "Externo",
        "trafo_in": False,
        "tipo_trafo_in": "AT (Autotransformador)",
        "trafo_out": False,
        "tipo_trafo_out": "AT (Autotransformador)",
        "gabinete_trafo": "Un Solo Gabinete",
        "topologia": "Unitario",
        "cantidad_ups": "1",
        "gabconx": True,
        "voltaje_gabconx": "127/220V",
        "voltaje_gabpar": "127/220V",
        "config_trafo_in": "Capacidad total del sistema",
        "filtro": "Ninguno",
        "cap_filtro_acc": "N/A",
        "bpe": False,
        "spv": False,
        "cap_spv": "100 kA",
    }

    if "AMCR" in cabecera:
        cfg["tipo_equipo"] = "AMCR"
        cfg["bat_tipo"] = "Ninguna"
    elif "CFR" in cabecera:
        cfg["tipo_equipo"] = "CFR"
        cfg["bat_tipo"] = "Ninguna"
    elif re.search(r"^.*(?:COMPENSADOR|CR\s*FA-IND)", cabecera) and "UPS" not in cabecera and "CFR" not in cabecera:
        cfg["tipo_equipo"] = "CR FA"
        cfg["bat_tipo"] = "Ninguna"
    elif re.search(r"^.*(?:FILTRO\s+ACTIVO|FAA-IND)", cabecera) and "UPS" not in cabecera and "CFR" not in cabecera:
        cfg["tipo_equipo"] = "FAA"
        cfg["bat_tipo"] = "Ninguna"
    elif re.match(r"^(?:DIAGRAMA\s+UNIFILAR\s+)?(TA|AT)-30", cabecera):
        cfg["tipo_equipo"] = "TA" if "TA-30" in cabecera else "AT"
        cfg["bat_tipo"] = "Ninguna"

    for fam in ("MR1", "M1", "N1", "R1", "HF"):
        if re.search(rf"\b{fam}\b", cabecera):
            cfg["familia"] = fam
            break

    t_eq = cfg["tipo_equipo"]
    if t_eq in ("FAA", "CR FA"):
        m_cap_f = re.search(r"(?:FAA|CR\s*FA)-IND\s*(\d+)", cabecera) or re.search(r"(\d+)\s*(?:A|AMP|KVAR)\b", cabecera)
        if m_cap_f:
            cfg["capacidad"] = m_cap_f.group(1)
    else:
        kva_val = None
        m_kva = re.search(r"(\d+)\s*KVA", cabecera)
        if m_kva:
            kva_val = int(m_kva.group(1))
        else:
            m_mod = re.search(r"\b(?:13|23|12)(\d{2,4})\b", cabecera) or re.search(r"\b(?:TA|AT)-30(\d{2,4})\b", cabecera)
            if m_mod:
                kva_val = int(m_mod.group(1))

        if kva_val is not None:
            cap_str = f"{kva_val} KVA"
            if t_eq == "UPS":
                if cap_str in CAPACIDADES_UPS:
                    cfg["capacidad"] = cap_str
                else:
                    cfg["capacidad"] = "Otra..."
                    cfg["cap_custom"] = str(kva_val)
            elif t_eq == "CFR" and cap_str in CAPACIDADES_CFR:
                cfg["capacidad"] = cap_str
            elif t_eq == "AMCR" and cap_str in CAPACIDADES_AMCR:
                cfg["capacidad"] = cap_str
            elif t_eq in ("TA", "AT"):
                cfg["capacidad"] = cap_str

    m_par_cant = re.search(r"\bPARA\s+([234])\s+(?:UPS|CFR)", cabecera)
    if m_par_cant or "PARALELO" in cabecera or "GABPAR" in cabecera:
        cant = m_par_cant.group(1) if m_par_cant else "2"
        cfg["cantidad_ups"] = cant if cant in ("2", "3", "4") else "2"
        if "REDUNDAN" in todo:
            cfg["topologia"] = "Paralelo Redundante"
        elif "CAPACIDAD" in todo:
            cfg["topologia"] = "Paralelo por Capacidad"
        else:
            m_gp = re.search(r"GABPAR-(?:13|12)(\d+)", cabecera)
            kva_num = int(cfg["cap_custom"]) if cfg["capacidad"] == "Otra..." and cfg["cap_custom"].isdigit() else int(str(cfg["capacidad"]).replace(" KVA", "") or "10")
            cfg["topologia"] = "Paralelo por Capacidad" if (m_gp and int(m_gp.group(1)) > kva_num) else "Paralelo Redundante"
        cfg["gabconx"] = ("GABCONX" in todo) or ("GABINETE DE CONEXION" in cuerpo)

    m_vn = re.search(r"\bVN[:\s]+([0-9]{2,3}[/-][0-9]{3}V?|[0-9]{3}D)", cabecera)
    m_ve = re.search(r"\bVE[:\s]+(?:[123]F\s+)?([0-9]{2,3}[/-][0-9]{3}V?|[0-9]{3}D|[0-9]{3}V?)", cabecera)
    m_vs = re.search(r"\bVS[:\s]+(?:[123]F\s+)?([0-9]{2,3}[/-][0-9]{3}V?|[0-9]{3}D|[0-9]{3}V?)", cabecera)

    v_in_det = _normalizar_voltaje_texto(m_vn.group(1)) if m_vn else (_normalizar_voltaje_texto(m_ve.group(1)) if m_ve else None)
    v_out_det = _normalizar_voltaje_texto(m_vn.group(1)) if m_vn else (_normalizar_voltaje_texto(m_vs.group(1)) if m_vs else v_in_det)

    if v_in_det:
        cfg["voltaje_in"] = v_in_det
        cfg["voltaje_red"] = v_in_det
        cfg["voltaje_gabconx"] = v_in_det
        cfg["conn_in"] = "Delta" if "D" in v_in_det else "Estrella"
    if v_out_det:
        cfg["voltaje_out"] = v_out_det
        cfg["voltaje_gabpar"] = v_out_det
        cfg["conn_out"] = "Delta" if "D" in v_out_det else "Estrella"

    if "BPE-IND" in todo or "BYPASS EXTERNO" in cuerpo:
        cfg["bpe"] = True

    mapa_spv_inv = {"3050": "50 kA", "3100": "100 kA", "3200": "200 kA", "3400": "400 kA", "3530": "530 kA"}
    m_spv = re.search(r"SPV-IND\s*(3050|3100|3200|3400|3530)", todo)
    if m_spv:
        cfg["spv"] = True
        cfg["cap_spv"] = mapa_spv_inv[m_spv.group(1)]

    if t_eq == "UPS":
        if "BBIL-IND" in todo or "LITIO" in cuerpo:
            cfg["bat_tipo"] = "Litio"
        elif "BAT-IND" in todo or "BANCO DE BATERIAS" in cuerpo:
            cfg["bat_tipo"] = "Plomo-ácido"

    if t_eq in ("UPS", "CFR", "AMCR"):
        if "FAPA-IND" in todo:
            cfg["filtro"] = "FAPA"
        elif "FAP-IND" in todo:
            cfg["filtro"] = "FAP"
        else:
            m_facc = re.search(r"\+\s*(FAA|CR\s*FA)-IND\s*(\d+)", cabecera)
            if m_facc:
                cfg["filtro"] = "FAA" if "FAA" in m_facc.group(1) else "CR FA"
                cfg["cap_filtro_acc"] = m_facc.group(2)

        if re.search(r"\+\s*(?:AT|TA)-30", cabecera):
            cfg["trafo_in"] = True
            cfg["tipo_trafo_in"] = "AT (Autotransformador)" if "+ AT-30" in cabecera else "TA (Transformador de Aislamiento)"

    # Extracción inteligente de firmas y fechas originales del cajetín
    fecha_hoy = datetime.now().strftime("%m/%y")
    firmas_leidas = extraer_firmas_y_fechas_cajetin(nombre_archivo, contenido_bytes, texto_interno, meta["rev_detectada"])

    dibujo_orig = firmas_leidas["dibujo_original"] or "AACR"
    reviso_orig = firmas_leidas["reviso_original"] or "JAAB"
    fecha_orig = firmas_leidas["fecha_original"] or fecha_hoy
    se_leyo_cajetin = bool(firmas_leidas["dibujo_original"] or firmas_leidas["fecha_original"])

    numero_final = meta["numero_diagrama"]
    if not numero_final:
        m_num_cuerpo = re.search(r"\b(\d{6})\b", cuerpo)
        numero_final = m_num_cuerpo.group(1) if m_num_cuerpo else "000000"

    rev_sug = meta["rev_sugerida"]
    historial_inicial = list(firmas_leidas["revisiones_previas"])
    if meta["rev_detectada"] != "0" and not any(r.get("rev") == meta["rev_detectada"] for r in historial_inicial):
        historial_inicial.append({
            "rev": meta["rev_detectada"],
            "fecha": fecha_orig,
            "autor": dibujo_orig,
            "descripcion": f"ANTECEDENTE REV {meta['rev_detectada']}",
        })

    return {
        "version_esquema": 2,
        "origen_importacion": Path(nombre_archivo).suffix.upper().replace(".", "") or "TEXTO",
        "cajetin_detectado": se_leyo_cajetin,
        "documento": {
            "numero_diagrama": numero_final,
            "revision_actual": rev_sug,
            "descripcion_revision": "",
            "usar_nombre_heredado": bool(meta["nombre_base"]),
            "nombre_base_heredado": meta["nombre_base"],
            "dibujo": dibujo_orig,
            "reviso": reviso_orig,
            "fecha_original": fecha_orig,
            "realizo_revision": dibujo_orig if dibujo_orig in ("AACR", "YGHG", "JCTF", "IMC", "MRE") else "AACR",
            "fecha_revision": fecha_hoy,
        },
        "configuracion": cfg,
        "ajustes_manuales": {},
        "historial_revisiones": historial_inicial,
    }


def construir_proyecto_json_bytes(datos: dict) -> bytes:
    """Empaqueta configuración eléctrica, firmas originales preservadas e historial de revisiones en .json."""
    ajustes_manuales = {}
    prefijos_cal = ("PR_", "CF_", "CN_", "CT_", "HF_", "HN_", "HT_")
    for k, v in datos.items():
        if k.startswith(prefijos_cal):
            ajustes_manuales[k] = v

    fecha_hoy = datetime.now().strftime("%m/%y")
    payload = {
        "version_esquema": 2,
        "fecha_guardado": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "documento": {
            "numero_diagrama": datos.get("Numero Diagrama", "000000"),
            "revision_actual": datos.get("Revision Actual", "0"),
            "descripcion_revision": datos.get("Descripcion Revision", ""),
            "usar_nombre_heredado": datos.get("Usar Nombre Heredado", False),
            "nombre_base_heredado": datos.get("Nombre Base Heredado", ""),
            "dibujo": datos.get("Dibujó Original", datos.get("Dibujó", "AACR")),
            "reviso": datos.get("Revisó Original", datos.get("Revisó", "JAAB")),
            "fecha_original": datos.get("Fecha Original", fecha_hoy),
            "realizo_revision": datos.get("Realizó Revisión", datos.get("Dibujó", "AACR")),
            "fecha_revision": datos.get("Fecha Revisión", fecha_hoy),
        },
        "configuracion": {
            "modo_calculo": datos.get("Modo Calculo", "Estándar 75°C (Un solo voltaje)"),
            "tipo_equipo": datos.get("Tipo Equipo", "UPS"),
            "capacidad": datos.get("Capacidad UI", datos.get("Capacidad", "10 KVA")),
            "cap_custom": datos.get("Capacidad Custom UI", ""),
            "familia": datos.get("Familia UI", datos.get("Familia", "M1") or "HF"),
            "conn_in": datos.get("Conexion In", "Estrella"),
            "conn_out": datos.get("Conexion Out", "Estrella"),
            "voltaje_seleccionado_multi": datos.get("Voltaje Multi UI", ""),
            "voltaje_in": datos.get("Voltaje Req In UI", datos.get("Voltaje In", "127/220V")),
            "voltaje_out": datos.get("Voltaje Req Out UI", datos.get("Voltaje Out", "127/220V")),
            "voltaje_red": datos.get("Voltaje Red", "127/220V"),
            "bat_tipo": datos.get("Tipo Batería", "Plomo-ácido"),
            "bat_ubi": datos.get("Ubicación Batería", "Externo"),
            "trafo_in": datos.get("Trafo Entrada", "Ninguno") != "Ninguno",
            "tipo_trafo_in": datos.get("Trafo Entrada", "AT (Autotransformador)"),
            "trafo_out": datos.get("Trafo Salida", "Ninguno") != "Ninguno",
            "tipo_trafo_out": datos.get("Trafo Salida", "AT (Autotransformador)"),
            "gabinete_trafo": datos.get("Gabinete Doble Trafo", "Un Solo Gabinete"),
            "topologia": datos.get("Topología", "Unitario"),
            "cantidad_ups": str(datos.get("Cantidad UPS", "1")),
            "gabconx": datos.get("GABCONX", "No") == "Sí",
            "voltaje_gabconx": datos.get("Voltaje GABCONX", "127/220V"),
            "voltaje_gabpar": datos.get("Voltaje GABPAR", "127/220V"),
            "config_trafo_in": datos.get("Config Trafo In", "Capacidad total del sistema"),
            "filtro": datos.get("Filtro", "Ninguno"),
            "cap_filtro_acc": str(datos.get("Capacidad Filtro Acc", "N/A")),
            "bpe": datos.get("Bypass Externo", "No") == "Sí",
            "spv": datos.get("SPV", "No") == "Sí",
            "cap_spv": datos.get("Capacidad SPV", "100 kA"),
        },
        "ajustes_manuales": ajustes_manuales,
        "historial_revisiones": list(datos.get("Historial Revisiones", [])),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")

def generar_nombre_base(datos):
    # --- NOMENCLATURA PARA TRANSFORMADORES PUROS ---
    if datos["Tipo Equipo"] in ["TA", "AT"]:
        cap_num = int(datos["Capacidad"].replace(" KVA", ""))
        modelo = f"{datos['Tipo Equipo']}-30{cap_num:03d}"
        return f"DIAGRAMA UNIFILAR {modelo} {cap_num} KVA VE {datos['Voltaje In']} VS {datos['Voltaje Out']}".replace("/", "-")

    # --- NOMENCLATURA PARA FILTROS ACTIVOS (FAA Y CR FA) ---
    if datos["Tipo Equipo"] in ["FAA", "CR FA"]:
        cap_val = datos["Capacidad"]
        v_in = datos["Voltaje In"]
        sufijo = "L" if any(v in v_in for v in ["208", "220", "240", "120", "127"]) else "H"
        if datos["Tipo Equipo"] == "FAA":
            modelo = f"FAA-IND {cap_val}-{sufijo}"
            return f"DIAGRAMA UNIFILAR FILTRO ACTIVO {modelo} 3F, {cap_val}A, {v_in}".replace("/", "-")
        else:
            modelo = f"CR FA-IND {cap_val}-{sufijo}"
            return f"DIAGRAMA UNIFILAR COMPENSADOR {modelo} 3F, {cap_val}KVAR, {v_in}".replace("/", "-")
    capacidad_num = int(datos["Capacidad"].replace(" KVA", ""))
    num_ups = int(datos["Cantidad UPS"])
    prefijo = f"13{capacidad_num:02d}"
    
    if datos["Tipo Equipo"] == "AMCR":
        prefijo_eq = f"AMCR G3 23{capacidad_num:02d}"
        nombre = f"DIAGRAMA UNIFILAR {prefijo_eq} {capacidad_num}KVA 3F "
        
        if datos["Trafo Entrada"] != "Ninguno":
            t_tipo = "AT" if "AT" in datos["Trafo Entrada"] else "TA"
            nombre += f"+ {t_tipo}-30{capacidad_num:02d} "
            nombre += f"VE {datos['Voltaje Red']} VS {datos['Voltaje Out']}"
        else:
            if datos["Voltaje In"] == datos["Voltaje Out"]: nombre += f"VN {datos['Voltaje Out']}"
            else: nombre += f"VE {datos['Voltaje In']} VS {datos['Voltaje Out']}"
            
        if datos["SPV"] == "Sí":
            mapa_spv = {"50 kA": "3050", "100 kA": "3100", "200 kA": "3200", "400 kA": "3400", "530 kA": "3530"}
            nombre += f" + SPV-IND {mapa_spv.get(datos['Capacidad SPV'], '')}"
            
        if datos["Bypass Externo"] == "Sí": nombre += f" + BPE-IND 23{capacidad_num:02d}"
        if datos["Filtro"] != "Ninguno": nombre += f" + {obtener_modelo_filtro(datos['Filtro'], capacidad_num)}"
        return nombre.replace("/", "-")
        
    elif datos["Tipo Equipo"] == "CFR":
        prefijo_eq = f"CFR-IND {prefijo}"
        nombre = f"DIAGRAMA UNIFILAR PARA {num_ups} {prefijo_eq} {capacidad_num}KVA " if "Paralelo" in datos["Topología"] else f"DIAGRAMA UNIFILAR {prefijo_eq} {capacidad_num}KVA "
    else:
        familia_str = f" {datos['Familia']}" if datos['Familia'] else ""
        prefijo_eq = f"UPS-IND HF {prefijo}{familia_str}"
        nombre = f"DIAGRAMA UNIFILAR PARA {num_ups} {prefijo_eq} {capacidad_num}KVA 3F " if "Paralelo" in datos["Topología"] else f"DIAGRAMA UNIFILAR {prefijo_eq} {capacidad_num}KVA 3F "
        
    # --- LÓGICA INTELIGENTE PARA EL VOLTAJE DEL NOMBRE ---
    if "Paralelo" in datos["Topología"]:
        es_trafo_global_nom = (
            datos["GABCONX"] == "Sí"
            and datos.get("Trafo Entrada", "Ninguno") != "Ninguno"
            and datos.get("Config Trafo In") == "Capacidad total del sistema"
        )
        voltaje_in_sistema = datos["Voltaje Red"] if es_trafo_global_nom else (datos["Voltaje GABCONX"] if datos["GABCONX"] == "Sí" else datos["Voltaje In"])
        voltaje_out_sistema = datos["Voltaje GABPAR"]
    else:
        voltaje_in_sistema = datos["Voltaje In"]
        voltaje_out_sistema = datos["Voltaje Out"]

    if voltaje_in_sistema == voltaje_out_sistema: 
        nombre += f"VN {voltaje_out_sistema} "
    else: 
        nombre += f"VE {voltaje_in_sistema} VS {voltaje_out_sistema} "
    # ----------------------------------------------------
        
    if datos["SPV"] == "Sí":
        mapa_spv = {"50 kA": "3050", "100 kA": "3100", "200 kA": "3200", "400 kA": "3400", "530 kA": "3530"}
        nombre += f" + SPV-IND {mapa_spv.get(datos['Capacidad SPV'], '')}"
        
    if datos["Bypass Externo"] == "Sí": nombre += f" + BPE-IND {prefijo}"
    if "Litio" in datos["Tipo Batería"]: nombre += f" + BBIL-IND-HF-{prefijo}"
    elif datos["Tipo Batería"] == "Plomo-ácido": nombre += f" + BAT-IND-HF-{prefijo}"
    
    if datos["Filtro"] not in ["Ninguno", "FAA", "CR FA"]: 
        nombre += f" + {obtener_modelo_filtro(datos['Filtro'], capacidad_num)}"
    elif datos["Filtro"] in ["FAA", "CR FA"]:
        cap_val = datos["Capacidad Filtro Acc"]
        sufijo_f = "L" if any(v in voltaje_out_sistema for v in ["208", "220", "240", "120", "127"]) else "H"
        nombre += f" + {datos['Filtro']}-IND {cap_val}-{sufijo_f}"
        
    # --- LÓGICA INTELIGENTE PARA LA CAPACIDAD DE GABINETES PARALELOS ---
    if "Paralelo" in datos["Topología"]:
        if "Capacidad" in datos["Topología"]:
            capacidad_gabinetes = capacidad_num * num_ups
        else:
            capacidad_gabinetes = capacidad_num 
            
        nombre += f" + GABPAR-13{capacidad_gabinetes:02d}"
        
        if datos["GABCONX"] == "Sí": 
            nombre += f" + GABCONX-13{capacidad_gabinetes:02d}"
    # -------------------------------------------------------------------

    return nombre.replace("/", "-")

def obtener_indices_tabla(datos):
    indices = {}
    contador = 1
    
    if datos["Tipo Equipo"] == "AMCR":
        if datos["Trafo Entrada"] != "Ninguno":
            indices['ENTRADA_TRAFO'] = contador; contador += 1
            if datos["SPV"] == "Sí": indices['SPV'] = contador; contador += 1
            indices['TRAFO'] = contador; contador += 1
            indices['ENTRADA_AMCR'] = contador; contador += 1
        else:
            indices['ENTRADA_AMCR'] = contador; contador += 1
            if datos["SPV"] == "Sí": indices['SPV'] = contador; contador += 1
            
        if datos["Bypass Externo"] == "Sí": indices['BPE'] = contador; contador += 1
        indices['UPS'] = contador; contador += 1
        indices['SALIDA_UPS'] = contador; contador += 1
        if datos["Filtro"] != "Ninguno":
            indices['FILTRO'] = contador; contador += 1
            indices['SALIDA_FILTRO'] = contador; contador += 1
        return indices

    if "Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí":
        if datos["Trafo Entrada"] != "Ninguno" and datos.get("Config Trafo In") == "Capacidad total del sistema":
            indices['ENTRADA_TRAFO'] = contador; contador += 1
            indices['GABCONX'] = contador; contador += 1
        elif datos["Trafo Entrada"] != "Ninguno" and datos.get("Config Trafo In") == "Individual por UPS":
            indices['ENTRADA_GABCONX'] = contador; contador += 1
            indices['GABCONX'] = contador; contador += 1
            indices['ENTRADA_TRAFO'] = contador; contador += 1
        else:
            indices['ENTRADA_GABCONX'] = contador; contador += 1
            indices['GABCONX'] = contador; contador += 1
    indices['ENTRADA_UPS'] = contador; contador += 1
    if datos["SPV"] == "Sí": indices['SPV'] = contador; contador += 1
    if datos["Bypass Externo"] == "Sí": indices['BPE'] = contador; contador += 1
    indices['UPS'] = contador; contador += 1
    if datos["Tipo Batería"] != "Ninguna": indices['BATERIAS'] = contador; contador += 1
    indices['SALIDA_UPS'] = contador; contador += 1
    
    # --- 1ro: Procesamos Gabinete de Paralelaje ---
    if "Paralelo" in datos["Topología"]:
        indices['GABPAR'] = contador; contador += 1
        # Solo numeramos la salida de cables si NO hay filtro
        if datos["Filtro"] == "Ninguno":
            indices['SALIDA_GABPAR'] = contador; contador += 1
            
    # --- 2do: Procesamos Filtros ---
    if datos["Filtro"] in ["FAP", "FAPA"]:
        indices['FILTRO'] = contador; contador += 1
        indices['SALIDA_FILTRO'] = contador; contador += 1
    elif datos["Filtro"] in ["FAA", "CR FA"]:
        indices['ENTRADA_FILTRO_ACC'] = contador; contador += 1
        indices['FILTRO_ACC'] = contador; contador += 1
        indices['CARGA_ACC'] = contador; contador += 1
        
    return indices

def generar_secciones_tabla(datos, kva_u, num_ups, kva_tot, tipo_instalacion="Defecto", idx_tap=0):
    secciones = []

    def val_cfg(clave, por_defecto):
        k_especifica = f"{clave}_{tipo_instalacion}_{idx_tap}"
        if k_especifica in datos:
            return datos[k_especifica]
        if tipo_instalacion in ["Defecto", "Charola"] and idx_tap == 0 and clave in datos:
            return datos[clave]
        return por_defecto

    # --- TABLA EXCLUSIVA PARA TRANSFORMADORES PUROS (TA Y AT) ---
    if datos["Tipo Equipo"] in ["TA", "AT"]:
        cap_num = int(datos["Capacidad"].replace(" KVA", ""))
        modelo = f"{datos['Tipo Equipo']}-30{cap_num:03d}"
        nombre_completo = "AUTOTRANSFORMADOR" if datos["Tipo Equipo"] == "AT" else "TRANSFORMADOR DE AISLAMIENTO"
        v_in = datos["Voltaje In"]
        v_out = datos["Voltaje Out"]

        eng_in = calcular_ingenieria_trafo_puro(cap_num, v_in, tipo_instalacion)
        eng_out = calcular_ingenieria_trafo_puro(cap_num, v_out, tipo_instalacion)

        pr_in = val_cfg("PR_TRAFO_IN", eng_in['proteccion'])
        cf_in = val_cfg("CF_TRAFO_IN", eng_in['calibre_fase'])
        ct_in = val_cfg("CT_TRAFO_IN", eng_in['tierra'])
        hf_in = val_cfg("HF_TRAFO_IN", eng_in['hilos_fase'])
        ht_in = val_cfg("HT_TRAFO_IN", eng_in['hilos_tierra'])

        pr_out = val_cfg("PR_TRAFO_OUT", eng_out['proteccion'])
        cf_out = val_cfg("CF_TRAFO_OUT", eng_out['calibre_fase'])
        ct_out = val_cfg("CT_TRAFO_OUT", eng_out['tierra'])
        hf_out = val_cfg("HF_TRAFO_OUT", eng_out['hilos_fase'])
        ht_out = val_cfg("HT_TRAFO_OUT", eng_out['hilos_tierra'])

        lineas_in = [
            f"ENTRADA {modelo} {cap_num} KVA:", f"VOLTAJE: {v_in}", f"CORRIENTE: {eng_in['corriente']} AMP",
            f"PROTECCIÓN: 3 X {pr_in}A", f"{hf_in * 3}-CABLES CAL. {cf_in} (1 X FASE)" if hf_in == 1 else f"{hf_in * 3}-CABLES CAL. {cf_in} ({hf_in} X FASE)"
        ]
        if datos.get("Conexion In", "Estrella") == "Estrella":
            lineas_in.append(f"{hf_in}-CABLE CAL. {cf_in} (NEUTRO)" if hf_in == 1 else f"{hf_in}-CABLES CAL. {cf_in} (NEUTRO)")
        lineas_in.extend([f"{ht_in}-CABLE CAL. {ct_in} (TIERRA)" if ht_in == 1 else f"{ht_in}-CABLES CAL. {ct_in} (TIERRA)", "CABLES Y PROTECCIÓN SUMINISTRADO POR EL USUARIO"])

        lineas_eq = [nombre_completo, f"MOD. {modelo} {cap_num} KVA 3F", "MARCA INDUSTRONIC", f"VE: {v_in}", f"VS: {v_out}"]

        lineas_out = [
            f"SALIDA {modelo} {cap_num} KVA:", f"VOLTAJE: {v_out}", f"CORRIENTE: {eng_out['corriente']} AMP",
            f"PROTECCIÓN: 3 X {pr_out}A", f"{hf_out * 3}-CABLES CAL. {cf_out} (1 X FASE)" if hf_out == 1 else f"{hf_out * 3}-CABLES CAL. {cf_out} ({hf_out} X FASE)"
        ]
        if datos.get("Conexion Out", "Estrella") == "Estrella":
            lineas_out.append(f"{hf_out}-CABLE CAL. {cf_out} (NEUTRO)" if hf_out == 1 else f"{hf_out}-CABLES CAL. {cf_out} (NEUTRO)")
        lineas_out.extend([f"{ht_out}-CABLE CAL. {ct_out} (TIERRA)" if ht_out == 1 else f"{ht_out}-CABLES CAL. {ct_out} (TIERRA)", "CABLES Y PROTECCIÓN SUMINISTRADO POR EL USUARIO"])

        return [{"num": "1", "lineas": lineas_in}, {"num": "2", "lineas": lineas_eq}, {"num": "3", "lineas": lineas_out}]

    # --- TABLA DE 4 PUNTOS EXCLUSIVA PARA FAA Y CR FA ---
    if datos["Tipo Equipo"] in ["FAA", "CR FA"]:
        cap_val = datos["Capacidad"]
        v_in = datos["Voltaje In"]
        sufijo = "L" if any(v in v_in for v in ["208", "220", "240", "120", "127"]) else "H"
        eng = calcular_ingenieria_filtros(cap_val, v_in, datos["Tipo Equipo"], tipo_instalacion)

        pr_filt = val_cfg("PR_FILTRO", eng['proteccion'])
        cf_filt = val_cfg("CF_FILTRO", eng['calibre_fase'])
        cn_filt = val_cfg("CN_FILTRO", eng['calibre_neutro'])
        ct_filt = val_cfg("CT_FILTRO", eng['tierra'])
        hf_filt = val_cfg("HF_FILTRO", eng['hilos_fase'])
        hn_filt = val_cfg("HN_FILTRO", eng['hilos_neutro'])
        ht_filt = val_cfg("HT_FILTRO", eng['hilos_tierra'])

        if datos["Tipo Equipo"] == "FAA":
            modelo = f"FAA-IND {cap_val}-{sufijo}"
            txt_comp = f"CORRIENTE DE COMPENSACIÓN MÁXIMA = {cap_val} AMP"
            txt_equipo_cap = f"{cap_val} AMP 3 FASES"
        else:
            modelo = f"CR FA-IND {cap_val}-{sufijo}"
            txt_comp = f"POTENCIA REACTIVA COMPENSACION MAXIMA = {cap_val} kVAR"
            txt_equipo_cap = f"{cap_val} kVAR 3 FASES"

        return [
            {"num": "1", "lineas": ["ENTRADA DE ALIMENTACIÓN", f"VOLTAJE: {v_in}"]},
            {"num": "2", "lineas": [
                "CABLEADO FILTRO ACTIVO",
                txt_comp,
                f"PROTECCIÓN = 3 X {pr_filt} AMP",
                f"{hf_filt * 3}-CABLE CAL. {cf_filt} ({hf_filt} X FASE)",
                f"{hn_filt}-CABLE CAL. {cn_filt} ({hn_filt} X NEUTRO)",
                f"{ht_filt}-CABLE CAL. {ct_filt} ({ht_filt} X TIERRA)",
                "CABLEADO SUMINISTRADO POR EL USUARIO"
            ]},
            {"num": "3", "lineas": [modelo, "MARCA INDUSTRONIC", txt_equipo_cap, f"VOLTAJE NOMINAL: {v_in}"]},
            {"num": "4", "lineas": ["CARGA NO LINEAL", f"VOLTAJE: {v_in}"]}
        ]

    indices = obtener_indices_tabla(datos)

    # ------------------ LÓGICA EXCLUSIVA AMCR ------------------
    if datos["Tipo Equipo"] == "AMCR":
        modelo_equipo = f"AMCR G3 23{int(kva_u):02d}"

        if datos["Trafo Entrada"] != "Ninguno":
            t_tipo = "AT" if "AT" in datos["Trafo Entrada"] else "TA"
            modelo_trafo = f"{t_tipo}-30{int(kva_u)}"
            eng_trafo = calcular_ingenieria_pura(kva_u, datos["Voltaje Red"], False, "AMCR", tipo_instalacion)
            hf_t = val_cfg('HF_TRAFO_IN', eng_trafo['hilos_fase'])
            cf_t = val_cfg('CF_TRAFO_IN', eng_trafo['calibre_fase'])
            ht_t = val_cfg('HT_TRAFO_IN', eng_trafo['hilos_tierra'])
            ct_t = val_cfg('CT_TRAFO_IN', eng_trafo['tierra'])

            lineas_trafo = [
                f"ENTRADA A {modelo_trafo}:", f"VOLTAJE: {datos['Voltaje Red']} VCA", f"CORRIENTE = {eng_trafo['corriente']} AMP/FASE",
                f"PROTECCIÓN = 3 X {val_cfg('PR_TRAFO_IN', eng_trafo['proteccion'])} AMP",
                f"{hf_t * 3}-CABLES CAL. {cf_t} (1/FASE)"
            ]
            if "D" not in datos["Voltaje Red"]:
                lineas_trafo.append(f"{hf_t}-CABLE CAL. {cf_t} (1/NEUTRO)")
            lineas_trafo.extend([
                f"{ht_t}-CABLE CAL. {ct_t} (TIERRA)",
                "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
            ])
            secciones.append({"num": str(indices['ENTRADA_TRAFO']), "lineas": lineas_trafo})

            if datos["SPV"] == "Sí":
                mapa_spv = {"50 kA": "3050", "100 kA": "3100", "200 kA": "3200", "400 kA": "3400", "530 kA": "3530"}
                secciones.append({"num": str(indices['SPV']), "lineas": [
                    f"SPV-IND {mapa_spv.get(datos['Capacidad SPV'], '')}", "MARCA INDUSTRONIC", f"CAPACIDAD: {datos['Capacidad SPV']}",
                    f"VOLTAJE: {datos['Voltaje Red']} VCA",
                    "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
                ]})

            nombre_trafo_full = "AUTOTRANSFORMADOR" if "AT" in datos["Trafo Entrada"] else "TRANSFORMADOR DE AISLAMIENTO"
            secciones.append({"num": str(indices['TRAFO']), "lineas": [
                nombre_trafo_full, "MARCA INDUSTRONIC", f"{modelo_trafo} {int(kva_u)}KVA 3F",
                f"VE: {datos['Voltaje Red']} VCA", f"VS: {datos['Voltaje In']} VCA"
            ]})

            eng_amcr_in = calcular_ingenieria_pura(kva_u, datos["Voltaje In"], False, "AMCR", tipo_instalacion)
            hf_ai = val_cfg('HF_AMCR_IN', eng_amcr_in['hilos_fase'])
            cf_ai = val_cfg('CF_AMCR_IN', eng_amcr_in['calibre_fase'])
            ht_ai = val_cfg('HT_AMCR_IN', eng_amcr_in['hilos_tierra'])
            ct_ai = val_cfg('CT_AMCR_IN', eng_amcr_in['tierra'])

            lineas_amcr_in = [
                f"ENTRADA DE {modelo_equipo}:", f"VOLTAJE: {datos['Voltaje In']} VCA", f"CORRIENTE = {eng_amcr_in['corriente']} AMP/FASE",
                f"{hf_ai * 3}-CABLES CAL. {cf_ai} (1/FASE)"
            ]
            if "D" not in datos["Voltaje In"]:
                lineas_amcr_in.append(f"{hf_ai}-CABLE CAL. {cf_ai} (1/NEUTRO)")
            lineas_amcr_in.extend([
                f"{ht_ai}-CABLE CAL. {ct_ai} (TIERRA)",
                "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
            ])
            secciones.append({"num": str(indices['ENTRADA_AMCR']), "lineas": lineas_amcr_in})
        else:
            eng_amcr_in = calcular_ingenieria_pura(kva_u, datos["Voltaje In"], False, "AMCR", tipo_instalacion)
            hf_ai = val_cfg('HF_AMCR_IN', eng_amcr_in['hilos_fase'])
            cf_ai = val_cfg('CF_AMCR_IN', eng_amcr_in['calibre_fase'])
            ht_ai = val_cfg('HT_AMCR_IN', eng_amcr_in['hilos_tierra'])
            ct_ai = val_cfg('CT_AMCR_IN', eng_amcr_in['tierra'])

            lineas_amcr_in = [
                f"ENTRADA A {modelo_equipo}:", f"VOLTAJE: {datos['Voltaje In']} VCA", f"CORRIENTE = {eng_amcr_in['corriente']} AMP/FASE",
                f"PROTECCIÓN = 3 X {val_cfg('PR_AMCR_IN', eng_amcr_in['proteccion'])} AMP",
                f"{hf_ai * 3}-CABLES CAL. {cf_ai} (1/FASE)"
            ]
            if "D" not in datos["Voltaje In"]:
                lineas_amcr_in.append(f"{hf_ai}-CABLE CAL. {cf_ai} (1/NEUTRO)")
            lineas_amcr_in.extend([
                f"{ht_ai}-CABLE CAL. {ct_ai} (TIERRA)",
                "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
            ])
            secciones.append({"num": str(indices['ENTRADA_AMCR']), "lineas": lineas_amcr_in})

            if datos["SPV"] == "Sí":
                mapa_spv = {"50 kA": "3050", "100 kA": "3100", "200 kA": "3200", "400 kA": "3400", "530 kA": "3530"}
                secciones.append({"num": str(indices['SPV']), "lineas": [
                    f"SPV-IND {mapa_spv.get(datos['Capacidad SPV'], '')}", "MARCA INDUSTRONIC", f"CAPACIDAD: {datos['Capacidad SPV']}",
                    f"VOLTAJE: {datos['Voltaje In']} VCA",
                    "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
                ]})

        if datos["Bypass Externo"] == "Sí":
            secciones.append({"num": str(indices.get('BPE', '')), "lineas": [
                f"GABINETE DE BYPASS EXTERNO BPE-IND 23{int(kva_u):02d}", "MARCA INDUSTRONIC", f"CAPACIDAD: {int(kva_u)} KVA", f"VN: {datos['Voltaje Out']} VCA",
                "CABLEADO SUMINISTRADO POR EL USUARIO"
            ]})

        secciones.append({"num": str(indices['UPS']), "lineas": [modelo_equipo, "MARCA INDUSTRONIC", f"{int(kva_u)} KVA 3 FASES"]})

        eng_amcr_out = calcular_ingenieria_pura(kva_u, datos["Voltaje Out"], False, "AMCR", tipo_instalacion)
        pr_amcr_out = val_cfg("PR_AMCR_OUT", eng_amcr_out['proteccion'])
        hf_ao = val_cfg('HF_AMCR_OUT', eng_amcr_out['hilos_fase'])
        cf_ao = val_cfg('CF_AMCR_OUT', eng_amcr_out['calibre_fase'])
        ht_ao = val_cfg('HT_AMCR_OUT', eng_amcr_out['hilos_tierra'])
        ct_ao = val_cfg('CT_AMCR_OUT', eng_amcr_out['tierra'])

        lineas_salida = [f"SALIDA DE {modelo_equipo}:", f"VOLTAJE: {datos['Voltaje Out']} VCA", f"CORRIENTE = {eng_amcr_out['corriente']} AMP/FASE"]
        if datos["Filtro"] == "Ninguno":
            lineas_salida.append(f"PROTECCIÓN = 3 X {pr_amcr_out} AMP")

        lineas_salida.append(f"{hf_ao * 3}-CABLES CAL. {cf_ao} (1/FASE)")
        if "D" not in datos["Voltaje Out"]:
            lineas_salida.append(f"{hf_ao}-CABLE CAL. {cf_ao} (1/NEUTRO)")
        lineas_salida.extend([
            f"{ht_ao}-CABLE CAL. {ct_ao} (TIERRA)",
            "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
        ])
        secciones.append({"num": str(indices['SALIDA_UPS']), "lineas": lineas_salida})

        if datos["Filtro"] != "Ninguno":
            modelo_filtro = obtener_modelo_filtro(datos["Filtro"], kva_u)
            secciones.append({"num": str(indices['FILTRO']), "lineas": [
                modelo_filtro, "MARCA INDUSTRONIC", f"{kva_u} KVA 3 FASES", f"VOLTAJE NOMINAL: {datos['Voltaje Out']} VCA",
                "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
            ]})

            lineas_salida_filtro = [
                f"SALIDA {modelo_filtro}", f"VOLTAJE: {datos['Voltaje Out']} VCA", f"CORRIENTE = {eng_amcr_out['corriente']} AMP/FASE",
                f"PROTECCIÓN = 3 X {eng_amcr_out['proteccion']} AMP",
                f"{hf_ao * 3}-CABLES CAL. {cf_ao} (1/FASE)"
            ]
            if "D" not in datos["Voltaje Out"]:
                lineas_salida_filtro.append(f"{hf_ao}-CABLES CAL. {cf_ao} (NEUTRO)")
            lineas_salida_filtro.extend([
                f"{ht_ao}-CABLE CAL. {ct_ao} (TIERRA)",
                "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
            ])
            secciones.append({"num": str(indices['SALIDA_FILTRO']), "lineas": lineas_salida_filtro})

        return secciones

    # ------------------ LÓGICA NORMAL UPS / CFR ------------------
    if datos["Tipo Equipo"] == "CFR":
        modelo_equipo = f"CFR-IND 13{int(kva_u):02d}"
        fases_txt = "3 FASES"
    else:
        familia_str = f" {datos['Familia']}" if datos['Familia'] else ""
        modelo_equipo = f"UPS-IND-HF-13{int(kva_u):02d}{familia_str}"
        fases_txt = "3 FASES"

    contador = 1
    es_trafo_global = datos["Trafo Entrada"] != "Ninguno" and datos.get("Config Trafo In") == "Capacidad total del sistema"
    es_trafo_indiv = datos["Trafo Entrada"] != "Ninguno" and datos.get("Config Trafo In") == "Individual por UPS"

    if "Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí":
        if es_trafo_global:
            eng = calcular_ingenieria_pura(kva_tot, datos["Voltaje Red"], True, datos["Tipo Equipo"], tipo_instalacion)
            pr_in = val_cfg("PR_TRAFO_IN", eng['proteccion'])
            cf_in = val_cfg("CF_TRAFO_IN", eng['calibre_fase'])
            ct_in = val_cfg("CT_TRAFO_IN", eng['tierra'])
            hf_in = val_cfg("HF_TRAFO_IN", eng['hilos_fase'])
            ht_in = val_cfg("HT_TRAFO_IN", eng['hilos_tierra'])
            t_tipo = "AT" if "AT" in datos["Trafo Entrada"] else "TA"

            lineas_in = [
                f"ENTRADA DE {t_tipo} 30{int(kva_tot):03d}:" if kva_tot >= 100 else f"ENTRADA DE {t_tipo} 300{int(kva_tot):02d}:",
                f"VOLTAJE: {datos['Voltaje Red']} VCA", f"CORRIENTE = {eng['corriente']} AMP/FASE",
                f"PROTECCIÓN = 3 X {pr_in} AMP", f"{hf_in * 3}-CABLES CAL. {cf_in} ({hf_in} X FASE)"
            ]
            if "D" not in datos["Voltaje Red"]:
                lineas_in.append(f"{hf_in}-CABLES CAL. {cf_in} (NEUTRO)")
            lineas_in.extend([f"{ht_in}-CABLE{'S' if ht_in > 1 else ''} CAL. {ct_in} (TIERRA)", "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"])
            secciones.append({"num": str(contador), "lineas": lineas_in})
            contador += 1
        else:
            eng = calcular_ingenieria_pura(kva_tot, datos["Voltaje GABCONX"], True, datos["Tipo Equipo"], tipo_instalacion)
            pr_in = val_cfg("PR_GABCONX_IN", eng['proteccion'])
            cf_in = val_cfg("CF_GABCONX_IN", eng['calibre_fase'])
            ct_in = val_cfg("CT_GABCONX_IN", eng['tierra'])
            hf_in = val_cfg("HF_GABCONX_IN", eng['hilos_fase'])
            ht_in = val_cfg("HT_GABCONX_IN", eng['hilos_tierra'])

            lineas_in = [
                "ENTRADA A GABINETE DE CONEXION", f"VOLTAJE: {datos['Voltaje GABCONX']} VCA", f"CORRIENTE = {eng['corriente']} AMP/FASE",
                f"PROTECCIÓN = 3 X {pr_in} AMP", f"{hf_in * 3}-CABLES CAL. {cf_in} ({hf_in} X FASE)"
            ]
            if "D" not in datos["Voltaje GABCONX"]:
                lineas_in.append(f"{hf_in}-CABLES CAL. {cf_in} (NEUTRO)")
            lineas_in.extend([f"{ht_in}-CABLE{'S' if ht_in > 1 else ''} CAL. {ct_in} (TIERRA)", "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"])
            secciones.append({"num": str(contador), "lineas": lineas_in})
            contador += 1

        secciones.append({"num": str(contador), "lineas": [
            "GABINETE DE CONEXION", f"PARA {num_ups} {datos['Tipo Equipo']}-{int(kva_u)} VN: {datos['Voltaje GABCONX']} VCA", "MARCA INDUSTRONIC"
        ]})
        contador += 1

        if es_trafo_indiv:
            eng = calcular_ingenieria_pura(kva_u, datos["Voltaje GABCONX"], False, datos["Tipo Equipo"], tipo_instalacion)
            cf_in = val_cfg("CF_TRAFO_IN", eng['calibre_fase'])
            ct_in = val_cfg("CT_TRAFO_IN", eng['tierra'])
            hf_in = val_cfg("HF_TRAFO_IN", eng['hilos_fase'])
            ht_in = val_cfg("HT_TRAFO_IN", eng['hilos_tierra'])
            t_tipo = "AT" if "AT" in datos["Trafo Entrada"] else "TA"

            lineas_t_indiv = [
                f"ENTRADA DE {t_tipo} 30{int(kva_u):03d}:" if kva_u >= 100 else f"ENTRADA DE {t_tipo} 300{int(kva_u):02d}:",
                f"VOLTAJE: {datos['Voltaje GABCONX']} VCA", f"CORRIENTE = {eng['corriente']} AMP/FASE",
                f"{hf_in * 3}-CABLES CAL. {cf_in} ({hf_in} X FASE)"
            ]
            if "D" not in datos["Voltaje GABCONX"]:
                lineas_t_indiv.append(f"{hf_in}-CABLES CAL. {cf_in} (NEUTRO)")
            lineas_t_indiv.extend([f"{ht_in}-CABLE{'S' if ht_in > 1 else ''} CAL. {ct_in} (TIERRA)", "CABLEADO INCLUIDO"])
            secciones.append({"num": str(contador), "lineas": lineas_t_indiv})
            contador += 1

    voltaje_in_real = datos["Voltaje In"]
    lleva_prot_entrada_ups = not ("Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí")
    eng = calcular_ingenieria_pura(kva_u, voltaje_in_real, lleva_prot_entrada_ups, datos["Tipo Equipo"], tipo_instalacion)
    pr_in_ups = val_cfg("PR_UPS_IN", eng['proteccion']) if lleva_prot_entrada_ups else eng['proteccion']
    cf_in_ups = val_cfg("CF_UPS_IN", eng['calibre_fase'])
    ct_in_ups = val_cfg("CT_UPS_IN", eng['tierra'])
    hf_in_ups = val_cfg("HF_UPS_IN", eng['hilos_fase'])
    ht_in_ups = val_cfg("HT_UPS_IN", eng['hilos_tierra'])

    titulo_in = f"ENTRADA A {modelo_equipo}" if datos["Tipo Equipo"] == "CFR" else f"ENTRADA DE {modelo_equipo}"
    if datos["Trafo Entrada"] != "Ninguno" and datos["Tipo Equipo"] == "CFR" and not ("Paralelo" in datos["Topología"]):
        t_tipo = "AT" if "AT" in datos["Trafo Entrada"] else "TA"
        titulo_in += f" / {t_tipo}-30{int(kva_u)}:"
    else:
        titulo_in += ":"

    lineas_entrada_ups = [titulo_in, f"VOLTAJE: {voltaje_in_real} VCA", f"CORRIENTE = {eng['corriente']} AMP/FASE"]
    if lleva_prot_entrada_ups:
        lineas_entrada_ups.append(f"PROTECCIÓN = 3 X {pr_in_ups} AMP")
    lineas_entrada_ups.append(f"{hf_in_ups * 3}-CABLES CAL. {cf_in_ups} ({hf_in_ups} X FASE)")
    if "D" not in datos["Voltaje In"]:
        lineas_entrada_ups.append(f"{hf_in_ups}-CABLES CAL. {cf_in_ups} (NEUTRO)")
    lineas_entrada_ups.extend([
        f"{ht_in_ups}-CABLE{'S' if ht_in_ups > 1 else ''} CAL. {ct_in_ups} (TIERRA)",
        "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO" if lleva_prot_entrada_ups else "CABLEADO INCLUIDO"
    ])
    secciones.append({"num": str(contador), "lineas": lineas_entrada_ups})
    contador += 1

    if datos["SPV"] == "Sí":
        mapa_spv = {"50 kA": "3050", "100 kA": "3100", "200 kA": "3200", "400 kA": "3400", "530 kA": "3530"}
        v_spv_real = datos["Voltaje Red"] if (datos["GABCONX"] == "Sí" and es_trafo_global) else (datos["Voltaje GABCONX"] if datos["GABCONX"] == "Sí" else datos["Voltaje In"])
        secciones.append({"num": str(contador), "lineas": [
            f"SPV-IND {mapa_spv.get(datos['Capacidad SPV'], '')}", "MARCA INDUSTRONIC", f"CAPACIDAD: {datos['Capacidad SPV']}",
            f"VOLTAJE: {v_spv_real} VCA", "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
        ]})
        contador += 1

    if datos["Bypass Externo"] == "Sí":
        eng = calcular_ingenieria_pura(kva_u, datos["Voltaje Out"], False, datos["Tipo Equipo"], tipo_instalacion)
        lineas_bpe = [
            f"GABINETE DE BYPASS EXTERNO BPE-IND-13{int(kva_u)}", f"CAPACIDAD: {kva_u} KVA", f"VOLTAJE: {datos['Voltaje Out']} VCA",
            f"CORRIENTE: {eng['corriente']} AMP/FASE", f"{eng['hilos_fase'] * 3}-CABLES CAL. {eng['calibre_fase']} ({eng['hilos_fase']} X FASE)"
        ]
        if "D" not in datos["Voltaje Out"]:
            lineas_bpe.append(f"{eng['hilos_neutro']}-CABLES CAL. {eng['calibre_neutro']} (NEUTRO)")
        lineas_bpe.extend([
            f"{eng['hilos_tierra']}-CABLE{'S' if eng['hilos_tierra'] > 1 else ''} CAL. {eng['tierra']} (TIERRA)",
            "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
        ])
        secciones.append({"num": str(contador), "lineas": lineas_bpe})
        contador += 1

    secciones.append({"num": str(contador), "lineas": [modelo_equipo, "MARCA INDUSTRONIC", f"{kva_u} KVA {fases_txt}"]})
    contador += 1

    if datos["Tipo Batería"] != "Ninguna":
        bus_v = "BUS DE VOLTAJE AJUSTABLE"
        if datos["Tipo Batería"] == "Litio":
            if datos["Familia"] == "M1":
                bus_v = "+/- 240 VCD"
            elif datos["Familia"] in ["N1", "R1"]:
                bus_v = "480 VCD"
        elif datos["Familia"] == "MR1":
            bus_v = "+/- 120 VCD"

        bat_title = "BANCO DE BATERIAS DE LITIO" if datos["Tipo Batería"] == "Litio" else f"BANCO DE BATERIAS {datos['Ubicación Batería'].upper()}"
        secciones.append({"num": str(contador), "lineas": [bat_title, bus_v, "PROTECCIÓN Y CABLEADO INCLUIDO"]})
        contador += 1

    eng = calcular_ingenieria_pura(kva_u, datos["Voltaje Out"], False, datos["Tipo Equipo"], tipo_instalacion)
    es_salida_final_ups = datos["Filtro"] == "Ninguno" and "Paralelo" not in datos["Topología"]
    pr_ups = val_cfg("PR_UPS_OUT", eng['proteccion'])
    cf_ups = val_cfg("CF_UPS_OUT", eng['calibre_fase'])
    ct_ups = val_cfg("CT_UPS_OUT", eng['tierra'])
    hf_ups = val_cfg("HF_UPS_OUT", eng['hilos_fase'])
    ht_ups = val_cfg("HT_UPS_OUT", eng['hilos_tierra'])

    lineas_salida_ups = [f"SALIDA {modelo_equipo}:" if datos["Tipo Equipo"] == "CFR" else f"SALIDA DE {modelo_equipo}:", f"VOLTAJE: {datos['Voltaje Out']} VCA", f"CORRIENTE: {eng['corriente']} AMP/FASE"]
    if es_salida_final_ups:
        lineas_salida_ups.append(f"PROTECCION: 3 X {pr_ups} AMP")
    lineas_salida_ups.append(f"{hf_ups * 3}-CABLES CAL. {cf_ups} ({hf_ups} X FASE)")
    if "D" not in datos["Voltaje Out"]:
        lineas_salida_ups.append(f"{hf_ups}-CABLE{'S' if hf_ups > 1 else ''} CAL. {cf_ups} ({hf_ups} X NEUTRO)")
    lineas_salida_ups.extend([
        f"{ht_ups}-CABLE{'S' if ht_ups > 1 else ''} CAL. {ct_ups} (TIERRA)",
        "PROTECCION Y CABLEADO SUMINISTRADO POR EL USUARIO"
    ])
    secciones.append({"num": str(contador), "lineas": lineas_salida_ups})
    contador += 1

    if "Paralelo" in datos["Topología"]:
        tipo_par = "REDUNDANCIA" if "Redundante" in datos["Topología"] else "CAPACIDAD"
        secciones.append({"num": str(contador), "lineas": [
            f"GABINETE DE PARALELAJE POR {tipo_par}", f"CAPACIDAD PARA {kva_tot} KVA", "MARCA INDUSTRONIC"
        ]})
        contador += 1

        if datos["Filtro"] == "Ninguno":
            eng = calcular_ingenieria_pura(kva_tot, datos["Voltaje GABPAR"], False, datos["Tipo Equipo"], tipo_instalacion)
            pr_par = val_cfg("PR_GABPAR_OUT", eng['proteccion'])
            cf_par = val_cfg("CF_GABPAR_OUT", eng['calibre_fase'])
            ct_par = val_cfg("CT_GABPAR_OUT", eng['tierra'])
            hf_par = val_cfg("HF_GABPAR_OUT", eng['hilos_fase'])
            ht_par = val_cfg("HT_GABPAR_OUT", eng['hilos_tierra'])

            lineas_gabpar = [
                f"SALIDA GABPAR-13{int(kva_tot)}", f"VOLTAJE: {datos['Voltaje GABPAR']} VCA", f"CORRIENTE = {eng['corriente']} AMP/FASE",
                f"PROTECCIÓN = 3 X {pr_par} AMP", f"{hf_par * 3}-CABLES CAL. {cf_par} ({hf_par} X FASE)"
            ]
            if "D" not in datos["Voltaje GABPAR"]:
                lineas_gabpar.append(f"{hf_par}-CABLES CAL. {cf_par} (NEUTRO)")
            lineas_gabpar.extend([
                f"{ht_par}-CABLE{'S' if ht_par > 1 else ''} CAL. {ct_par} (TIERRA)",
                "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
            ])
            secciones.append({"num": str(contador), "lineas": lineas_gabpar})
            contador += 1

    if datos["Filtro"] in ["FAP", "FAPA"]:
        kva_filtro = kva_tot if "Paralelo" in datos["Topología"] else kva_u
        v_filtro_out = datos["Voltaje GABPAR"] if "Paralelo" in datos["Topología"] else datos["Voltaje Out"]

        modelo_filtro = obtener_modelo_filtro(datos["Filtro"], kva_filtro)
        secciones.append({"num": str(contador), "lineas": [
            modelo_filtro, "MARCA INDUSTRONIC", f"{kva_filtro} KVA 3 FASES", f"VOLTAJE NOMINAL: {v_filtro_out} VCA",
            "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
        ]})
        contador += 1

        eng_f_pasivo = calcular_ingenieria_pura(kva_filtro, v_filtro_out, False, datos["Tipo Equipo"], tipo_instalacion)
        pr_filtro = eng_f_pasivo['proteccion']
        cf_filtro = eng_f_pasivo['calibre_fase']
        ct_filtro = eng_f_pasivo['tierra']
        hf_filtro = eng_f_pasivo['hilos_fase']
        ht_filtro = eng_f_pasivo['hilos_tierra']

        lineas_salida_filtro = [
            f"SALIDA {modelo_filtro}", f"VOLTAJE: {v_filtro_out} VCA", f"CORRIENTE = {eng_f_pasivo['corriente']} AMP/FASE",
            f"PROTECCIÓN = 3 X {pr_filtro} AMP", f"{hf_filtro * 3}-CABLES CAL. {cf_filtro} ({hf_filtro} X FASE)"
        ]
        if "D" not in v_filtro_out:
            lineas_salida_filtro.append(f"{hf_filtro}-CABLES CAL. {cf_filtro} (NEUTRO)")
        lineas_salida_filtro.extend([f"{ht_filtro}-CABLE{'S' if ht_filtro > 1 else ''} CAL. {ct_filtro} (TIERRA)", "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"])
        secciones.append({"num": str(contador), "lineas": lineas_salida_filtro})
        contador += 1

    elif datos["Filtro"] in ["FAA", "CR FA"]:
        cap_val = datos["Capacidad Filtro Acc"]
        v_out_filtro_acc = datos["Voltaje GABPAR"] if "Paralelo" in datos["Topología"] else datos["Voltaje Out"]
        sufijo = "L" if any(v in v_out_filtro_acc for v in ["208", "220", "240", "120", "127"]) else "H"
        eng_f = calcular_ingenieria_filtros(cap_val, v_out_filtro_acc, datos["Filtro"], tipo_instalacion)
        pr_filt = val_cfg("PR_FILTRO_ACC", eng_f['proteccion'])
        cf_filt = val_cfg("CF_FILTRO_ACC", eng_f['calibre_fase'])
        cn_filt = val_cfg("CN_FILTRO_ACC", eng_f['calibre_neutro'])
        ct_filt = val_cfg("CT_FILTRO_ACC", eng_f['tierra'])
        hf_filt = val_cfg("HF_FILTRO_ACC", eng_f['hilos_fase'])
        hn_filt = val_cfg("HN_FILTRO_ACC", eng_f['hilos_neutro'])
        ht_filt = val_cfg("HT_FILTRO_ACC", eng_f['hilos_tierra'])

        if datos["Filtro"] == "FAA":
            modelo_f = f"FAA-IND {cap_val}-{sufijo}"
            txt_comp = f"CORRIENTE DE COMPENSACIÓN MÁXIMA = {cap_val} AMP"
            txt_eq = f"{cap_val} AMP 3 FASES"
        else:
            modelo_f = f"CR FA-IND {cap_val}-{sufijo}"
            txt_comp = f"POTENCIA REACTIVA COMPENSACION MAXIMA = {cap_val} kVAR"
            txt_eq = f"{cap_val} kVAR 3 FASES"

        secciones.append({"num": str(contador), "lineas": [
            f"ENTRADA {modelo_f}", f"VOLTAJE: {v_out_filtro_acc}", "CABLEADO FILTRO ACTIVO", txt_comp, f"PROTECCIÓN = 3 X {pr_filt} AMP",
            f"{hf_filt * 3}-CABLE CAL. {cf_filt} (1 X FASE)" if hf_filt == 1 else f"{hf_filt * 3}-CABLES CAL. {cf_filt} ({hf_filt} X FASE)",
            f"{hn_filt}-CABLE CAL. {cn_filt} (1 X NEUTRO)" if hn_filt == 1 else f"{hn_filt}-CABLES CAL. {cn_filt} ({hn_filt} X NEUTRO)",
            f"{ht_filt}-CABLE CAL. {ct_filt} (1 X TIERRA)" if ht_filt == 1 else f"{ht_filt}-CABLES CAL. {ct_filt} ({ht_filt} X TIERRA)",
            "CABLEADO SUMINISTRADO POR EL USUARIO"
        ]})
        contador += 1
        secciones.append({"num": str(contador), "lineas": [modelo_f, "MARCA INDUSTRONIC", txt_eq, f"VOLTAJE NOMINAL: {v_out_filtro_acc}"]})
        contador += 1

        kva_espejo = kva_tot if "Paralelo" in datos["Topología"] else kva_u
        pr_par_temp = calcular_ingenieria_pura(kva_tot, datos["Voltaje GABPAR"], False, datos["Tipo Equipo"], tipo_instalacion)['proteccion']
        pr_espejo = pr_par_temp if "Paralelo" in datos["Topología"] else (pr_ups if pr_ups > 0 else calcular_ingenieria_pura(kva_espejo, v_out_filtro_acc, False, datos["Tipo Equipo"], tipo_instalacion)['proteccion'])

        lineas_espejo = [
            "CARGA NO LINEAL",
            f"VOLTAJE: {v_out_filtro_acc}",
            f"PROTECCION: 3 X {pr_espejo} AMP",
            "CABLEADO SUMINISTRADO POR EL USUARIO"
        ]
        secciones.append({"num": str(contador), "lineas": lineas_espejo})
        contador += 1

    return secciones

# ==========================================
#   ARQUITECTURA DE CACHÉ EN RAM (DXF / FUENTES / IMÁGENES)
# ==========================================
MAPA_BLOQUES_DXF = {
    "BLK_BREAKER": "breaker_proteccion.dxf",
    "BLK_SPV": "spv_industronic.dxf",
    "BLK_FAP": "fap_industronic.dxf",
    "BLK_FAPA": "fapa_industronic.dxf",
    "BLK_FILTRO_ACC": "filtro_activo_accesorio.dxf",
    "BLK_UPS": "ups_industronic.dxf",
    "BLK_CFR": "cfr_industronic.dxf",
    "BLK_AMCR": "amcr_industronic.dxf",
    "BLK_TRAFO_AT": "trafo_at.dxf",
    "BLK_TRAFO_TA": "trafo_ta.dxf",
    "BLK_TRAFO_AT_UNITARIO": "trafo_at_unitario.dxf",
    "BLK_TRAFO_TA_UNITARIO": "trafo_ta_unitario.dxf",
    "BLK_CHASIS": "chasis.dxf",
    "BLK_BPE_1": "bpe_1.dxf",
    "BLK_BPE_AMCR": "bpe_amcr.dxf",
    "BLK_BPE_CHASIS": "bpe_chasis.dxf",
    "BLK_BANCO_PLOMO_EXT": "banco_plomo_ext.dxf",
    "BLK_BANCO_PLOMO_INT": "banco_plomo_int.dxf",
    "BLK_BANCO_LITIO": "banco_litio.dxf",
    "BLK_MARCO": "marco_industronic.dxf",
}
for _i in range(2, 5):
    MAPA_BLOQUES_DXF[f"BLK_GAB_CONEXION_{_i}"] = f"gab_conexion_{_i}.dxf"
    MAPA_BLOQUES_DXF[f"BLK_GABCONX_{_i}_TA_INDIV"] = f"gabconx_{_i}_ta_indiv.dxf"
    MAPA_BLOQUES_DXF[f"BLK_GABCONX_{_i}_AT_INDIV"] = f"gabconx_{_i}_at_indiv.dxf"
    MAPA_BLOQUES_DXF[f"BLK_CONEXION_DIRECTA_{_i}"] = f"conexion_directa_{_i}.dxf"
    MAPA_BLOQUES_DXF[f"BLK_GAB_PARALELO_{_i}"] = f"gab_paralelo_{_i}.dxf"
    MAPA_BLOQUES_DXF[f"BLK_GAB_PARALELO_{_i}_AT"] = f"gab_paralelo_{_i}_at.dxf"
    MAPA_BLOQUES_DXF[f"BLK_GAB_PARALELO_{_i}_TA"] = f"gab_paralelo_{_i}_ta.dxf"
    MAPA_BLOQUES_DXF[f"BLK_TRAFO_DIRECTA_{_i}_AT"] = f"trafo_directa_{_i}_at.dxf"
    MAPA_BLOQUES_DXF[f"BLK_TRAFO_DIRECTA_{_i}_TA"] = f"trafo_directa_{_i}_ta.dxf"


def _extraer_entidades_limpias(doc_origen):
    entidades_peligrosas = {"SOLID", "HATCH", "DIMENSION", "LEADER", "MULTILEADER", "WIPEOUT"}
    textos_fantasma = {"000000"}
    limpias = []
    for entity in doc_origen.modelspace():
        tipo = entity.dxftype()
        if tipo in entidades_peligrosas:
            continue
        if tipo == "TEXT" and hasattr(entity.dxf, "text") and str(entity.dxf.text).strip() in textos_fantasma:
            continue
        if tipo == "MTEXT" and hasattr(entity, "text") and str(entity.text).strip() in textos_fantasma:
            continue
        limpias.append(entity)
    return limpias


def _resolver_carpeta(carpeta_relativa: str) -> Path:
    base_script = Path(__file__).resolve().parent / carpeta_relativa
    if base_script.exists():
        return base_script
    return Path(carpeta_relativa)


@st.cache_resource(show_spinner=False)
def cargar_bloques_dxf(carpeta_bloques: str = CARPETA_BLOQUES):
    """Lee y parsea todos los bloques DXF desde disco una sola vez al arrancar el servidor."""
    bloques = {}
    ruta_dir = _resolver_carpeta(carpeta_bloques)
    if not ruta_dir.exists():
        return bloques

    for archivo in ruta_dir.glob("*.dxf"):
        try:
            doc_origen = ezdxf.readfile(str(archivo))
            registro = {
                "doc": doc_origen,
                "entidades": _extraer_entidades_limpias(doc_origen),
            }
            bloques[archivo.name] = registro
            bloques[archivo.stem] = registro
            bloques[archivo.name.lower()] = registro
            bloques[archivo.stem.lower()] = registro
        except Exception:
            continue
    return bloques


@st.cache_data(show_spinner=False)
def cargar_imagenes_componentes(carpeta_recursos: str = CARPETA_BLOQUES):
    """Precarga en RAM imágenes estáticas de referencia (PNG/JPG) si existen en el proyecto."""
    imagenes = {}
    ruta_dir = _resolver_carpeta(carpeta_recursos)
    if not ruta_dir.exists():
        return imagenes
    for patron in ("*.png", "*.jpg", "*.jpeg"):
        for archivo in ruta_dir.glob(patron):
            try:
                imagenes[archivo.name] = archivo.read_bytes()
            except Exception:
                continue
    return imagenes


@st.cache_resource(show_spinner=False)
def inicializar_fuente_cad():
    """Registra la fuente ARIALBD.TTF una única vez en memoria para Matplotlib y ezdxf."""
    ruta_fuente = Path(__file__).resolve().parent / "ARIALBD.TTF"
    if not ruta_fuente.exists():
        ruta_fuente = Path("ARIALBD.TTF").resolve()

    if ruta_fuente.exists():
        try:
            fm.fontManager.addfont(str(ruta_fuente))
            prop = fm.FontProperties(fname=str(ruta_fuente))
            try:
                from ezdxf import fonts
                fonts.font_manager.add_font(str(ruta_fuente))
            except Exception:
                pass
            return prop.get_name()
        except Exception:
            return "sans-serif"
    return "sans-serif"


def registrar_bloque(doc, archivo_dxf, nombre_bloque, catalogo_bloques=None):
    """Copia un bloque preprocesado desde el diccionario en RAM hacia el documento actual."""
    if nombre_bloque in doc.blocks:
        return True

    catalogo = catalogo_bloques if catalogo_bloques is not None else cargar_bloques_dxf(CARPETA_BLOQUES)
    item = catalogo.get(archivo_dxf) or catalogo.get(str(archivo_dxf).lower())

    # Fallback por si se agregó un archivo DXF nuevo en caliente sin reiniciar el servidor
    if item is None:
        ruta_fallback = _resolver_carpeta(CARPETA_BLOQUES) / archivo_dxf
        if not ruta_fallback.exists():
            return False
        try:
            doc_nuevo = ezdxf.readfile(str(ruta_fallback))
            item = {"doc": doc_nuevo, "entidades": _extraer_entidades_limpias(doc_nuevo)}
            catalogo[archivo_dxf] = item
            catalogo[str(archivo_dxf).lower()] = item
        except Exception:
            return False

    try:
        nuevo_bloque = doc.blocks.new(nombre_bloque)
        for entity in item["entidades"]:
            copia = entity.copy()
            if copia.dxftype() in ("TEXT", "MTEXT"):
                copia.dxf.style = "Standard"
            nuevo_bloque.add_entity(copia)
        return True
    except Exception:
        return False


def _preparar_estilos_render(doc):
    """Aplica la fuente limpia al documento en memoria una sola vez antes de renderizar con Matplotlib."""
    if getattr(doc, "_estilos_render_listos", False):
        return
    nombre_fuente = inicializar_fuente_cad()
    for style in doc.styles:
        style.dxf.font = nombre_fuente
        if style.has_dxf_attrib("shx_file"):
            del style.dxf.shx_file

    if "EstiloLimpio" not in doc.styles:
        doc.styles.new("EstiloLimpio", dxfattribs={"font": nombre_fuente})

    for layout in [doc.modelspace()] + list(doc.blocks):
        for entity in layout.query("TEXT MTEXT ATTRIB ATTDEF"):
            entity.dxf.style = "EstiloLimpio"
            if entity.dxftype() == "MTEXT" and hasattr(entity, "text") and entity.text:
                entity.text = re.sub(r"\\F[^;]+;", "", entity.text)
    doc._estilos_render_listos = True


def renderizar_preview_y_pdf(doc, doble_hoja=False, generar_preview=True, generar_pdf=True, dpi_preview=150, dpi_pdf=300):
    """
    Convierte el documento ezdxf ya armado en RAM a PNG (vista previa) y/o PDF en una sola pasada de dibujo.
    Devuelve (preview_imgs_bytes, pdf_bytes).
    """
    if not generar_preview and not generar_pdf:
        return None, None

    _preparar_estilos_render(doc)
    config = Configuration(
        background_policy=BackgroundPolicy.CUSTOM,
        custom_bg_color="#FFFFFF",
        color_policy=ColorPolicy.BLACK,
        min_lineweight=0.65,
        lineweight_scaling=1.8,
    )

    fig = plt.figure()
    preview_imgs_bytes = [] if generar_preview else None
    pdf_bytes = None

    try:
        ax = fig.add_axes([0, 0, 1, 1])
        ctx = RenderContext(doc)
        out = MatplotlibBackend(ax)
        Frontend(ctx, out, config=config).draw_layout(doc.modelspace(), finalize=True)
        ax.set_position([0, 0, 1, 1])
        ax.set_axis_off()

        marcos = [ent for ent in doc.modelspace().query("INSERT") if ent.dxf.name == "BLK_MARCO"]
        marcos.sort(key=lambda m: m.dxf.insert.x)

        ventanas = []
        if marcos:
            escala = marcos[0].dxf.xscale
            margen = 4.0 * escala
            ancho_camara = (560.0 * escala) + (margen * 2)
            alto_camara = (430.0 * escala) + (margen * 2)
            ratio_hoja = ancho_camara / alto_camara
            alto_pulgadas = 10.0
            fig.set_size_inches(alto_pulgadas * ratio_hoja, alto_pulgadas)

            x_h1 = marcos[0].dxf.insert.x - margen
            y_h1 = marcos[0].dxf.insert.y - margen
            ventanas.append((x_h1, x_h1 + ancho_camara, y_h1, y_h1 + alto_camara))

            if doble_hoja and len(marcos) >= 2:
                x_h2 = marcos[1].dxf.insert.x - margen
                y_h2 = marcos[1].dxf.insert.y - margen
                ventanas.append((x_h2, x_h2 + ancho_camara, y_h2, y_h2 + alto_camara))
        else:
            xmin, xmax = ax.get_xlim()
            ymin, ymax = ax.get_ylim()
            ancho_libre, alto_libre = xmax - xmin, ymax - ymin
            if ancho_libre > 0 and alto_libre > 0:
                fig.set_size_inches(10.0 * (ancho_libre / alto_libre), 10.0)
            ventanas.append((xmin, xmax, ymin, ymax))

        if generar_preview:
            for x0, x1, y0, y1 in ventanas:
                ax.set_xlim(x0, x1)
                ax.set_ylim(y0, y1)
                img_buf = io.BytesIO()
                fig.savefig(img_buf, format="png", dpi=dpi_preview, pad_inches=0.0)
                preview_imgs_bytes.append(img_buf.getvalue())

        if generar_pdf:
            pdf_buf = io.BytesIO()
            with PdfPages(pdf_buf) as pdf:
                for x0, x1, y0, y1 in ventanas:
                    ax.set_xlim(x0, x1)
                    ax.set_ylim(y0, y1)
                    pdf.savefig(fig, dpi=dpi_pdf, pad_inches=0.0)
            pdf_bytes = pdf_buf.getvalue()
    finally:
        plt.close(fig)

    return preview_imgs_bytes, pdf_bytes


# Wrappers de compatibilidad directa
def generar_imagen_desde_dxf(doc, doble_hoja=False):
    imgs_bytes, _ = renderizar_preview_y_pdf(doc, doble_hoja=doble_hoja, generar_preview=True, generar_pdf=False)
    return imgs_bytes


def generar_pdf_desde_dxf(doc, doble_hoja=False):
    _, pdf_bytes = renderizar_preview_y_pdf(doc, doble_hoja=doble_hoja, generar_preview=False, generar_pdf=True)
    return io.BytesIO(pdf_bytes)


def obtener_titulo_oficial(datos: dict) -> str:
    """Devuelve el nombre base heredado (si está bloqueado) o construye el nombre dinámico oficial."""
    if datos.get("Usar Nombre Heredado") and str(datos.get("Nombre Base Heredado", "")).strip():
        base_h = str(datos["Nombre Base Heredado"]).strip()
        num_d = str(datos.get("Numero Diagrama", "")).strip()
        if num_d and base_h.upper().startswith(num_d.upper() + " "):
            base_h = base_h[len(num_d):].strip()
        base_h = re.sub(r"\s+\bREV(?:ISI[OÓ]N)?\.?\s*[-_:]?\s*[0-9A-Z]{1,2}\s*$", "", base_h, flags=re.IGNORECASE).strip()
        return base_h

    nombre_oficial = generar_nombre_base(datos)
    if datos.get("Modo Calculo") == "Multivoltaje 75°C":
        v_in_orig = datos["Voltaje GABCONX"] if ("Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí") else (datos["Voltaje Red"] if datos["Tipo Equipo"] == "AMCR" and datos["Trafo Entrada"] != "Ninguno" else datos["Voltaje In"])
        v_out_orig = datos["Voltaje GABPAR"] if "Paralelo" in datos["Topología"] else datos["Voltaje Out"]
        taps_in_titulo = obtener_familia_voltajes(v_in_orig)
        taps_out_titulo = obtener_familia_voltajes(v_out_orig)
        taps_unicos_titulo = sorted(set(taps_in_titulo + taps_out_titulo))
        texto_taps_juntos = ", ".join(taps_unicos_titulo)

        if "VN " in nombre_oficial:
            nombre_oficial = re.sub(r"VN \S+", f"VN: {texto_taps_juntos}", nombre_oficial)
        elif "VE " in nombre_oficial:
            nombre_oficial = re.sub(r"VE \S+ VS \S+", f"VN: {texto_taps_juntos}", nombre_oficial)
    return nombre_oficial


def obtener_historial_efectivo(datos: dict, fecha_actual: str) -> list:
    """Consolida las filas de revisión (A, B, C...) incluyendo siempre la revisión activa con autor y fecha de hoy."""
    por_letra = {}
    for item in datos.get("Historial Revisiones", []):
        if not isinstance(item, dict):
            continue
        r_let = str(item.get("rev", "")).strip().upper()
        if r_let and r_let != "0":
            por_letra[r_let] = dict(item)

    rev_act = str(datos.get("Revision Actual", "0")).strip().upper()
    if rev_act and rev_act != "0":
        autor_rev = str(datos.get("Realizó Revisión") or datos.get("Dibujó") or "").strip().upper()
        fecha_rev = str(datos.get("Fecha Revisión") or fecha_actual).strip().upper()
        desc_act = str(datos.get("Descripcion Revision", "")).strip().upper()
        por_letra[rev_act] = {
            "rev": rev_act,
            "autor": autor_rev,
            "fecha": fecha_rev,
            "descripcion": desc_act,
        }
        # Solo mostramos revisiones hasta la letra activa (ej. si está en REV B, se muestran A y B)
        por_letra = {k: v for k, v in por_letra.items() if k <= rev_act}
    else:
        return []

    return [por_letra[k] for k in sorted(por_letra.keys())]


def estampar_cajetin_completo(msp, x_marco: float, y_marco: float, factor_escala: float, datos: dict, nombre_oficial: str, factor_ajuste_titulo: float, fecha_actual: str):
    """
    Estampa el cajetín respetando:
    - Izquierda: Dibujó, Revisó, Aprobó y Fecha de la emisión original (congelados en revisiones).
    - Derecha: Filas A -> F apiladas de abajo hacia arriba con iniciales + fecha nueva y círculo SOLO en la revisión actual.
    """
    numero_diag = datos.get("Numero Diagrama", "000000")
    rev_actual = str(datos.get("Revision Actual", "0")).strip().upper()

    if rev_actual and rev_actual != "0":
        dib_izq = str(datos.get("Dibujó Original") or datos.get("Dibujó") or "").strip()
        rev_izq = str(datos.get("Revisó Original") or datos.get("Revisó") or "").strip()
        fecha_izq = str(datos.get("Fecha Original") or fecha_actual).strip()
    else:
        dib_izq = str(datos.get("Dibujó") or "").strip()
        rev_izq = str(datos.get("Revisó") or "").strip()
        fecha_izq = str(datos.get("Fecha Original") or fecha_actual).strip()

    t_nom = msp.add_text(nombre_oficial, height=2.2 * factor_escala * factor_ajuste_titulo)
    t_nom.set_placement((x_marco + (COORD_X_CAJETIN_NOMBRE * factor_escala), y_marco + (COORD_Y_CAJETIN_NOMBRE * factor_escala)))
    t_nom.dxf.color = 6

    t_dib = msp.add_text(dib_izq, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_dib.set_placement((x_marco + (COORD_X_CAJETIN_DIBUJO * factor_escala), y_marco + (COORD_Y_CAJETIN_DIBUJO * factor_escala)))
    t_dib.dxf.color = 4
    t_f_dib = msp.add_text(fecha_izq, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_f_dib.set_placement((x_marco + (COORD_X_CAJETIN_FECH_D * factor_escala), y_marco + (COORD_Y_CAJETIN_FECH_D * factor_escala)))
    t_f_dib.dxf.color = 2

    t_rev = msp.add_text(rev_izq, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_rev.set_placement((x_marco + (COORD_X_CAJETIN_REVISO * factor_escala), y_marco + (COORD_Y_CAJETIN_REVISO * factor_escala)))
    t_rev.dxf.color = 30
    t_f_rev = msp.add_text(fecha_izq, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_f_rev.set_placement((x_marco + (COORD_X_CAJETIN_FECH_R * factor_escala), y_marco + (COORD_Y_CAJETIN_FECH_R * factor_escala)))
    t_f_rev.dxf.color = 2

    t_apr = msp.add_text(rev_izq, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_apr.set_placement((x_marco + (COORD_X_CAJETIN_APROBO * factor_escala), y_marco + (COORD_Y_CAJETIN_APROBO * factor_escala)))
    t_apr.dxf.color = 30
    t_f_apr = msp.add_text(fecha_izq, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_f_apr.set_placement((x_marco + (COORD_X_CAJETIN_FECH_A * factor_escala), y_marco + (COORD_Y_CAJETIN_FECH_A * factor_escala)))
    t_f_apr.dxf.color = 2

    t_num = msp.add_text(numero_diag, height=TAMANO_TEXTO_NUMERO * factor_escala)
    t_num.set_placement((x_marco + (COORD_X_CAJETIN_NUMERO * factor_escala), y_marco + (COORD_Y_CAJETIN_NUMERO * factor_escala)))
    t_num.dxf.color = 1

    t_num_top = msp.add_text(numero_diag, height=TAMANO_TEXTO_NUMERO * factor_escala)
    t_num_top.set_placement((x_marco + (COORD_X_CAJETIN_NUMERO_TOP * factor_escala), y_marco + (COORD_Y_CAJETIN_NUMERO_TOP * factor_escala)))
    t_num_top.dxf.color = 1
    t_num_top.dxf.rotation = 180

    # --- SECCIÓN DERECHA DE REVISIONES (SOLO CUANDO REVISIÓN != 0) ---
    if rev_actual and rev_actual != "0":
        # 1. Casilla REVISIÓN inferior derecha y superior izquierda invertida
        t_rev_box = msp.add_text(rev_actual, height=TAMANO_TEXTO_REV * factor_escala)
        t_rev_box.set_placement(
            (x_marco + (COORD_X_CAJETIN_REV * factor_escala), y_marco + (COORD_Y_CAJETIN_REV * factor_escala)),
            align=TextEntityAlignment.CENTER,
        )
        t_rev_box.dxf.color = 1

        t_rev_top = msp.add_text(rev_actual, height=TAMANO_TEXTO_REV * factor_escala)
        t_rev_top.set_placement(
            (x_marco + (COORD_X_CAJETIN_REV_TOP * factor_escala), y_marco + (COORD_Y_CAJETIN_REV_TOP * factor_escala)),
            align=TextEntityAlignment.CENTER,
        )
        t_rev_top.dxf.color = 1
        t_rev_top.dxf.rotation = 180

        # 2. Círculo ÚNICAMENTE sobre la letra preimpresa de la revisión actual (A..F)
        if rev_actual in MAPA_FILAS_REVISION_MARCO:
            cx_let, cy_let = MAPA_FILAS_REVISION_MARCO[rev_actual]["centro_circulo"]
            circ = msp.add_circle(
                center=(x_marco + (cx_let * factor_escala), y_marco + (cy_let * factor_escala)),
                radius=RADIO_CIRCULO_REV * factor_escala,
            )
            circ.dxf.color = 7

        # 3. Filas acumuladas de abajo hacia arriba (A abajo, B arriba de A, etc.)
        filas_historial = obtener_historial_efectivo(datos, fecha_actual)
        letras_marco = ["A", "B", "C", "D", "E", "F"]

        for idx_f, item in enumerate(filas_historial[-6:]):
            rev_let = str(item.get("rev", "")).strip().upper()
            clave_fila = rev_let if rev_let in MAPA_FILAS_REVISION_MARCO else letras_marco[min(idx_f, 5)]
            y_centro_fila = MAPA_FILAS_REVISION_MARCO[clave_fila]["y_celda"]
            y_texto = y_marco + ((y_centro_fila - (TAMANO_TEXTO_HIST_REV * 0.42)) * factor_escala)

            autor_txt = str(item.get("autor", "")).strip().upper()
            fecha_txt = str(item.get("fecha", fecha_actual)).strip().upper()

            if autor_txt:
                esc_aut = min(1.0, 6.0 / len(autor_txt)) if len(autor_txt) > 6 else 1.0
                t_aut = msp.add_text(autor_txt, height=TAMANO_TEXTO_HIST_REV * factor_escala * esc_aut)
                t_aut.set_placement((x_marco + (COORD_X_HIST_REV_AUTOR * factor_escala), y_texto), align=TextEntityAlignment.CENTER)
                t_aut.dxf.color = 4

            if fecha_txt:
                esc_fec = min(1.0, 7.0 / len(fecha_txt)) if len(fecha_txt) > 7 else 1.0
                t_fec = msp.add_text(fecha_txt, height=TAMANO_TEXTO_HIST_REV * factor_escala * esc_fec)
                t_fec.set_placement((x_marco + (COORD_X_HIST_REV_FECHA * factor_escala), y_texto), align=TextEntityAlignment.CENTER)
                t_fec.dxf.color = 2


def generar_diagrama_dxf(datos):
    doc = ezdxf.new("R2010", setup=True)
    msp = doc.modelspace()
    catalogo_bloques = cargar_bloques_dxf(CARPETA_BLOQUES)

    def insertar_bloque(nombre_bloque, insert=(0, 0), dxfattribs=None, archivo_dxf=None):
        archivo = archivo_dxf or MAPA_BLOQUES_DXF.get(nombre_bloque)
        if archivo:
            registrar_bloque(doc, archivo, nombre_bloque, catalogo_bloques)
        return msp.add_blockref(nombre_bloque, insert=insert, dxfattribs=dxfattribs)

    # --- HELPERS PARA DIBUJO MULTIVOLTAJE DE BREAKERS ---
    def generar_texto_breaker(voltaje_base, kva_calculo, es_entrada, proteccion_base, aplica_multivoltaje):
        if not aplica_multivoltaje:
            return [f"PROT: 3x{proteccion_base} A"]
        taps = obtener_familia_voltajes(voltaje_base)
        if len(taps) <= 1:
            return [f"PROT: 3x{proteccion_base} A"]
        lineas = ["PROT:"]
        for tap in taps:
            eng = calcular_ingenieria_pura(kva_calculo, tap, es_entrada, datos["Tipo Equipo"], "Charola")
            lineas.append(f"{tap}: 3x{eng['proteccion']}A")
        return lineas

    def dibujar_textos_breaker(x, y, lineas, tamano=4.0, interlineado=5.5):
        for i, linea in enumerate(lineas):
            msp.add_text(linea, height=tamano).set_placement((x, y - (i * interlineado)))

    # --- DICCIONARIO DE NOTAS DINÁMICAS ---
    modo_calculo_actual = datos.get("Modo Calculo", "Estándar 75°C (Un solo voltaje)")
    es_modo_75 = "75" in str(modo_calculo_actual)

    if es_modo_75:
        notas_ups = [
            "NOTAS:",
            "1.-LOS DATOS DE CALIBRE DE CABLE PARA UNA DISTANCIA NO MAYOR A 10 MTS O 30 FT",
            "   DEL CENTRO DE CARGA AL EQUIPO (CABLE POR EL USUARIO).",
            "2.-EL NUMERO DE GABINETES DE BATERIAS PUEDE VARIAR SEGUN EL TIEMPO DE RESPALDO",
            "   (LAS IMAGENES SON SOLO REPRESENTATIVAS).",
            "3.-LOS CABLES DE CONEXIÓN ENTRE EL UPS Y EL BANCO DE BATERÍAS SON PROPORCIONADOS",
            "   POR INDUSTRONIC.",
            "4.-CÁLCULO DE CALIBRE DE CABLES BASADO EN NOM-001-SEDE-2012, INSTALACIONES ELÉCTRICAS",
            "   (UTILIZACIÓN) TABLA 310-17 Y 310-16 MONOCONDUCTORES AISLADOS DE 0 A 2000V NOMINALES AL AIRE",
            "   LIBRE Y TEMPERATURA AMBIENTE 30°, SE CONSIDERA CABLE DE 75° DE TEMPERATURA.",
            "5.-EN CASO DE USAR INTERRUPTORES DE UNA CAPACIDAD MÁS GRANDE, DEBERÁN AJUSTARSE AL",
            "   VALOR MÁS CERCANO INDICADO EN EL DIAGRAMA UNIFILAR"
        ]
        notas_cfr = [
            "NOTAS:",
            "1.-LOS DATOS DE CALIBRE DE CABLE PARA UNA DISTANCIA NO MAYOR A 10 MTS O 30 FT",
            "   DEL CENTRO DE CARGA AL EQUIPO (CABLE POR EL USUARIO).",
            "2.-EL NUMERO DE GABINETES DE BATERIAS PUEDE VARIAR SEGUN EL TIEMPO DE RESPALDO",
            "   (LAS IMAGENES SON SOLO REPRESENTATIVAS).",
            "3.-LOS CABLES DE CONEXIÓN ENTRE EL CFR Y EL BANCO DE BATERÍAS SON PROPORCIONADOS",
            "   POR INDUSTRONIC.",
            "4.-CÁLCULO DE CALIBRE DE CABLES BASADO EN NOM-001-SEDE-2012, INSTALACIONES ELÉCTRICAS",
            "   (UTILIZACIÓN) TABLA 310-17 Y 310-16 MONOCONDUCTORES AISLADOS DE 0 A 2000V NOMINALES AL AIRE",
            "   LIBRE Y TEMPERATURA AMBIENTE 30°, SE CONSIDERA CABLE DE 75° DE TEMPERATURA.",
            "5.-EN CASO DE USAR INTERRUPTORES DE UNA CAPACIDAD MÁS GRANDE, DEBERÁN AJUSTARSE AL",
            "   VALOR MÁS CERCANO INDICADO EN EL DIAGRAMA UNIFILAR"
        ]
    else:
        notas_ups = [
            "NOTAS:",
            "1.-LOS DATOS DE CALIBRE DE CABLE PARA UNA DISTANCIA NO MAYOR A 10 MTS O 30 FT",
            "   DEL CENTRO DE CARGA AL EQUIPO (CABLE POR EL USUARIO).",
            "2.-EL NUMERO DE GABINETES DE BATERIAS PUEDE VARIAR SEGUN EL TIEMPO DE RESPALDO",
            "   (LAS IMAGENES SON SOLO REPRESENTATIVAS).",
            "3.-LOS CABLES DE CONEXION ENTRE EL UPS Y EL BANCO DE BATERIAS SON PROPORCIONADOS",
            "   POR INDUSTRONIC.",
            "4.-CALCULO DE CALIBRE DE CABLES BASADO EN NOM-001-SEDE-2012 INSTALACIONES ELECTRICAS",
            "   (UTILIZACION) TABLA 310-17 MONOCONDUCTORES AISLADOS DE 0 A 2000V NOMINALES",
            "   Y TEMPERATURA AMBIENTE 30°, SE CONSIDERA CABLE DE 90 ° DE TEMPERATURA.",
            "5.-EN CASO DE USAR INTERRUPTORES DE UNA CAPACIDAD MAS GRANDE, DEBERAN AJUSTARSE AL",
            "   VALOR MAS CERCANO INDICADO EN EL DIAGRAMA UNIFILAR."
        ]
        notas_cfr = [
            "NOTAS:",
            "1.-LOS DATOS DE CALIBRE DE CABLE PARA UNA DISTANCIA NO MAYOR A 10 MTS O 30 FT",
            "   DEL CENTRO DE CARGA AL EQUIPO (CABLE POR EL USUARIO).",
            "2.-CALCULO DE CALIBRE DE CABLES BASADO EN NOM-001-SEDE-2012 INSTALACIONES ELECTRICAS",
            "   (UTILIZACION) TABLA 310-17 MONOCONDUCTORES AISLADOS DE 0 A 2000V NOMINALES AL AIRE",
            "   LIBRE Y TEMPERATURA AMBIENTE 30°, SE CONSIDERA CABLE DE 90 ° DE TEMPERATURA.",
            "3.-EN CASO DE USAR INTERRUPTORES DE UNA CAPACIDAD MAS GRANDE, DEBERAN AJUSTARSE AL",
            "   VALOR MAS CERCANO INDICADO EN EL DIAGRAMA UNIFILAR."
        ]

    notas_amcr = [
        "NOTAS:",
        "1.-LOS DATOS DE CALIBRE DE CABLE PARA UNA DISTANCIA NO MAYOR A 10 MTS O 30 FT",
        "   DEL CENTRO DE CARGA AL EQUIPO (CABLE POR EL USUARIO).",
        "2.-CALCULO DE CALIBRE DE CABLES BASADO EN NOM-001-SEDE-2012 INSTALACIONES ELECTRICAS",
        "   (UTILIZACION) TABLA 310-17 MONOCONDUCTORES AISLADOS DE 0 A 2000V NOMINALES AL AIRE",
        "   LIBRE Y TEMPERATURA AMBIENTE 30°, SE CONSIDERA CABLE DE 90 ° DE TEMPERATURA.",
        "3.-EN CASO DE USAR INTERRUPTORES DE UNA CAPACIDAD MAS GRANDE, DEBERAN AJUSTARSE AL",
        "   VALOR MAS CERCANO INDICADO EN EL DIAGRAMA UNIFILAR."
    ]

    # --- RENDERIZADO RÁPIDO PARA EQUIPOS INDEPENDIENTES (ESTÁTICO) ---
    if datos["Tipo Equipo"] in ["FAA", "CR FA", "TA", "AT"]:
        if datos["Tipo Equipo"] in ["FAA", "CR FA"]:
            cap_final = float(datos["Capacidad"])
            if datos["Tipo Equipo"] == "FAA":
                archivo_dxf = "filtro_lado_carga.dxf"
            elif cap_final in [35.0, 100.0]:
                archivo_dxf = "filtro_lado_red.dxf"
            else:
                archivo_dxf = "filtro_lado_red_2.dxf"

            insertar_bloque("BLK_ESTATICO", insert=(0, 0), archivo_dxf=archivo_dxf)

            X_PROT_CARGA, Y_PROT_CARGA = 40.0, -36.5
            X_PROT_RED_1, Y_PROT_RED_1 = 37.5, -36.5
            X_PROT_RED_2, Y_PROT_RED_2 = 42, -28

            cap_val = datos["Capacidad"]
            v_in = datos["Voltaje In"]
            eng_f = calcular_ingenieria_filtros(cap_val, v_in, datos["Tipo Equipo"])
            pr_filt = datos.get("PR_FILTRO", eng_f["proteccion"])

            if datos["Tipo Equipo"] == "FAA":
                x_texto, y_texto = X_PROT_CARGA, Y_PROT_CARGA
            elif cap_final in [35.0, 100.0]:
                x_texto, y_texto = X_PROT_RED_1, Y_PROT_RED_1
            else:
                x_texto, y_texto = X_PROT_RED_2, Y_PROT_RED_2

            msp.add_text(f"PROT: 3x{pr_filt} A", height=4.5).set_placement((x_texto, y_texto))
        else:
            nombre_bloque_dxf = "diagrama_ta.dxf" if datos["Tipo Equipo"] == "TA" else "diagrama_at.dxf"
            insertar_bloque("BLK_ESTATICO", insert=(23.81, 62), archivo_dxf=nombre_bloque_dxf)

            cap_num = int(str(datos["Capacidad"]).replace(" KVA", ""))
            eng_in = calcular_ingenieria_trafo_puro(cap_num, datos["Voltaje In"])
            eng_out = calcular_ingenieria_trafo_puro(cap_num, datos["Voltaje Out"])
            pr_in = datos.get("PR_TRAFO_IN", eng_in["proteccion"])
            pr_out = datos.get("PR_TRAFO_OUT", eng_out["proteccion"])

            msp.add_text(f"PROT: 3x{pr_in}A", height=4.5).set_placement((34, 12.36))
            msp.add_text(f"PROT: 3x{pr_out}A", height=4.5).set_placement((34, -159.5))

        x_min, x_max, y_min, y_max = -120, 120, -180, 50
        ancho_dibujo, alto_dibujo = x_max - x_min, y_max - y_min
        centro_x_dibujo, centro_y_dibujo = (x_max + x_min) / 2, (y_max + y_min) / 2

        area_util_ancho, area_util_alto = 387.89, 377.07
        factor_escala = max(1.0, max(ancho_dibujo / area_util_ancho, alto_dibujo / area_util_alto) * FACTOR_HOLGURA_MARCO)

        cx_area_util_bloque = 154.14 + (area_util_ancho / 2)
        cy_area_util_bloque = 54.93 + (area_util_alto / 2)
        insert_x = centro_x_dibujo - (cx_area_util_bloque * factor_escala)
        insert_y = centro_y_dibujo - (cy_area_util_bloque * factor_escala)

        insertar_bloque("BLK_MARCO", insert=(insert_x, insert_y), dxfattribs={"xscale": factor_escala, "yscale": factor_escala, "zscale": factor_escala})

        tipo_inst_estatico = "Charola" if es_modo_75 else "Defecto"
        secciones = generar_secciones_tabla(datos, 0, 1, 0, tipo_instalacion=tipo_inst_estatico, idx_tap=0)
        x_tabla_base = insert_x + (COORD_X_INICIO_TABLA * factor_escala)
        y_tabla_base = insert_y + (COORD_Y_INICIO_TABLA * factor_escala)
        w_tot, w_c1 = TABLA_ANCHO_TOTAL * factor_escala, TABLA_ANCHO_COL_1 * factor_escala
        h_ren, t_size = TABLA_ALTO_RENGLON * factor_escala, TABLA_TAMANO_TEXTO * factor_escala

        y_curr = y_tabla_base
        msp.add_line((x_tabla_base, y_curr), (x_tabla_base + w_tot, y_curr))
        for sec in secciones:
            y_sec_start = y_curr
            for linea in sec["lineas"]:
                msp.add_text(linea, height=t_size).set_placement((x_tabla_base + w_c1 + (2 * factor_escala), y_curr - (h_ren * 0.8)))
                y_curr -= h_ren
                msp.add_line((x_tabla_base + w_c1, y_curr), (x_tabla_base + w_tot, y_curr))
            msp.add_text(str(sec["num"]), height=t_size * 1.3).set_placement((x_tabla_base + (w_c1 / 2), ((y_sec_start + y_curr) / 2) - (t_size * 0.65)), align=TextEntityAlignment.CENTER)
            msp.add_line((x_tabla_base, y_curr), (x_tabla_base + w_tot, y_curr))

        msp.add_line((x_tabla_base, y_tabla_base), (x_tabla_base, y_curr))
        msp.add_line((x_tabla_base + w_c1, y_tabla_base), (x_tabla_base + w_c1, y_curr))
        msp.add_line((x_tabla_base + w_tot, y_tabla_base), (x_tabla_base + w_tot, y_curr))

        fecha_actual = datetime.now().strftime("%m/%y")
        nombre_oficial = obtener_titulo_oficial(datos)
        numero_diag = datos.get("Numero Diagrama", "000000")
        rev_actual = datos.get("Revision Actual", "0")
        nombre_entrega = construir_nombre_entrega(numero_diag, nombre_oficial, rev_actual)
        factor_ajuste_est = 40.0 / len(nombre_oficial) if len(nombre_oficial) > 40 else 1.0

        estampar_cajetin_completo(msp, insert_x, insert_y, factor_escala, datos, nombre_oficial, factor_ajuste_est, fecha_actual)

        y_nota_actual = insert_y + (70.0 * factor_escala)
        x_nota_actual = insert_x + (19.13 * factor_escala)
        tamano_fuente_notas = 2.5 * factor_escala
        interlineado_notas = 4.5 * factor_escala

        nota_norma_l1 = "   (UTILIZACION) TABLAS 310-16, 310-17 MONOCONDUCTORES AISLADOS DE 0 A 2000V NOMINALES"
        nota_norma_l2 = "   Y TEMPERATURA AMBIENTE 30°, SE CONSIDERA CABLE DE 90 ° DE TEMPERATURA."

        if datos["Tipo Equipo"] in ["FAA", "CR FA"]:
            notas = [
                "NOTAS:",
                "1.-LOS DATOS DE CALIBRE DEL CABLE ES PARA UNA DISTANCIA NO MAYOR A 10 MTS O 30 FT",
                "   DEL CENTRO DE CARGA AL EQUIPO (CABLE POR EL USUARIO).",
                "2.-CALCULO DE CALIBRE DE CABLES BASADO EN NOM-001-SEDE-2012 INSTALACIONES ELECTRICAS",
                nota_norma_l1,
                nota_norma_l2,
                "3.-DONAS DE CORRIENTE INCLUIDAS.",
                "4.-COLOCAR DONAS DE CORRIENTE DE LADO DE LA CARGA, DE NO SER POSIBLE COLOCARSE",
                "   DE LADO DE LA RED."
            ]
        else:
            notas = [
                "PRECAUCION:",
                "VERIFIQUE QUE LA CONEXION DE NEUTRO SEA CORRECTA Y QUE ESTE REFERENCIADA A TIERRA EN LA ACOMETIDA O LA SUBESTACION.",
                "SI NO SE CONECTA ADECUADAMENTE PUEDE CAUSAR DAÑOS AL EQUIPO O A LA CARGA.",
                "",
                "NOTAS:",
                "1.-LOS DATOS DE CALIBRE DEL CABLE ES PARA UNA DISTANCIA NO MAYOR A 10 MTS O 30 FT",
                "   DEL CENTRO DE CARGA AL EQUIPO (CABLE POR EL USUARIO).",
                "2.-CALCULO DE CALIBRE DE CABLES BASADO EN NOM-001-SEDE-2012 INSTALACIONES ELECTRICAS",
                nota_norma_l1,
                nota_norma_l2,
                "3.-EN CASO DE USAR INTERRUPTORES DE UNA CAPACIDAD MAS GRANDE, DEBERAN AJUSTARSE AL",
                "   VALOR MAS CERCANO INDICADO EN EL DIAGRAMA UNIFILAR."
            ]
        for linea in notas:
            msp.add_text(linea, height=tamano_fuente_notas).set_placement((x_nota_actual, y_nota_actual))
            y_nota_actual -= interlineado_notas

        return doc, f"{nombre_entrega}.dxf"

    # --- LÓGICA ESTÁNDAR UPS / CFR / AMCR ---
    es_sin_gabconx = datos["GABCONX"] == "No" and "Paralelo" in datos["Topología"]
    kva_u = float(str(datos["Capacidad"]).replace(" KVA", ""))
    num_ups = int(datos["Cantidad UPS"])
    kva_tot = kva_u * num_ups if "Paralelo por Capacidad" in datos["Topología"] else kva_u
    tipo_inst_base = "Charola" if es_modo_75 else "Defecto"

    eng_in_ups = calcular_ingenieria_pura(kva_u, datos["Voltaje In"], True, datos["Tipo Equipo"], tipo_inst_base)
    eng_out_ups = calcular_ingenieria_pura(kva_u, datos["Voltaje Out"], False, datos["Tipo Equipo"], tipo_inst_base)

    es_trafo_global_dib = (
        "Paralelo" in datos["Topología"]
        and datos["GABCONX"] == "Sí"
        and datos["Trafo Entrada"] != "Ninguno"
        and datos.get("Config Trafo In") == "Capacidad total del sistema"
    )
    if es_trafo_global_dib:
        eng_main_in = calcular_ingenieria_pura(kva_tot, datos["Voltaje Red"], True, datos["Tipo Equipo"], tipo_inst_base)
    elif "Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí":
        eng_main_in = calcular_ingenieria_pura(kva_tot, datos["Voltaje GABCONX"], True, datos["Tipo Equipo"], tipo_inst_base)
    else:
        eng_main_in = eng_in_ups

    if "Paralelo" in datos["Topología"]:
        eng_main_out = calcular_ingenieria_pura(kva_tot, datos["Voltaje GABPAR"], False, datos["Tipo Equipo"], tipo_inst_base)
    else:
        eng_main_out = eng_out_ups

    indices_tabla = obtener_indices_tabla(datos)

    def dibujar_globo(x, y, clave):
        if clave in indices_tabla:
            msp.add_circle(center=(x, y), radius=4)
            msp.add_text(str(indices_tabla[clave]), height=3.5).set_placement((x, y - 1.2), align=TextEntityAlignment.CENTER)

    modo_calc = datos.get("Modo Calculo", "Temperatura 90°C")
    requiere_hoja_2 = modo_calc in ["Multivoltaje 75°C", "Estándar 75°C (Un solo voltaje)"]
    aplica_multi_centrado = requiere_hoja_2 and (datos["Trafo Entrada"] != "Ninguno" or datos["Trafo Salida"] != "Ninguno")

    offset_val = globals().get("OFFSET_X_CENTRADO_MULTIVOLTAJE", -20.0)
    x_c = offset_val if aplica_multi_centrado else 0.0
    y = 0.0

    if datos["Tipo Equipo"] == "AMCR":
        bloque_principal = "BLK_AMCR"
    elif datos["Tipo Equipo"] == "CFR":
        bloque_principal = "BLK_CFR"
    else:
        bloque_principal = "BLK_UPS"

    if es_sin_gabconx:
        if datos["SPV"] == "Sí":
            msp.add_line((x_c, y), (x_c, y - ALTO_SPV))
            y -= ALTO_SPV
            insertar_bloque("BLK_SPV", insert=(x_c, y))
            dibujar_globo(x_c + OFFSET_GLOBO_SPV[0], y + (ALTO_SPV / 2) + OFFSET_GLOBO_SPV[1], "SPV")
            msp.add_line((x_c, y), (x_c, y - ALTO_SPV))
            y -= ALTO_SPV

        insertar_bloque(f"BLK_CONEXION_DIRECTA_{num_ups}", insert=(x_c, y))
        txt_x, txt_y = x_c + OFFSET_X_TEXTO_IND, y + OFFSET_Y_TEXTO_IND

        breaker_in_dibujo = datos.get("PR_UPS_IN", eng_in_ups["proteccion"])
        aplica_multi = datos.get("Multivoltaje", False) and datos["Trafo Entrada"] != "Ninguno"
        voltaje_entrada_real = datos["Voltaje In"]

        lineas_brk = generar_texto_breaker(voltaje_entrada_real, kva_u, True, breaker_in_dibujo, aplica_multi)
        dibujar_textos_breaker(txt_x + SEPARACION_TEXTO_X, txt_y - 14, lineas_brk)
        dibujar_globo(x_c + OFFSET_GLOBO_ENTRADA_UPS_IND[0], y + OFFSET_GLOBO_ENTRADA_UPS_IND[1], "ENTRADA_UPS")

        y -= ALTO_CONEXION_DIRECTA

        if datos["Trafo Entrada"] != "Ninguno":
            y -= SEPARACION_CONEXION_A_TRAFO
            sufijo_trafo_dir = "AT" if "AT" in datos["Trafo Entrada"] else "TA"
            insertar_bloque(f"BLK_TRAFO_DIRECTA_{num_ups}_{sufijo_trafo_dir}", insert=(x_c, y))
            y -= ALTO_TRAFO_EXTERNO

        y -= SEPARACION_TRAFO_A_UPS
        y_nodo_top = y
    else:
        msp.add_text("ENTRADA DE RED PRINCIPAL", height=TAMANO_TITULO).set_placement((x_c, y + 10), align=TextEntityAlignment.CENTER)
        if datos["SPV"] == "Sí":
            msp.add_line((x_c, y), (x_c, y - ALTO_SPV))
            y -= ALTO_SPV
            insertar_bloque("BLK_SPV", insert=(x_c, y))
            dibujar_globo(x_c + OFFSET_GLOBO_SPV[0], y + (ALTO_SPV / 2) + OFFSET_GLOBO_SPV[1], "SPV")
            msp.add_line((x_c, y), (x_c, y - ALTO_SPV))
            y -= ALTO_SPV

        insertar_bloque("BLK_BREAKER", insert=(x_c, y))

        if es_trafo_global_dib:
            llave_breaker_in = "PR_TRAFO_IN"
            clave_entrada = "ENTRADA_TRAFO"
        elif "Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí":
            llave_breaker_in = "PR_GABCONX_IN"
            clave_entrada = "ENTRADA_GABCONX"
        elif datos["Tipo Equipo"] == "AMCR":
            if datos["Trafo Entrada"] != "Ninguno":
                llave_breaker_in = "PR_TRAFO_IN"
                clave_entrada = "ENTRADA_TRAFO"
            else:
                llave_breaker_in = "PR_AMCR_IN"
                clave_entrada = "ENTRADA_AMCR"
        else:
            llave_breaker_in = "PR_UPS_IN"
            clave_entrada = "ENTRADA_UPS"

        breaker_in_dibujo = datos.get(llave_breaker_in, eng_main_in["proteccion"])
        aplica_multi = datos.get("Multivoltaje", False) and datos["Trafo Entrada"] != "Ninguno"
        v_main = datos["Voltaje Red"] if es_trafo_global_dib else (datos["Voltaje GABCONX"] if ("Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí") else (datos["Voltaje Red"] if datos["Tipo Equipo"] == "AMCR" and datos["Trafo Entrada"] != "Ninguno" else datos["Voltaje In"]))
        kva_main = kva_tot if ("Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí") else kva_u
        lineas_brk = generar_texto_breaker(v_main, kva_main, True, breaker_in_dibujo, aplica_multi)
        dibujar_textos_breaker(x_c + SEPARACION_TEXTO_X, y - 4, lineas_brk)

        y_globo_entrada = y + OFFSET_GLOBO_ENTRADA_PRINCIPAL[1]
        if datos["SPV"] == "Sí":
            y_globo_entrada += 80

        dibujar_globo(x_c + OFFSET_GLOBO_ENTRADA_PRINCIPAL[0], y_globo_entrada, clave_entrada)

        y -= ESPACIO_BREAKER_PRINCIPAL
        y_top_chasis_bpe = y

        es_trafo_indiv_central = datos.get("Config Trafo In") == "Individual por UPS" and datos["Trafo Entrada"] != "Ninguno" and datos["GABCONX"] == "Sí"

        if datos["Trafo Entrada"] != "Ninguno" and not es_trafo_indiv_central:
            gabinete_trafo = datos.get("Gabinete Doble Trafo", "Separados")
            if gabinete_trafo == "Un Solo Gabinete":
                bloque_trafo = "BLK_TRAFO_AT_UNITARIO" if "AT" in datos["Trafo Entrada"] else "BLK_TRAFO_TA_UNITARIO"
            else:
                bloque_trafo = "BLK_TRAFO_AT" if "AT" in datos["Trafo Entrada"] else "BLK_TRAFO_TA"

            insertar_bloque(bloque_trafo, insert=(x_c, y))
            if datos["Tipo Equipo"] == "AMCR":
                dibujar_globo(x_c + 20, y - 30, "TRAFO")

            y -= ALTO_TRAFO_EXTERNO

            if datos["Tipo Equipo"] == "AMCR":
                dibujar_globo(x_c - 15, y - 10, "ENTRADA_AMCR")

        y_nodo_top = y

    if num_ups == 1:
        es_chasis_bpe = datos["Bypass Externo"] == "Sí" and datos.get("Gabinete Doble Trafo", "Separados") == "Un Solo Gabinete"

        if datos["Bypass Externo"] == "Sí":
            if es_chasis_bpe:
                msp.add_line((x_c, y), (x_c, y - SEPARACION_UPS_BPE))
                y -= SEPARACION_UPS_BPE
            else:
                bpe_block = "BLK_BPE_AMCR" if datos["Tipo Equipo"] == "AMCR" else "BLK_BPE_1"
                insertar_bloque(bpe_block, insert=(x_c, y_nodo_top))
                dibujar_globo(x_c + OFFSET_GLOBO_BPE[0], y_nodo_top + OFFSET_GLOBO_BPE[1], "BPE")
                y_nodo_bot = y_nodo_top - ALTO_BPE
                y -= SEPARACION_UPS_BPE
        else:
            y_nodo_bot = y_nodo_top - CABLE_SALIDA - ALTO_UPS - CABLE_SALIDA
            msp.add_line((x_c, y), (x_c, y - CABLE_SALIDA))
            y -= CABLE_SALIDA

        insertar_bloque(bloque_principal, insert=(x_c, y))
        dibujar_globo(x_c + OFFSET_GLOBO_UPS[0], y + OFFSET_GLOBO_UPS[1], "UPS")

        if datos["Tipo Batería"] != "Ninguna":
            bloque_bat = "BLK_BANCO_LITIO" if "Litio" in datos["Tipo Batería"] else ("BLK_BANCO_PLOMO_EXT" if datos["Ubicación Batería"] == "Externo" else "BLK_BANCO_PLOMO_INT")
            insertar_bloque(bloque_bat, insert=(x_c - DISTANCIA_X_BAT, y - DISTANCIA_Y_BAT))
            dibujar_globo(x_c - DISTANCIA_X_BAT + OFFSET_GLOBO_BATERIAS[0], y - DISTANCIA_Y_BAT + OFFSET_GLOBO_BATERIAS[1], "BATERIAS")

        y -= ALTO_UPS
        if datos["Filtro"] != "Ninguno":
            dibujar_globo(x_c + OFFSET_GLOBO_SALIDA_UPS[0], y + OFFSET_GLOBO_SALIDA_UPS[1], "SALIDA_UPS")

        if datos["Bypass Externo"] == "No":
            msp.add_line((x_c, y), (x_c, y_nodo_bot))
            y = y_nodo_bot
        elif es_chasis_bpe:
            msp.add_line((x_c, y), (x_c, y - CABLE_SALIDA))
            y -= CABLE_SALIDA
        else:
            y = y_nodo_bot
    else:
        if not es_sin_gabconx:
            if datos.get("Config Trafo In") == "Individual por UPS" and datos["Trafo Entrada"] != "Ninguno":
                sufijo_t = "AT" if "AT" in datos["Trafo Entrada"] else "TA"
                insertar_bloque(f"BLK_GABCONX_{num_ups}_{sufijo_t}_INDIV", insert=(x_c, y))
                dibujar_globo(x_c + OFFSET_GLOBO_GABCONX[0], y + OFFSET_GLOBO_GABCONX[1], "GABCONX")
                y -= ALTO_GAB_CONEXION + 68.84
            else:
                insertar_bloque(f"BLK_GAB_CONEXION_{num_ups}", insert=(x_c, y))
                dibujar_globo(x_c + OFFSET_GLOBO_GABCONX[0], y + OFFSET_GLOBO_GABCONX[1], "GABCONX")
                y -= ALTO_GAB_CONEXION

        offset = -((num_ups - 1) * ESPACIO_PARALELO) / 2
        for i in range(num_ups):
            xi = x_c + offset + (i * ESPACIO_PARALELO)
            insertar_bloque(bloque_principal, insert=(xi, y))
            if i == 0 and datos["GABCONX"] == "Sí":
                if datos.get("Config Trafo In") == "Individual por UPS" and datos["Trafo Entrada"] != "Ninguno":
                    dibujar_globo(xi - 15.0, y + 85.0, "ENTRADA_TRAFO")
                    dibujar_globo(xi - 15.0, y + 5.0, "ENTRADA_UPS")
                else:
                    dibujar_globo(xi + OFFSET_GLOBO_ENTRADA_UPS_PAR[0], y + OFFSET_GLOBO_ENTRADA_UPS_PAR[1], "ENTRADA_UPS")
            dibujar_globo(xi + OFFSET_GLOBO_UPS[0], y + OFFSET_GLOBO_UPS[1], "UPS")

            if datos["Tipo Batería"] != "Ninguna":
                bloque_bat = "BLK_BANCO_LITIO" if "Litio" in datos["Tipo Batería"] else ("BLK_BANCO_PLOMO_EXT" if datos["Ubicación Batería"] == "Externo" else "BLK_BANCO_PLOMO_INT")
                insertar_bloque(bloque_bat, insert=(xi - DISTANCIA_X_BAT, y - DISTANCIA_Y_BAT))
                dibujar_globo(xi - DISTANCIA_X_BAT + OFFSET_GLOBO_BATERIAS[0], y - DISTANCIA_Y_BAT + OFFSET_GLOBO_BATERIAS[1], "BATERIAS")

        y -= ALTO_UPS
        xi_primero = x_c + offset
        dibujar_globo(xi_primero + OFFSET_GLOBO_SALIDA_UPS[0], y + OFFSET_GLOBO_SALIDA_UPS[1], "SALIDA_UPS")

        y -= SEPARACION_UPS_GABPAR
        if datos["Trafo Salida"] != "Ninguno":
            sufijo = "AT" if "AT" in datos["Trafo Salida"] else "TA"
            insertar_bloque(f"BLK_GAB_PARALELO_{num_ups}_{sufijo}", insert=(x_c, y - ALTO_GAB_PARALELO_TRAFO))
            dibujar_globo(x_c + OFFSET_GLOBO_GABPAR_TRAFO[0], y + OFFSET_GLOBO_GABPAR_TRAFO[1], "GABPAR")
            y -= ALTO_GAB_PARALELO_TRAFO
        else:
            insertar_bloque(f"BLK_GAB_PARALELO_{num_ups}", insert=(x_c, y - ALTO_GAB_PARALELO_STD))
            dibujar_globo(x_c + OFFSET_GLOBO_GABPAR_STD[0], y + OFFSET_GLOBO_GABPAR_STD[1], "GABPAR")
            y -= ALTO_GAB_PARALELO_STD

    if datos["Trafo Salida"] != "Ninguno" and num_ups == 1:
        gabinete_trafo = datos.get("Gabinete Doble Trafo", "Separados")
        if gabinete_trafo == "Un Solo Gabinete":
            bloque_trafo = "BLK_TRAFO_AT_UNITARIO" if "AT" in datos["Trafo Salida"] else "BLK_TRAFO_TA_UNITARIO"
        else:
            bloque_trafo = "BLK_TRAFO_AT" if "AT" in datos["Trafo Salida"] else "BLK_TRAFO_TA"
        insertar_bloque(bloque_trafo, insert=(x_c, y))
        y -= ALTO_TRAFO_EXTERNO

    gabinete_trafo = datos.get("Gabinete Doble Trafo", "Separados")
    if gabinete_trafo == "Un Solo Gabinete" and num_ups == 1:
        coord_x_chasis = x_c + OFFSET_X_CHASIS
        coord_y_chasis = y + OFFSET_Y_CHASIS
        insertar_bloque("BLK_CHASIS", insert=(coord_x_chasis, coord_y_chasis))

        if datos["Bypass Externo"] == "Sí":
            insertar_bloque("BLK_BPE_CHASIS", insert=(x_c, y))
            y_medio_bpe = (y_top_chasis_bpe + y) / 2
            dibujar_globo(x_c - 160, y_medio_bpe, "BPE")

    if datos["Filtro"] in ["FAP", "FAPA"]:
        bloque_filtro = "BLK_FAP" if datos["Filtro"] == "FAP" else "BLK_FAPA"
        insertar_bloque(bloque_filtro, insert=(x_c, y))
        dibujar_globo(x_c + OFFSET_GLOBO_FILTRO[0], y + OFFSET_GLOBO_FILTRO[1], "FILTRO")
        y -= ALTO_FAP
    elif datos["Filtro"] in ["FAA", "CR FA"]:
        insertar_bloque("BLK_FILTRO_ACC", insert=(x_c, y))
        cap_val = datos["Capacidad Filtro Acc"]
        eng_f = calcular_ingenieria_filtros(cap_val, datos["Voltaje Out"], datos["Filtro"], tipo_inst_base)
        pr_filt = datos.get("PR_FILTRO_ACC", eng_f["proteccion"])

        msp.add_text(f"3x{pr_filt}A", height=3.5).set_placement((x_c - 35, y - 22))
        dibujar_globo(x_c - 8.38, y + 6.1, "ENTRADA_FILTRO_ACC")
        dibujar_globo(x_c - 115, y - 1.54, "FILTRO_ACC")
        dibujar_globo(x_c, y - 117.28, "CARGA_ACC")
        y -= 50

    msp.add_line((x_c, y), (x_c, y - CABLE_SALIDA))
    y -= CABLE_SALIDA

    insertar_bloque("BLK_BREAKER", insert=(x_c, y))

    if "Paralelo" in datos["Topología"]:
        breaker_out_dibujo = datos.get("PR_GABPAR_OUT", eng_main_out["proteccion"])
    elif datos["Filtro"] != "Ninguno":
        breaker_out_dibujo = eng_main_out["proteccion"]
    elif datos["Tipo Equipo"] == "AMCR":
        breaker_out_dibujo = datos.get("PR_AMCR_OUT", eng_main_out["proteccion"])
    else:
        breaker_out_dibujo = datos.get("PR_UPS_OUT", eng_main_out["proteccion"])

    aplica_multi_out = datos.get("Multivoltaje", False) and datos["Trafo Salida"] != "Ninguno"
    v_out_main = datos["Voltaje GABPAR"] if "Paralelo" in datos["Topología"] else datos["Voltaje Out"]
    lineas_brk_out = generar_texto_breaker(v_out_main, kva_tot, False, breaker_out_dibujo, aplica_multi_out)
    dibujar_textos_breaker(x_c + SEPARACION_TEXTO_X, y - 4, lineas_brk_out)

    if datos["Filtro"] not in ["FAA", "CR FA"]:
        clave_salida = "SALIDA_GABPAR" if "Paralelo" in datos["Topología"] else ("SALIDA_FILTRO" if datos["Filtro"] != "Ninguno" else "SALIDA_UPS")
        dibujar_globo(x_c + OFFSET_GLOBO_SALIDA_FINAL[0], y + OFFSET_GLOBO_SALIDA_FINAL[1], clave_salida)

    y -= ESPACIO_BREAKER_CARGA
    msp.add_text("SALIDA A CARGA", height=TAMANO_TITULO).set_placement((x_c, y - 10), align=TextEntityAlignment.CENTER)

    y_max = 20
    y_min = y - 30
    alto_dibujo = y_max - y_min
    centro_y_dibujo = (y_max + y_min) / 2
    if num_ups == 1:
        if aplica_multi_centrado:
            x_min, x_max = -DISTANCIA_X_BAT - 60, 120
        else:
            x_min, x_max = -DISTANCIA_X_BAT - 70, 70
    else:
        offset_paralelo = -((num_ups - 1) * ESPACIO_PARALELO) / 2
        x_min = offset_paralelo - DISTANCIA_X_BAT - 70
        x_max = abs(offset_paralelo) + 70

    if datos["Bypass Externo"] == "Sí":
        x_min = min(x_min, (offset_paralelo if num_ups > 1 else 0) - 200)
    if datos["Filtro"] in ["FAA", "CR FA"]:
        x_min = min(x_min, (offset_paralelo if num_ups > 1 else 0) - 150)
    if datos.get("Multiples Piernas"):
        x_min = min(x_min, -100)
        x_max = max(x_max, 100)

    ancho_dibujo = max(abs(x_min - x_c), abs(x_max - x_c)) * 2
    centro_x_dibujo = x_c

    espacio_libre_ancho = 350.0
    espacio_libre_alto = 377.07
    factor_escala = max(1.0, max(ancho_dibujo / espacio_libre_ancho, alto_dibujo / espacio_libre_alto) * FACTOR_HOLGURA_MARCO)

    cx_centro_absoluto = 280.0
    cy_centro_absoluto = 215.0
    insert_x = centro_x_dibujo - (cx_centro_absoluto * factor_escala)
    insert_y = centro_y_dibujo - (cy_centro_absoluto * factor_escala)
    insertar_bloque("BLK_MARCO", insert=(insert_x, insert_y), dxfattribs={"xscale": factor_escala, "yscale": factor_escala, "zscale": factor_escala})

    modo_calculo = datos.get("Modo Calculo", "Estándar 75°C (Un solo voltaje)")
    requiere_hoja_2 = "75" in str(modo_calculo)

    factor_compresion = 1.0
    total_lineas = 0

    if not requiere_hoja_2:
        secciones = generar_secciones_tabla(datos, kva_u, num_ups, kva_tot, tipo_instalacion="Defecto", idx_tap=0)
        total_lineas = sum(len(sec["lineas"]) for sec in secciones)
        altura_requerida = total_lineas * TABLA_ALTO_RENGLON
        ESPACIO_MAXIMO_TABLA = 365.0
        if altura_requerida > ESPACIO_MAXIMO_TABLA:
            factor_compresion = ESPACIO_MAXIMO_TABLA / altura_requerida

        x_tabla_base = insert_x + (COORD_X_INICIO_TABLA * factor_escala)
        y_tabla_base = insert_y + (COORD_Y_INICIO_TABLA * factor_escala)
        w_tot = TABLA_ANCHO_TOTAL * factor_escala
        w_c1 = TABLA_ANCHO_COL_1 * factor_escala
        h_ren = TABLA_ALTO_RENGLON * factor_escala * factor_compresion
        t_size = TABLA_TAMANO_TEXTO * factor_escala * factor_compresion

        y_curr = y_tabla_base
        msp.add_line((x_tabla_base, y_curr), (x_tabla_base + w_tot, y_curr))
        for sec in secciones:
            y_sec_start = y_curr
            for linea in sec["lineas"]:
                msp.add_text(linea, height=t_size).set_placement((x_tabla_base + w_c1 + (2 * factor_escala), y_curr - (h_ren * 0.8)))
                y_curr -= h_ren
                msp.add_line((x_tabla_base + w_c1, y_curr), (x_tabla_base + w_tot, y_curr))
            y_center_sec = (y_sec_start + y_curr) / 2
            if sec["num"]:
                msp.add_text(str(sec["num"]), height=t_size * 1.3).set_placement((x_tabla_base + (w_c1 / 2), y_center_sec - (t_size * 0.65)), align=TextEntityAlignment.CENTER)
            msp.add_line((x_tabla_base, y_curr), (x_tabla_base + w_tot, y_curr))

        msp.add_line((x_tabla_base, y_tabla_base), (x_tabla_base, y_curr))
        msp.add_line((x_tabla_base + w_c1, y_tabla_base), (x_tabla_base + w_c1, y_curr))
        msp.add_line((x_tabla_base + w_tot, y_tabla_base), (x_tabla_base + w_tot, y_curr))

    if datos["Tipo Equipo"] == "UPS":
        notas_seleccionadas = notas_ups.copy()
    elif datos["Tipo Equipo"] == "CFR":
        notas_seleccionadas = notas_cfr.copy()
    else:
        notas_seleccionadas = notas_amcr.copy()

    if datos.get("Filtro") in ["FAA", "CR FA"]:
        notas_seleccionadas.append("6.-DONAS DE CORRIENTE NO INCLUIDAS.")

    TAMANO_TEXTO_NOTAS = 2.5
    INTERLINEADO_NOTAS = 4.5
    OFFSET_X_NOTAS_CASO_A, OFFSET_Y_NOTAS_CASO_A = 19.13, 70.0
    OFFSET_X_NOTAS_CASO_B, OFFSET_Y_NOTAS_CASO_B = 426, 85.0
    MAX_RENGLONES_TABLA = 40

    if total_lineas <= MAX_RENGLONES_TABLA or requiere_hoja_2:
        y_nota_actual = insert_y + (OFFSET_Y_NOTAS_CASO_A * factor_escala)
        x_nota_actual = insert_x + (OFFSET_X_NOTAS_CASO_A * factor_escala)
        tamano_fuente = TAMANO_TEXTO_NOTAS * factor_escala * factor_compresion
        interlineado_actual = INTERLINEADO_NOTAS * factor_escala * factor_compresion
    else:
        y_nota_actual = insert_y + (OFFSET_Y_NOTAS_CASO_B * factor_escala)
        x_nota_actual = insert_x + (OFFSET_X_NOTAS_CASO_B * factor_escala)
        tamano_fuente = (TAMANO_TEXTO_NOTAS * 0.6) * factor_escala
        interlineado_actual = (INTERLINEADO_NOTAS * 0.6) * factor_escala

    for linea in notas_seleccionadas:
        msp.add_text(linea, height=tamano_fuente).set_placement((x_nota_actual, y_nota_actual))
        y_nota_actual -= interlineado_actual

    fecha_actual = datetime.now().strftime("%m/%y")
    nombre_oficial = obtener_titulo_oficial(datos)
    numero_diag = datos.get("Numero Diagrama", "000000")
    rev_actual = datos.get("Revision Actual", "0")
    nombre_completo = construir_nombre_entrega(numero_diag, nombre_oficial, rev_actual)

    LIMITE_CARACTERES = 40
    factor_ajuste_titulo = LIMITE_CARACTERES / len(nombre_oficial) if len(nombre_oficial) > LIMITE_CARACTERES else 1.0

    estampar_cajetin_completo(msp, insert_x, insert_y, factor_escala, datos, nombre_oficial, factor_ajuste_titulo, fecha_actual)

    # ========================================================
    #   SISTEMA DE DOBLE HOJA (TABLAS 75°C Y MULTIVOLTAJE)
    # ========================================================
    if requiere_hoja_2:
        t_h1 = msp.add_text("HOJA 1 DE 2", height=TAMANO_TEXTO_NUMERO * factor_escala)
        t_h1.set_placement((insert_x + (540 * factor_escala), insert_y + (412 * factor_escala)), align=TextEntityAlignment.RIGHT)
        t_h1.dxf.color = 1

        offset_x_h2 = 580 * factor_escala
        x_h2 = insert_x + offset_x_h2

        insertar_bloque("BLK_MARCO", insert=(x_h2, insert_y), dxfattribs={"xscale": factor_escala, "yscale": factor_escala, "zscale": factor_escala})

        t_h2 = msp.add_text("HOJA 2 DE 2", height=TAMANO_TEXTO_NUMERO * factor_escala)
        t_h2.set_placement((x_h2 + (540 * factor_escala), insert_y + (412 * factor_escala)), align=TextEntityAlignment.RIGHT)
        t_h2.dxf.color = 1

        estampar_cajetin_completo(msp, x_h2, insert_y, factor_escala, datos, nombre_oficial, factor_ajuste_titulo, fecha_actual)

        v_in_orig = datos["Voltaje Red"] if es_trafo_global_dib else (datos["Voltaje GABCONX"] if ("Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí") else (datos["Voltaje Red"] if datos["Tipo Equipo"] == "AMCR" and datos["Trafo Entrada"] != "Ninguno" else datos["Voltaje In"]))
        v_out_orig = datos["Voltaje GABPAR"] if "Paralelo" in datos["Topología"] else datos["Voltaje Out"]

        if modo_calculo == "Multivoltaje 75°C":
            taps_in = list(obtener_familia_voltajes(v_in_orig))
            taps_out = list(obtener_familia_voltajes(v_out_orig))
        else:
            taps_in = [v_in_orig]
            taps_out = [v_out_orig]

        max_taps = max(len(taps_in), len(taps_out))
        while len(taps_in) < max_taps:
            taps_in.append(taps_in[-1])
        while len(taps_out) < max_taps:
            taps_out.append(taps_out[-1])

        sec_charola = []
        sec_libre = []
        for i in range(max_taps):
            datos_t = dict(datos)
            if datos_t.get("Voltaje Red") == v_in_orig:
                datos_t["Voltaje Red"] = taps_in[i]
            if datos_t.get("Voltaje In") == v_in_orig:
                datos_t["Voltaje In"] = taps_in[i]
            if datos_t.get("Voltaje GABCONX") == v_in_orig:
                datos_t["Voltaje GABCONX"] = taps_in[i]
            if datos_t.get("Voltaje Out") == v_out_orig:
                datos_t["Voltaje Out"] = taps_out[i]
            if datos_t.get("Voltaje GABPAR") == v_out_orig:
                datos_t["Voltaje GABPAR"] = taps_out[i]

            sec_charola.append(generar_secciones_tabla(datos_t, kva_u, num_ups, kva_tot, tipo_instalacion="Charola", idx_tap=i))
            sec_libre.append(generar_secciones_tabla(datos_t, kva_u, num_ups, kva_tot, tipo_instalacion="Libre", idx_tap=i))

        def dibujar_tabla_multi(secciones_taps, titulo, y_start, offset_x=0, ancho_total=520):
            total_lineas_sec = sum(max(len(secciones_taps[t][s_idx]["lineas"]) for t in range(max_taps)) for s_idx in range(len(secciones_taps[0])))
            total_lineas_h2 = total_lineas_sec + 2
            altura_base_requerida = total_lineas_h2 * 5.5

            y_limite_cajetin = insert_y + (45.0 * factor_escala)
            espacio_disponible = (y_start - y_limite_cajetin) / factor_escala
            if modo_calculo == "Multivoltaje 75°C" and "TABLA 1" in titulo:
                espacio_disponible = espacio_disponible / 2.05

            f_comp = espacio_disponible / altura_base_requerida if (altura_base_requerida > espacio_disponible and espacio_disponible > 0) else 1.0
            t_size = 2.2 * factor_escala * f_comp
            h_ren = 5.5 * factor_escala * f_comp

            x_b = x_h2 + (COORD_X_INICIO_TABLA * factor_escala) + (offset_x * factor_escala)
            w_tot_h2 = ancho_total * factor_escala
            w_c1_h2 = 18 * factor_escala
            w_col = (w_tot_h2 - w_c1_h2) / max_taps

            msp.add_text(titulo, height=t_size * 1.3).set_placement((x_b + (w_tot_h2 / 2), y_start + (h_ren * 0.5)), align=TextEntityAlignment.CENTER)
            y_c = y_start
            msp.add_line((x_b, y_c), (x_b + w_tot_h2, y_c))
            y_c -= h_ren

            msp.add_text("PTO", height=t_size).set_placement((x_b + (w_c1_h2 / 2), y_c + (h_ren * 0.2)), align=TextEntityAlignment.CENTER)
            for i in range(max_taps):
                txt_col = f"Tensión: {taps_in[i]}" if taps_in[i] == taps_out[i] else f"Ent: {taps_in[i]} / Sal: {taps_out[i]}"
                msp.add_text(txt_col, height=t_size).set_placement((x_b + w_c1_h2 + (i * w_col) + (w_col / 2), y_c + (h_ren * 0.2)), align=TextEntityAlignment.CENTER)
            msp.add_line((x_b, y_c), (x_b + w_tot_h2, y_c))

            for s_idx in range(len(secciones_taps[0])):
                max_lines = max(len(secciones_taps[t][s_idx]["lineas"]) for t in range(max_taps))
                y_sec_start = y_c
                for t in range(max_taps):
                    sec = secciones_taps[t][s_idx]
                    y_txt = y_sec_start
                    for linea in sec["lineas"]:
                        msp.add_text(linea, height=t_size).set_placement((x_b + w_c1_h2 + (t * w_col) + (2 * factor_escala), y_txt - (h_ren * 0.8)))
                        y_txt -= h_ren
                y_c = y_sec_start - (max_lines * h_ren)

                num_g = str(secciones_taps[0][s_idx]["num"])
                if num_g:
                    msp.add_text(num_g, height=t_size * 1.3).set_placement((x_b + (w_c1_h2 / 2), ((y_sec_start + y_c) / 2) - (t_size * 0.65)), align=TextEntityAlignment.CENTER)
                msp.add_line((x_b, y_c), (x_b + w_tot_h2, y_c))

            msp.add_line((x_b, y_start), (x_b, y_c))
            for i in range(max_taps + 1):
                xl = x_b + w_c1_h2 + (i * w_col)
                msp.add_line((xl, y_start), (xl, y_c))

            return y_c - (8 * factor_escala * f_comp)

        y_inicial_tablas = insert_y + (385 * factor_escala)
        if modo_calculo == "Multivoltaje 75°C":
            y_libre = dibujar_tabla_multi(sec_charola, "TABLA 1: CÁLCULO DE CABLEADO PARA INSTALACIÓN EN DUCTO (75°C)", y_inicial_tablas, offset_x=0, ancho_total=520)
            dibujar_tabla_multi(sec_libre, "TABLA 2: CÁLCULO DE CABLEADO PARA INSTALACIÓN AL AIRE LIBRE (75°C)", y_libre, offset_x=0, ancho_total=520)
        else:
            dibujar_tabla_multi(sec_charola, "TABLA 1: DUCTO (75°C)", y_inicial_tablas, offset_x=0, ancho_total=255)
            dibujar_tabla_multi(sec_libre, "TABLA 2: AIRE LIBRE (75°C)", y_inicial_tablas, offset_x=265, ancho_total=255)

    nombre_archivo = nombre_completo + ".dxf"
    return doc, nombre_archivo


# ==========================================
#   GESTOR DE CACHÉ POR FIRMA Y LAZY GENERATION
# ==========================================
def construir_firma_plano(datos: dict) -> tuple:
    """Genera una tupla inmutable con todos los parámetros e historial de revisiones que modifican el plano."""
    pares = []
    for k, v in sorted(datos.items(), key=lambda x: str(x[0])):
        val_str = json.dumps(v, sort_keys=True, ensure_ascii=False) if isinstance(v, (list, dict)) else str(v)
        pares.append((str(k), val_str))
    pares.append(("_fecha_cajetin", datetime.now().strftime("%m/%y")))
    return tuple(pares)


def construir_doc_dxf(datos: dict):
    """Arma el objeto ezdxf en memoria y exporta sus bytes DXF una sola vez."""
    doc, nombre_archivo = generar_diagrama_dxf(datos)
    memoria_dxf = io.StringIO()
    doc.write(memoria_dxf)
    dxf_bytes = memoria_dxf.getvalue().encode("utf-8")
    return doc, dxf_bytes, nombre_archivo


def obtener_o_generar_doc(firma_actual: tuple, funcion_constructor):
    """Reutiliza el plano en memoria si la firma coincide o limpia y reconstruye solo el DXF base si cambió."""
    cache = st.session_state.setdefault(
        "plano_cache",
        {
            "firma": None,
            "doc": None,
            "dxf_data": None,
            "file_name": None,
            "preview_imgs_bytes": None,
            "pdf_bytes": None,
            "zip_bytes": None,
            "json_bytes": None,
        },
    )
    if cache["firma"] != firma_actual or cache["doc"] is None:
        doc, dxf_bytes, nombre_archivo = funcion_constructor()
        cache.update(
            {
                "firma": firma_actual,
                "doc": doc,
                "dxf_data": dxf_bytes,
                "file_name": nombre_archivo,
                "preview_imgs_bytes": None,
                "pdf_bytes": None,
                "zip_bytes": None,
                "json_bytes": None,
            }
        )
    return cache


def asegurar_formatos_cache(datos: dict, pedir_preview: bool = False, pedir_pdf: bool = False):
    """Garantiza generación diferida (Lazy): construye doc 1 sola vez y empaqueta DXF + PDF + JSON."""
    fecha_hoy = datetime.now().strftime("%m/%y")
    datos_export = dict(datos)
    datos_export["Historial Revisiones"] = obtener_historial_efectivo(datos, fecha_hoy)

    firma_actual = construir_firma_plano(datos_export)
    cache = obtener_o_generar_doc(firma_actual, lambda: construir_doc_dxf(datos_export))

    if cache.get("json_bytes") is None:
        cache["json_bytes"] = construir_proyecto_json_bytes(datos_export)

    es_doble_hoja = "75" in str(datos_export.get("Modo Calculo", ""))
    falta_preview = pedir_preview and cache["preview_imgs_bytes"] is None
    falta_pdf = pedir_pdf and cache["pdf_bytes"] is None

    if falta_preview or falta_pdf:
        imgs_bytes, pdf_bytes = renderizar_preview_y_pdf(
            cache["doc"],
            doble_hoja=es_doble_hoja,
            generar_preview=falta_preview,
            generar_pdf=falta_pdf,
        )
        if falta_preview and imgs_bytes is not None:
            cache["preview_imgs_bytes"] = imgs_bytes
        if falta_pdf and pdf_bytes is not None:
            cache["pdf_bytes"] = pdf_bytes

    if pedir_pdf and cache["pdf_bytes"] is not None and cache["zip_bytes"] is None:
        nombre_dxf = cache["file_name"]
        nombre_pdf = nombre_dxf.replace(".dxf", ".pdf")
        nombre_json = nombre_dxf.replace(".dxf", ".json")
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(nombre_dxf, cache["dxf_data"])
            zf.writestr(nombre_pdf, cache["pdf_bytes"])
            zf.writestr(nombre_json, cache["json_bytes"])
        cache["zip_bytes"] = zip_buf.getvalue()

    return cache

# ==========================================
#   INTERFAZ WEB STREAMLIT (COLORES Y FUENTE)
# ==========================================
st.set_page_config(page_title="Generador Industronic", layout="wide")

# Precarga única en RAM al iniciar el servidor (evita lecturas de disco en los callbacks)
cargar_bloques_dxf(CARPETA_BLOQUES)
inicializar_fuente_cad()
cargar_imagenes_componentes(CARPETA_BLOQUES)

st.markdown("""
<style>
    .block-container { padding-top: 1.5rem !important; }
    h1 { padding-top: -6rem !important; margin-top: -30px !important; }
    div[data-testid="stVerticalBlockBorderWrapper"]:has(h3:contains("Resumen de Información")) {
        background-color: #121212 !important; border-radius: 16px !important; border: 1px solid #333 !important;
        box-shadow: 0 10px 30px rgba(0,0,0,0.6) !important; padding: 10px 15px !important;
    }
    @import url('https://fonts.googleapis.com/css2?family=Nunito:wght@800;900&display=swap');
    .tarjeta-base { padding: 15px; border-radius: 12px; text-align: center; color: white; font-family: 'Nunito', sans-serif; font-size: 20px; font-weight: 900; margin-bottom: 20px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); }
    .color-equipo  { background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%); } 
    .color-bateria { background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); } 
    .color-extras  { background: linear-gradient(135deg, #FF8008 0%, #FFA03A 100%); } 
    .color-diseno  { background: linear-gradient(135deg, #8E2DE2 0%, #4A00E0 100%); } 
    div.stButton > button, div[data-testid="stDownloadButton"] > button { color: white !important; border: none; border-radius: 8px; font-family: 'Nunito', sans-serif; font-size: 18px; font-weight: 900; padding: 15px; transition: 0.3s; min-height: 58px; }
    div.stButton > button { background: linear-gradient(135deg, #ff416c 0%, #ff4b2b 100%); }
    div.stButton > button:hover { transform: scale(1.02); box-shadow: 0 5px 15px rgba(255, 65, 108, 0.4); }
    div.stButton > button[kind="secondary"] { background: linear-gradient(135deg, #2b5876 0%, #4e4376 100%) !important; }
    div.stButton > button[kind="secondary"]:hover { transform: scale(1.02); box-shadow: 0 5px 15px rgba(78, 67, 118, 0.45) !important; }
    div[data-testid="stDownloadButton"] > button { background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%); }
    div[data-testid="stDownloadButton"] > button:hover { transform: scale(1.02); box-shadow: 0 5px 20px rgba(80, 150, 255, 0.6); }
    div.stButton, div[data-testid="stDownloadButton"] { margin-top: 18px; z-index: 10; position: relative; }
    [data-testid="stAppViewContainer"] { background-image: url('data:image/svg+xml;utf8,<svg viewBox="0 0 1440 320" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg"><path fill="%231E2A45" fill-opacity="0.8" d="M0,192L48,197.3C96,203,192,213,288,229.3C384,245,480,267,576,250.7C672,235,768,181,864,181.3C960,181,1056,235,1152,234.7C1248,235,1344,181,1392,154.7L1440,128L1440,320L1392,320C1344,320,1248,320,1152,320C1056,320,960,320,864,320C768,320,672,320,576,320C480,320,384,320,288,320C192,320,96,320,48,320L0,320Z"></path><path fill="%23283759" fill-opacity="1" d="M0,256L48,245.3C96,235,192,213,288,213.3C384,213,480,235,576,224C672,213,768,171,864,170.7C960,171,1056,213,1152,218.7C1248,224,1344,192,1392,176L1440,160L1440,320L1392,320C1344,320,1248,320,1152,320C1056,320,960,320,864,320C768,320,672,320,576,320C480,320,384,320,288,320C192,320,96,320,48,320L0,320Z"></path></svg>'); background-repeat: no-repeat; background-position: bottom center; background-attachment: fixed; background-size: 100vw 35vh; }
    div[data-baseweb="select"] > div, div[data-baseweb="input"] > div { transition: all 0.3s ease !important; }
    div[data-baseweb="select"] > div:hover, div[data-baseweb="input"] > div:hover {
        border-color: rgba(255, 255, 255, 0.65) !important;
        box-shadow: 0 0 8px rgba(255, 255, 255, 0.15) !important;
    }
    /* Botón compacto exclusivo para el encabezado de Vista Previa */
    div[data-testid="stHorizontalBlock"]:has(#titulo-vista-previa) {
        align-items: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has(#titulo-vista-previa) div[data-testid="column"] {
        display: flex !important;
        align-items: center !important;
        justify-content: flex-start !important;
    }
    div[data-testid="stHorizontalBlock"]:has(#titulo-vista-previa) button[kind="secondary"] {
        background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%) !important;
        color: white !important;
        border: none !important;
        height: 38px !important;
        min-height: 38px !important;
        padding: 0 1rem !important;
        margin: 0 !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has(#titulo-vista-previa) button[kind="secondary"]:hover {
        transform: scale(1.02) !important;
        box-shadow: 0 5px 15px rgba(56, 239, 125, 0.4) !important;
    }
</style>
""", unsafe_allow_html=True)

logo_html = """<div style="display: flex; align-items: center; gap: 15px; margin-bottom: 10px; margin-top: 20px;">
<svg width="65" height="65" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
<circle cx="50" cy="50" r="50" fill="#124DCC"/>
<rect x="32" y="25" width="12" height="32" fill="white"/>
<rect x="32" y="62" width="12" height="12" fill="white"/>
<rect x="56" y="25" width="12" height="12" fill="white"/>
<rect x="56" y="42" width="12" height="32" fill="white"/>
</svg>
<span style="font-family: 'Segoe UI', Arial, sans-serif; font-size: 44px; font-weight: 500; color: #ffffff; letter-spacing: -1px;">
Industronic
</span>
</div>"""

# --- INICIO DE LA CABECERA ---
# Renderizamos el logo directamente sin columnas
st.markdown(logo_html, unsafe_allow_html=True)

# Renderizamos los títulos justo debajo, ocupando todo el ancho
st.markdown('<div style="padding-top: 5px; font-size: 2.6rem; font-weight: 800; line-height: 1.1;">CREADOR DE DIAGRAMAS UNIFILARES</div>', unsafe_allow_html=True)
st.markdown("Plataforma Web para Generación Automática de Diagramas Unifilares CAD (DXF)")

st.divider()
# --- FIN DE LA CABECERA ---

# Estilo compacto exclusivo para botones auxiliares dentro de desplegables (cargador e historial)
st.markdown("""
<style>
    div[data-testid="stExpander"] div.stButton > button {
        min-height: 38px !important;
        padding: 6px 14px !important;
        font-size: 14px !important;
        margin-top: 6px !important;
    }
</style>
""", unsafe_allow_html=True)


# ==========================================================
#   HIDRATACIÓN SEGURA DE SESIÓN (JSON / PDF / DWG / DXF)
# ==========================================================
LISTA_DIBUJANTES = ["AACR", "YGHG", "JCTF", "IMC", "MRE", "Nuevo..."]
LISTA_REVISORES = ["JAAB", "Nuevo..."]


def asegurar_opcion_estado(key: str, opciones: list, por_defecto=None):
    """Mantiene st.session_state[key] dentro de las opciones válidas del selector actual."""
    if not opciones:
        return
    defecto = por_defecto if (por_defecto in opciones) else opciones[0]
    if key not in st.session_state or st.session_state[key] not in opciones:
        st.session_state[key] = defecto


def limpiar_claves_calibres_ui():
    for k in list(st.session_state.keys()):
        if k.startswith(("hf_", "cf_", "ht_", "ct_")):
            del st.session_state[k]


def _asignar_selector_iniciales(key_sel: str, key_custom: str, lista_opciones: list, valor: str, defecto: str):
    val_limpio = (valor or defecto).strip().upper() or defecto
    if val_limpio in lista_opciones and val_limpio != "Nuevo...":
        st.session_state[key_sel] = val_limpio
    else:
        st.session_state[key_sel] = "Nuevo..."
        st.session_state[key_custom] = val_limpio


def aplicar_proyecto_a_sesion(proyecto: dict, mensaje_origen: str = ""):
    """Hidrata controles eléctricos, firmas originales preservadas y datos de la nueva revisión."""
    doc_info = proyecto.get("documento", {})
    cfg = proyecto.get("configuracion", {})
    fecha_hoy = datetime.now().strftime("%m/%y")

    # 1. Documento, firmas originales y autor de revisión
    st.session_state["ui_numero_diagrama"] = str(doc_info.get("numero_diagrama", "000000"))[:7]
    rev_cargada = str(doc_info.get("revision_actual", "0")).strip().upper()
    rev_final = rev_cargada if rev_cargada in ORDEN_REVISIONES else "A"
    st.session_state["ui_revision_actual"] = rev_final
    st.session_state["_prev_rev_ui"] = rev_final
    st.session_state["ui_desc_revision"] = str(doc_info.get("descripcion_revision", ""))
    st.session_state["ui_usar_nombre_heredado"] = bool(doc_info.get("usar_nombre_heredado", False))
    st.session_state["ui_nombre_base_heredado"] = str(doc_info.get("nombre_base_heredado", ""))

    dib_orig = str(doc_info.get("dibujo", "AACR")).strip() or "AACR"
    rev_orig = str(doc_info.get("reviso", "JAAB")).strip() or "JAAB"
    fecha_orig = str(doc_info.get("fecha_original", fecha_hoy)).strip() or fecha_hoy
    autor_rev = str(doc_info.get("realizo_revision", dib_orig)).strip() or "AACR"

    _asignar_selector_iniciales("ui_dibujo_sel", "nuevo_dibujo", LISTA_DIBUJANTES, dib_orig, "AACR")
    _asignar_selector_iniciales("ui_reviso_sel", "nuevo_reviso", LISTA_REVISORES, rev_orig, "JAAB")
    _asignar_selector_iniciales("ui_dib_orig_sel", "nuevo_dib_orig", LISTA_DIBUJANTES, dib_orig, "AACR")
    _asignar_selector_iniciales("ui_rev_orig_sel", "nuevo_rev_orig", LISTA_REVISORES, rev_orig, "JAAB")
    _asignar_selector_iniciales("ui_autor_rev_sel", "nuevo_autor_rev", LISTA_DIBUJANTES, autor_rev, "AACR")

    st.session_state["ui_fecha_original"] = fecha_orig
    st.session_state["_ultimo_dib_rev0"] = dib_orig
    st.session_state["_ultimo_rev_rev0"] = rev_orig
    st.session_state["_ultima_fecha_rev0"] = fecha_orig

    # 2. Equipo principal, capacidad y voltajes
    st.session_state["ui_modo_calculo"] = cfg.get("modo_calculo", "Estándar 75°C (Un solo voltaje)")
    t_eq = cfg.get("tipo_equipo", "UPS")
    st.session_state["ui_tipo_equipo"] = t_eq
    st.session_state["_prev_tipo_equipo"] = t_eq

    cap_raw = str(cfg.get("capacidad", "10 KVA")).strip()
    cap_cust = str(cfg.get("cap_custom", "")).strip()

    if t_eq in ("TA", "AT"):
        m_num = re.search(r"(\d+)", cap_raw)
        st.session_state["ui_cap_trafo"] = max(1, min(2000, int(m_num.group(1)) if m_num else 50))
    elif t_eq == "UPS":
        if cap_raw == "Otra...":
            st.session_state["ui_cap_ups"] = "Otra..."
            st.session_state["ui_cap_ups_custom"] = cap_cust
        elif cap_raw in CAPACIDADES_UPS:
            st.session_state["ui_cap_ups"] = cap_raw
        else:
            num_limpio = cap_raw.replace(" KVA", "").strip()
            if f"{num_limpio} KVA" in CAPACIDADES_UPS:
                st.session_state["ui_cap_ups"] = f"{num_limpio} KVA"
            else:
                st.session_state["ui_cap_ups"] = "Otra..."
                st.session_state["ui_cap_ups_custom"] = num_limpio
    elif t_eq == "CFR":
        st.session_state["ui_cap_cfr"] = cap_raw if cap_raw in CAPACIDADES_CFR else "10 KVA"
    elif t_eq == "AMCR":
        st.session_state["ui_cap_amcr"] = cap_raw if cap_raw in CAPACIDADES_AMCR else "10 KVA"
    elif t_eq == "FAA":
        opc_faa_base = sorted(list(set(CAPACIDADES_FAA_L + CAPACIDADES_FAA_H)), key=int)
        c_faa = cap_raw.replace(".0", "")
        if c_faa in opc_faa_base:
            st.session_state["ui_cap_faa"] = c_faa
        else:
            st.session_state["ui_cap_faa"] = "Otra"
            try:
                st.session_state["ui_cap_faa_custom"] = max(1.0, float(cap_cust or cap_raw))
            except ValueError:
                st.session_state["ui_cap_faa_custom"] = 60.0
    elif t_eq == "CR FA":
        opc_crfa_base = sorted(list(set(CAPACIDADES_CRFA_L + CAPACIDADES_CRFA_H)), key=int)
        c_crfa = cap_raw.replace(".0", "")
        if c_crfa in opc_crfa_base:
            st.session_state["ui_cap_crfa"] = c_crfa
        else:
            st.session_state["ui_cap_crfa"] = "Otra"
            try:
                st.session_state["ui_cap_crfa_custom"] = max(1.0, float(cap_cust or cap_raw))
            except ValueError:
                st.session_state["ui_cap_crfa_custom"] = 60.0

    fam_val = str(cfg.get("familia", "M1")).strip() or "HF"
    st.session_state["ui_familia_ups"] = fam_val if fam_val in ["M1", "N1", "R1", "MR1", "HF"] else "M1"
    st.session_state["ui_conn_in"] = cfg.get("conn_in", "Estrella")
    st.session_state["ui_conn_out"] = cfg.get("conn_out", "Estrella")
    if cfg.get("voltaje_seleccionado_multi"):
        st.session_state["ui_voltaje_multi"] = cfg["voltaje_seleccionado_multi"]
    st.session_state["ui_voltaje_in"] = cfg.get("voltaje_in", "127/220V")
    st.session_state["ui_voltaje_out"] = cfg.get("voltaje_out", "127/220V")
    st.session_state["ui_voltaje_red"] = cfg.get("voltaje_red", cfg.get("voltaje_in", "127/220V"))

    # 3. Baterías y transformadores
    st.session_state["ui_bat_tipo"] = cfg.get("bat_tipo", "Plomo-ácido")
    st.session_state["ui_bat_ubi"] = cfg.get("bat_ubi", "Externo")
    st.session_state["ui_trafo_in"] = bool(cfg.get("trafo_in", False))
    if cfg.get("tipo_trafo_in") in ["AT (Autotransformador)", "TA (Transformador de Aislamiento)"]:
        st.session_state["trafo_in_secreto"] = cfg["tipo_trafo_in"]
    st.session_state["ui_trafo_out"] = bool(cfg.get("trafo_out", False))
    if cfg.get("tipo_trafo_out") in ["AT (Autotransformador)", "TA (Transformador de Aislamiento)"]:
        st.session_state["trafo_out_secreto"] = cfg["tipo_trafo_out"]
    gab_t = str(cfg.get("gabinete_trafo", "Un Solo Gabinete"))
    st.session_state["ui_gabinete_trafo"] = "Gabinetes Separados" if "Separados" in gab_t else "Un Solo Gabinete"

    # 4. Topología y accesorios
    st.session_state["ui_topologia"] = cfg.get("topologia", "Unitario")
    st.session_state["ui_cantidad_ups"] = str(cfg.get("cantidad_ups", "2")) if str(cfg.get("cantidad_ups", "2")) in ["2", "3", "4"] else "2"
    st.session_state["ui_gabconx"] = bool(cfg.get("gabconx", True))
    st.session_state["ui_voltaje_gabconx"] = cfg.get("voltaje_gabconx", cfg.get("voltaje_in", "127/220V"))
    st.session_state["ui_voltaje_gabpar"] = cfg.get("voltaje_gabpar", cfg.get("voltaje_out", "127/220V"))
    st.session_state["ui_config_trafo_in"] = cfg.get("config_trafo_in", "Capacidad total del sistema")

    f_acc = cfg.get("filtro", "Ninguno")
    st.session_state["ui_filtro"] = f_acc
    cap_f_acc = str(cfg.get("cap_filtro_acc", "N/A")).replace(".0", "").strip()
    if f_acc == "FAA":
        opc_faa_a = sorted(list(set(CAPACIDADES_FAA_L + CAPACIDADES_FAA_H)), key=int)
        if cap_f_acc in opc_faa_a:
            st.session_state["ui_cap_faa_acc"] = cap_f_acc
        elif cap_f_acc.isdigit():
            st.session_state["ui_cap_faa_acc"] = "Otra"
            st.session_state["ui_cap_faa_acc_custom"] = int(cap_f_acc)
    elif f_acc == "CR FA":
        opc_crfa_a = sorted(list(set(CAPACIDADES_CRFA_L + CAPACIDADES_CRFA_H)), key=int)
        if cap_f_acc in opc_crfa_a:
            st.session_state["ui_cap_crfa_acc"] = cap_f_acc
        elif cap_f_acc.isdigit():
            st.session_state["ui_cap_crfa_acc"] = "Otra"
            st.session_state["ui_cap_crfa_acc_custom"] = int(cap_f_acc)

    st.session_state["ui_bpe"] = bool(cfg.get("bpe", False))
    st.session_state["ui_spv"] = bool(cfg.get("spv", False))
    st.session_state["ui_cap_spv"] = cfg.get("cap_spv", "100 kA")

    # 5. Historial y calibres manuales
    st.session_state["historial_revisiones"] = list(proyecto.get("historial_revisiones", []))
    st.session_state["ajustes_manuales_cargados"] = dict(proyecto.get("ajustes_manuales", {}))
    st.session_state["_hidratar_firma_ajustes"] = True
    limpiar_claves_calibres_ui()

    if "plano_cache" in st.session_state:
        st.session_state["plano_cache"].update({
            "firma": None, "doc": None, "dxf_data": None, "file_name": None,
            "preview_imgs_bytes": None, "pdf_bytes": None, "zip_bytes": None, "json_bytes": None,
        })
    if mensaje_origen:
        st.session_state["_banner_proyecto_cargado"] = mensaje_origen


def cb_decodificar_nombre_manual():
    txt_nom = st.session_state.get("input_nombre_antiguo", "").strip()
    if txt_nom:
        proy = decodificar_plano_existente(txt_nom, "", b"")
        doc_i = proy["documento"]
        aplicar_proyecto_a_sesion(
            proy,
            f"✅ Nombre importado: Folio **{doc_i['numero_diagrama']}** | Nueva revisión: **REV {doc_i['revision_actual']}**. Captura en Diseño y Revisión quién hizo el plano original y su fecha."
        )


def cb_nuevo_diagrama_limpio():
    fecha_hoy = datetime.now().strftime("%m/%y")
    proy_limpio = {
        "documento": {
            "numero_diagrama": "000000", "revision_actual": "0", "descripcion_revision": "",
            "usar_nombre_heredado": False, "nombre_base_heredado": "",
            "dibujo": "AACR", "reviso": "JAAB", "fecha_original": fecha_hoy,
            "realizo_revision": "AACR", "fecha_revision": fecha_hoy,
        },
        "configuracion": {},
        "ajustes_manuales": {},
        "historial_revisiones": [],
    }
    st.session_state["input_nombre_antiguo"] = ""
    st.session_state["_ultimo_token_archivo"] = None
    aplicar_proyecto_a_sesion(proy_limpio, "🧹 Formulario restablecido para un diagrama nuevo (REV 0).")


def cb_avanzar_siguiente_revision():
    rev_act = st.session_state.get("ui_revision_actual", "0")
    fecha_hoy = datetime.now().strftime("%m/%y")

    if rev_act == "0":
        # Congelamos al creador de REV 0 como autor original en el bloque izquierdo
        dib_sel = st.session_state.get("ui_dibujo_sel", "AACR")
        dib_0 = st.session_state.get("nuevo_dibujo", "AACR") if dib_sel == "Nuevo..." else dib_sel
        rev_sel = st.session_state.get("ui_reviso_sel", "JAAB")
        rev_0 = st.session_state.get("nuevo_reviso", "JAAB") if rev_sel == "Nuevo..." else rev_sel
        _asignar_selector_iniciales("ui_dib_orig_sel", "nuevo_dib_orig", LISTA_DIBUJANTES, dib_0, "AACR")
        _asignar_selector_iniciales("ui_rev_orig_sel", "nuevo_rev_orig", LISTA_REVISORES, rev_0, "JAAB")
        if not st.session_state.get("ui_fecha_original"):
            st.session_state["ui_fecha_original"] = fecha_hoy
    else:
        # Archivamos la revisión actual (ej. REV A) en el historial para que REV B quede arriba de A
        aut_sel = st.session_state.get("ui_autor_rev_sel", "AACR")
        autor_rev_act = st.session_state.get("nuevo_autor_rev", "AACR") if aut_sel == "Nuevo..." else aut_sel
        desc_act = st.session_state.get("ui_desc_revision", "").strip().upper()
        hist = list(st.session_state.get("historial_revisiones", []))
        idx_ex = next((i for i, r in enumerate(hist) if str(r.get("rev", "")).upper() == rev_act), None)
        fila = {"rev": rev_act, "fecha": fecha_hoy, "autor": autor_rev_act, "descripcion": desc_act}
        if idx_ex is None:
            hist.append(fila)
        else:
            hist[idx_ex] = fila
        st.session_state["historial_revisiones"] = hist

    nueva_rev = calcular_siguiente_revision(rev_act)
    st.session_state["ui_revision_actual"] = nueva_rev
    st.session_state["_prev_rev_ui"] = nueva_rev
    st.session_state["ui_desc_revision"] = ""


# ==========================================================
#   📂 CARGADOR DE PROYECTOS (.JSON) Y PLANOS ANTIGUOS (.PDF / .DWG / .DXF)
# ==========================================================
if "historial_revisiones" not in st.session_state:
    st.session_state["historial_revisiones"] = []

with st.expander("📂 Cargar Proyecto (.json) o Crear Revisión de Plano Existente (.pdf / .dwg / .dxf)", expanded=False):
    col_up1, col_up2 = st.columns([1.3, 1.7])
    with col_up1:
        archivo_importado = st.file_uploader(
            "Sube un proyecto (.json) o un plano anterior (.pdf, .dwg, .dxf):",
            type=["json", "pdf", "dwg", "dxf"],
            key="uploader_proyecto_rev",
        )
        reanalizar_click = False
        if archivo_importado is not None:
            reanalizar_click = st.button("🔄 Volver a leer cajetín del archivo", type="secondary", use_container_width=True)

        if archivo_importado is not None:
            token_actual = f"v3_{archivo_importado.name}_{archivo_importado.size}"
            if reanalizar_click or st.session_state.get("_ultimo_token_archivo") != token_actual:
                st.session_state["_ultimo_token_archivo"] = token_actual
                ext_up = Path(archivo_importado.name).suffix.lower()
                try:
                    raw_bytes = archivo_importado.getvalue()
                    if ext_up == ".json":
                        proy_leido = json.loads(raw_bytes.decode("utf-8"))
                        doc_i = proy_leido.get("documento", {})
                        aplicar_proyecto_a_sesion(
                            proy_leido,
                            f"✅ Proyecto JSON cargado: Folio **{doc_i.get('numero_diagrama', '000000')}** | Original: **{doc_i.get('dibujo', '')}** (`{doc_i.get('fecha_original', '')}`) | Revisión activa: **REV {doc_i.get('revision_actual', '0')}**."
                        )
                    else:
                        txt_interno = extraer_texto_archivo_plano(archivo_importado.name, raw_bytes)
                        proy_migrado = decodificar_plano_existente(archivo_importado.name, txt_interno, raw_bytes)
                        doc_i = proy_migrado["documento"]
                        if proy_migrado.get("cajetin_detectado"):
                            det_msg = f"Cajetín detectado: Dibujó **{doc_i['dibujo']}** (`{doc_i['fecha_original']}`), Revisó **{doc_i['reviso']}**"
                        elif ext_up == ".dwg":
                            det_msg = "⚠️ El .DWG comprime sus textos internos en binario (sube su .PDF o .DXF para leer autor/fecha automáticamente, o ajústalos en Diseño y Revisión)"
                        else:
                            det_msg = "⚠️ Este PDF tiene el cajetín trazado como curvas/imagen sin texto seleccionable; verifica iniciales y fecha original en Diseño y Revisión"
                        aplicar_proyecto_a_sesion(
                            proy_migrado,
                            f"✅ Plano {ext_up.upper()} importado: Folio **{doc_i['numero_diagrama']}** | {det_msg} | Nueva revisión: **REV {doc_i['revision_actual']}**."
                        )
                except Exception as e_imp:
                    st.error(f"No se pudo interpretar el archivo {archivo_importado.name}: {e_imp}")

    with col_up2:
        st.text_input(
            "O pega directamente el nombre del archivo viejo desde tu carpeta (ideal para .dwg pesados):",
            placeholder="Ej. 708577 DIAGRAMA UNIFILAR UPS-IND HF 13100 M1 100KVA 3F VN 127-220V",
            key="input_nombre_antiguo",
        )
        c_b1, c_b2 = st.columns(2)
        with c_b1:
            st.button("🔍 Cargar desde nombre", on_click=cb_decodificar_nombre_manual, type="secondary", use_container_width=True)
        with c_b2:
            st.button("🧹 Nuevo diagrama en blanco", on_click=cb_nuevo_diagrama_limpio, type="secondary", use_container_width=True)

if st.session_state.get("_banner_proyecto_cargado"):
    st.success(st.session_state["_banner_proyecto_cargado"])

# --- ⚙️ OPCIONES AVANZADAS DE INGENIERÍA ---
with st.expander("⚙️ Otros Calculos", expanded=False):
    opciones_modo_calc = ["Estándar 75°C (Un solo voltaje)", "Multivoltaje 75°C", "Temperatura 90°C"]
    asegurar_opcion_estado("ui_modo_calculo", opciones_modo_calc, "Estándar 75°C (Un solo voltaje)")
    modo_calculo = st.radio(
        "Selecciona el modo de cálculo:",
        opciones_modo_calc,
        horizontal=True,
        key="ui_modo_calculo",
    )

calc_multivoltaje = modo_calculo == "Multivoltaje 75°C"
calc_75_single = modo_calculo == "Estándar 75°C (Un solo voltaje)"
st.write("")

col1, col2, col3, col4 = st.columns(4)

conn_in = "Estrella"
conn_out = "Estrella"
cap_seleccionada_ui = ""
cap_custom_ui = ""
voltaje_seleccionado = ""
cfg_nativa = {
    "activo": False, "v_nativo": None, "nativos_disponibles": [],
    "req_trafo_in": False, "tipo_trafo_in": "AT (Autotransformador)", "forzar_ta_in": False,
    "req_trafo_out": False, "tipo_trafo_out": "AT (Autotransformador)", "forzar_ta_out": False,
}

with col1:
    with st.container(border=True):
        st.markdown('<div class="tarjeta-base color-equipo">⚡ Equipo Principal</div>', unsafe_allow_html=True)

        opciones_equipos = ["UPS", "CFR", "AMCR"] if calc_multivoltaje else ["UPS", "CFR", "AMCR", "FAA", "CR FA", "TA", "AT"]
        asegurar_opcion_estado("ui_tipo_equipo", opciones_equipos, "UPS")
        tipo_equipo = st.radio("Tipo de Equipo:", opciones_equipos, horizontal=True, key="ui_tipo_equipo")

        if st.session_state.get("_prev_tipo_equipo") != tipo_equipo:
            st.session_state["_prev_tipo_equipo"] = tipo_equipo
            st.session_state["ui_bat_tipo"] = "Ninguna" if tipo_equipo in ["CFR", "AMCR", "FAA", "CR FA", "TA", "AT"] else "Plomo-ácido"

        voltajes_l = ["120/208V", "127/220V", "139/240V"]
        voltajes_h = ["230/400V", "254/440V", "265/460V", "277/480V"]
        es_trafo_puro = tipo_equipo in ["TA", "AT"]
        es_cap_libre_ups = False
        kva_num_ups = 10

        if es_trafo_puro:
            familia = "Ninguna"
            if "ui_cap_trafo" not in st.session_state:
                st.session_state["ui_cap_trafo"] = 50
            cap_input = st.number_input(f"Capacidad {tipo_equipo} (KVA):", min_value=1, max_value=2000, key="ui_cap_trafo")
            capacidad = f"{cap_input} KVA"
            cap_seleccionada_ui = capacidad

            c_in1, c_in2 = st.columns(2)
            with c_in1:
                asegurar_opcion_estado("ui_conn_in", ["Estrella", "Delta"], "Estrella")
                conn_in = st.selectbox("Conexión Entrada:", ["Estrella", "Delta"], key="ui_conn_in")
            with c_in2:
                opc_v_in_t = VOLTAJES_ESTRELLA if conn_in == "Estrella" else VOLTAJES_DELTA
                asegurar_opcion_estado("ui_voltaje_in", opc_v_in_t, opc_v_in_t[0])
                voltaje_in = st.selectbox("Voltaje de Entrada:", opc_v_in_t, key="ui_voltaje_in")

            c_out1, c_out2 = st.columns(2)
            with c_out1:
                asegurar_opcion_estado("ui_conn_out", ["Estrella", "Delta"], "Estrella")
                conn_out = st.selectbox("Conexión Salida:", ["Estrella", "Delta"], key="ui_conn_out")
            with c_out2:
                opc_v_out_t = VOLTAJES_ESTRELLA if conn_out == "Estrella" else VOLTAJES_DELTA
                asegurar_opcion_estado("ui_voltaje_out", opc_v_out_t, opc_v_out_t[0])
                voltaje_out = st.selectbox("Voltaje de Salida:", opc_v_out_t, key="ui_voltaje_out")
        else:
            if tipo_equipo == "UPS":
                opciones_capacidad = CAPACIDADES_UPS + ["Otra..."]
                asegurar_opcion_estado("ui_cap_ups", opciones_capacidad, "10 KVA")
                cap_seleccionada = st.selectbox("Capacidad UPS:", opciones_capacidad, key="ui_cap_ups")
                cap_seleccionada_ui = cap_seleccionada

                if cap_seleccionada == "Otra...":
                    es_cap_libre_ups = True
                    with st.container(border=True):
                        st.markdown("<p style='color: #FFD700; font-weight: bold; margin-bottom: 5px; font-size: 14px;'>Ingresa la capacidad (KVA):</p>", unsafe_allow_html=True)
                        if "ui_cap_ups_custom" not in st.session_state:
                            st.session_state["ui_cap_ups_custom"] = ""
                        cap_custom = st.text_input("cap_oculta", placeholder="Ej. 1250", label_visibility="collapsed", key="ui_cap_ups_custom")
                        cap_custom_ui = cap_custom
                        if cap_custom.strip().isdigit() and int(cap_custom.strip()) > 0:
                            capacidad = f"{int(cap_custom.strip())} KVA"
                        else:
                            capacidad = "10 KVA"
                else:
                    capacidad = cap_seleccionada

                kva_num_ups = int(capacidad.replace(" KVA", ""))
                if kva_num_ups in CAPACIDADES_UPS_LIBRES:
                    es_cap_libre_ups = True

                opc_fam = list(obtener_familias_ups_por_kva(kva_num_ups, es_cap_libre_ups))
                if st.session_state.get("ui_usar_nombre_heredado") and st.session_state.get("ui_familia_ups") == "HF" and "HF" not in opc_fam:
                    opc_fam.append("HF")

                asegurar_opcion_estado("ui_familia_ups", opc_fam, opc_fam[0])
                familia = st.selectbox("Familia UPS:", opc_fam, key="ui_familia_ups")
                opciones_v = TODOS_LOS_VOLTAJES
            elif tipo_equipo == "CFR":
                asegurar_opcion_estado("ui_cap_cfr", CAPACIDADES_CFR, "10 KVA")
                capacidad = st.selectbox("Capacidad CFR:", CAPACIDADES_CFR, key="ui_cap_cfr")
                cap_seleccionada_ui = capacidad
                familia = "Ninguna"
                opciones_v = TODOS_LOS_VOLTAJES
            elif tipo_equipo == "AMCR":
                asegurar_opcion_estado("ui_cap_amcr", CAPACIDADES_AMCR, "10 KVA")
                capacidad = st.selectbox("Capacidad AMCR:", CAPACIDADES_AMCR, key="ui_cap_amcr")
                cap_seleccionada_ui = capacidad
                familia = "Ninguna"
                cap_num = int(capacidad.replace(" KVA", ""))
                opciones_v = voltajes_h if cap_num >= 400 else TODOS_LOS_VOLTAJES
            elif tipo_equipo == "FAA":
                familia = "Ninguna"
                opciones_faa = sorted(list(set(CAPACIDADES_FAA_L + CAPACIDADES_FAA_H)), key=int) + ["Otra"]
                asegurar_opcion_estado("ui_cap_faa", opciones_faa, opciones_faa[0])
                capacidad_seleccionada = st.selectbox("Capacidad FAA (Amp):", opciones_faa, key="ui_cap_faa")
                cap_seleccionada_ui = capacidad_seleccionada

                if capacidad_seleccionada == "Otra":
                    if "ui_cap_faa_custom" not in st.session_state:
                        st.session_state["ui_cap_faa_custom"] = 60.0
                    capacidad = st.number_input("Ingrese la capacidad manual (Amperes):", min_value=1.0, step=1.0, key="ui_cap_faa_custom")
                    cap_custom_ui = str(capacidad)
                    opciones_v = TODOS_LOS_VOLTAJES
                else:
                    capacidad = float(capacidad_seleccionada)
                    if capacidad_seleccionada in CAPACIDADES_FAA_L and capacidad_seleccionada not in CAPACIDADES_FAA_H:
                        opciones_v = voltajes_l
                    elif capacidad_seleccionada in CAPACIDADES_FAA_H and capacidad_seleccionada not in CAPACIDADES_FAA_L:
                        opciones_v = voltajes_h
                    else:
                        opciones_v = TODOS_LOS_VOLTAJES
            else:
                familia = "Ninguna"
                opciones_crfa = sorted(list(set(CAPACIDADES_CRFA_L + CAPACIDADES_CRFA_H)), key=int) + ["Otra"]
                asegurar_opcion_estado("ui_cap_crfa", opciones_crfa, opciones_crfa[0])
                capacidad_seleccionada = st.selectbox("Capacidad CR FA (kVAR):", opciones_crfa, key="ui_cap_crfa")
                cap_seleccionada_ui = capacidad_seleccionada

                if capacidad_seleccionada == "Otra":
                    if "ui_cap_crfa_custom" not in st.session_state:
                        st.session_state["ui_cap_crfa_custom"] = 60.0
                    capacidad = st.number_input("Ingrese la capacidad manual (kVAR):", min_value=1.0, step=1.0, key="ui_cap_crfa_custom")
                    cap_custom_ui = str(capacidad)
                    opciones_v = TODOS_LOS_VOLTAJES
                else:
                    capacidad = float(capacidad_seleccionada)
                    if capacidad_seleccionada in CAPACIDADES_CRFA_L and capacidad_seleccionada not in CAPACIDADES_CRFA_H:
                        opciones_v = voltajes_l
                    elif capacidad_seleccionada in CAPACIDADES_CRFA_H and capacidad_seleccionada not in CAPACIDADES_CRFA_L:
                        opciones_v = voltajes_h
                    else:
                        opciones_v = TODOS_LOS_VOLTAJES

            if tipo_equipo in ["FAA", "CR FA"]:
                asegurar_opcion_estado("ui_voltaje_in", opciones_v, opciones_v[0])
                voltaje_in = st.selectbox("Voltaje de Conexión:", opciones_v, key="ui_voltaje_in")
                voltaje_out = voltaje_in
            elif calc_multivoltaje:
                opciones_multi = [
                    "115/200V, 120/208V, 127/220V", "208D, 220D",
                    "220/380V, 230/400V", "380D, 400D",
                    "254/440V, 266/460V, 277/480V", "440D, 460D, 480D"
                ]
                asegurar_opcion_estado("ui_voltaje_multi", opciones_multi, opciones_multi[0])
                voltaje_seleccionado = st.selectbox("Voltaje Nominal de la Familia:", opciones_multi, key="ui_voltaje_multi")
                voltaje_in = voltaje_seleccionado.split(",")[0].strip()
                voltaje_out = voltaje_in
            else:
                lbl_vin = "Voltaje de Red (Entrada):" if tipo_equipo == "UPS" else "Voltaje de entrada del Equipo:"
                lbl_vout = "Voltaje de Carga (Salida):" if tipo_equipo == "UPS" else "Voltaje de salida del Equipo:"
                asegurar_opcion_estado("ui_voltaje_in", opciones_v, "127/220V" if "127/220V" in opciones_v else opciones_v[0])
                voltaje_in = st.selectbox(lbl_vin, opciones_v, key="ui_voltaje_in")
                asegurar_opcion_estado("ui_voltaje_out", opciones_v, "127/220V" if "127/220V" in opciones_v else opciones_v[0])
                voltaje_out = st.selectbox(lbl_vout, opciones_v, key="ui_voltaje_out")

            if tipo_equipo == "UPS":
                cfg_nativa = resolver_config_nativa_ups(familia, kva_num_ups, voltaje_in, voltaje_out, es_cap_libre_ups)
                if cfg_nativa["activo"]:
                    st.caption(f"🔒 **Chasis UPS nativo:** `{cfg_nativa['v_nativo']}` (Fábrica: {', '.join(cfg_nativa['nativos_disponibles'])})")
                else:
                    st.caption("🔓 **Voltaje nativo:** Opción libre para esta capacidad.")

voltaje_req_in_cliente = voltaje_in
voltaje_req_out_cliente = voltaje_out

with col2:
    with st.container(border=True):
        st.markdown('<div class="tarjeta-base color-bateria">🔋 Baterías y Trafos</div>', unsafe_allow_html=True)

        es_filtro = tipo_equipo in ["FAA", "CR FA", "TA", "AT"]
        bat_def = "Ninguna" if tipo_equipo in ["CFR", "AMCR", "FAA", "CR FA", "TA", "AT"] else "Plomo-ácido"
        bat_disabled = tipo_equipo in ["AMCR", "FAA", "CR FA", "TA", "AT"]
        if bat_disabled:
            st.session_state["ui_bat_tipo"] = "Ninguna"
        asegurar_opcion_estado("ui_bat_tipo", ["Ninguna", "Plomo-ácido", "Litio"], bat_def)
        bat_tipo = st.selectbox("Tipo de Batería:", ["Ninguna", "Plomo-ácido", "Litio"], disabled=bat_disabled, key="ui_bat_tipo")

        asegurar_opcion_estado("ui_bat_ubi", ["Externo", "Interno"], "Externo")
        bat_ubi = st.selectbox("Ubicación Batería:", ["Externo", "Interno"], disabled=bat_disabled, key="ui_bat_ubi")
        st.write("")

        def obtener_idx_trafo(voltaje_str):
            return 1 if "D" in voltaje_str.upper() else 0

        opciones_trafo = ["AT (Autotransformador)", "TA (Transformador de Aislamiento)"]

        if calc_multivoltaje and not es_filtro:
            st.success("Trafos Automáticos Activados")
            trafo_in = True
            trafo_out = True
            idx_multi = obtener_idx_trafo(voltaje_seleccionado)
            tipo_trafo_in = opciones_trafo[idx_multi]
            tipo_trafo_out = opciones_trafo[idx_multi]
            voltaje_red = voltaje_in
            asegurar_opcion_estado("ui_gabinete_trafo", ["Gabinetes Separados", "Un Solo Gabinete"], "Un Solo Gabinete")
            gabinete_trafo = st.radio("Configuración de gabinetes:", ["Gabinetes Separados", "Un Solo Gabinete"], key="ui_gabinete_trafo")
        else:
            # Sincronización automática de transformadores cuando cambia el UPS o los voltajes solicitados
            firma_nativa_ui = (tipo_equipo, familia, str(capacidad), voltaje_req_in_cliente, voltaje_req_out_cliente)
            if st.session_state.get("_prev_firma_nativa_ui") != firma_nativa_ui:
                st.session_state["_prev_firma_nativa_ui"] = firma_nativa_ui
                if cfg_nativa["activo"]:
                    st.session_state["ui_trafo_in"] = cfg_nativa["req_trafo_in"]
                    st.session_state["trafo_in_secreto"] = cfg_nativa["tipo_trafo_in"]
                    st.session_state["ui_trafo_out"] = cfg_nativa["req_trafo_out"]
                    st.session_state["trafo_out_secreto"] = cfg_nativa["tipo_trafo_out"]

            if "ui_trafo_in" not in st.session_state:
                st.session_state["ui_trafo_in"] = False

            bloq_toggle_in = es_filtro or (cfg_nativa["activo"] and cfg_nativa["req_trafo_in"])
            if cfg_nativa["activo"] and cfg_nativa["req_trafo_in"]:
                st.session_state["ui_trafo_in"] = True

            trafo_in = st.toggle("Incluir Transformador de Entrada", disabled=bloq_toggle_in, key="ui_trafo_in")
            if trafo_in and not es_filtro:
                if tipo_equipo == "AMCR":
                    asegurar_opcion_estado("ui_voltaje_red", TODOS_LOS_VOLTAJES, voltaje_in)
                    voltaje_red = st.selectbox("Voltaje de Red (Entrada Trafo):", TODOS_LOS_VOLTAJES, key="ui_voltaje_red")
                    v_ref_in = voltaje_red
                else:
                    voltaje_red = voltaje_req_in_cliente
                    v_ref_in = voltaje_req_in_cliente

                es_delta_ref_in = "D" in v_ref_in.upper()
                idx_in = 1 if es_delta_ref_in else 0
                if st.session_state.get("_prev_v_ref_in") != v_ref_in:
                    st.session_state["_prev_v_ref_in"] = v_ref_in
                    st.session_state["trafo_in_secreto"] = opciones_trafo[idx_in]
                if es_delta_ref_in:
                    st.session_state["trafo_in_secreto"] = "TA (Transformador de Aislamiento)"
                asegurar_opcion_estado("trafo_in_secreto", opciones_trafo, opciones_trafo[idx_in])
                tipo_trafo_in = st.selectbox("Tipo de transformador:", opciones_trafo, disabled=es_delta_ref_in, key="trafo_in_secreto")
            else:
                tipo_trafo_in = "Ninguno"
                voltaje_red = voltaje_req_in_cliente

            if "ui_trafo_out" not in st.session_state:
                st.session_state["ui_trafo_out"] = False
            trafo_out_dis_eq = tipo_equipo in ["AMCR", "FAA", "CR FA", "TA", "AT"]
            bloq_toggle_out = trafo_out_dis_eq or (cfg_nativa["activo"] and cfg_nativa["req_trafo_out"])
            if cfg_nativa["activo"] and cfg_nativa["req_trafo_out"]:
                st.session_state["ui_trafo_out"] = True

            trafo_out = st.toggle("Incluir Transformador de Salida", disabled=bloq_toggle_out, key="ui_trafo_out")
            if trafo_out and not trafo_out_dis_eq:
                es_delta_ref_out = "D" in voltaje_req_out_cliente.upper()
                idx_out = 1 if es_delta_ref_out else 0
                if st.session_state.get("_prev_v_ref_out") != voltaje_req_out_cliente:
                    st.session_state["_prev_v_ref_out"] = voltaje_req_out_cliente
                    st.session_state["trafo_out_secreto"] = opciones_trafo[idx_out]
                if es_delta_ref_out:
                    st.session_state["trafo_out_secreto"] = "TA (Transformador de Aislamiento)"
                asegurar_opcion_estado("trafo_out_secreto", opciones_trafo, opciones_trafo[idx_out])
                tipo_trafo_out = st.selectbox("Tipo de transformador:", opciones_trafo, disabled=es_delta_ref_out, key="trafo_out_secreto")
            else:
                tipo_trafo_out = "Ninguno"

            gabinete_trafo = "Separados"
            if trafo_in and trafo_out and not es_filtro and not trafo_out_dis_eq:
                st.info("⚡ Doble transformador detectado")
                asegurar_opcion_estado("ui_gabinete_trafo", ["Gabinetes Separados", "Un Solo Gabinete"], "Un Solo Gabinete")
                gabinete_trafo = st.radio("Configuración de gabinetes:", ["Gabinetes Separados", "Un Solo Gabinete"], key="ui_gabinete_trafo")

with col3:
    with st.container(border=True):
        st.markdown('<div class="tarjeta-base color-extras">🔄 Topología y Extras</div>', unsafe_allow_html=True)
        paralelo_disabled = (tipo_equipo in ["AMCR", "FAA", "CR FA", "TA", "AT"]) or calc_multivoltaje
        opc_topo = ["Unitario", "Paralelo Redundante", "Paralelo por Capacidad"]
        asegurar_opcion_estado("ui_topologia", opc_topo, "Unitario")
        topologia = st.selectbox("Sistema Paralelo:", opc_topo, disabled=paralelo_disabled, key="ui_topologia")

        voltaje_in_efectivo = voltaje_req_in_cliente
        voltaje_out_efectivo = voltaje_req_out_cliente

        if "Paralelo" in topologia and not paralelo_disabled:
            asegurar_opcion_estado("ui_cantidad_ups", ["2", "3", "4"], "2")
            cantidad_ups = st.selectbox(f"Cantidad {tipo_equipo}:", ["2", "3", "4"], key="ui_cantidad_ups")
            if "ui_gabconx" not in st.session_state:
                st.session_state["ui_gabconx"] = True
            gabconx = st.toggle("GABCONX Entrada", key="ui_gabconx")

            if gabconx and trafo_in:
                opc_cfg_t = ["Capacidad total del sistema", "Individual por UPS"]
                asegurar_opcion_estado("ui_config_trafo_in", opc_cfg_t, opc_cfg_t[0])
                config_trafo_in = st.selectbox("Configuración del Transformador:", opc_cfg_t, key="ui_config_trafo_in")
            else:
                config_trafo_in = "Capacidad total del sistema"

            if cfg_nativa["activo"]:
                v_nat_par = cfg_nativa["v_nativo"]
                voltaje_red = voltaje_req_in_cliente
                voltaje_gabpar = voltaje_req_out_cliente
                voltaje_out_efectivo = v_nat_par

                if gabconx:
                    if trafo_in and config_trafo_in == "Capacidad total del sistema":
                        voltaje_gabconx = v_nat_par
                        voltaje_in_efectivo = v_nat_par
                    else:
                        voltaje_gabconx = voltaje_req_in_cliente
                        voltaje_in_efectivo = v_nat_par
                else:
                    voltaje_gabconx = voltaje_req_in_cliente
                    voltaje_in_efectivo = voltaje_req_in_cliente

                st.caption(f"🔒 **Bus paralelo sincronizado:** Red `{voltaje_req_in_cliente}` ➔ UPS `{v_nat_par}` ➔ GABPAR `{voltaje_req_out_cliente}`")
            else:
                if gabconx:
                    asegurar_opcion_estado("ui_voltaje_gabconx", TODOS_LOS_VOLTAJES, voltaje_req_in_cliente)
                    voltaje_gabconx = st.selectbox("Voltaje GABCONX:", TODOS_LOS_VOLTAJES, key="ui_voltaje_gabconx")
                    voltaje_red = voltaje_gabconx
                else:
                    voltaje_gabconx = voltaje_req_in_cliente
                asegurar_opcion_estado("ui_voltaje_gabpar", TODOS_LOS_VOLTAJES, voltaje_req_out_cliente)
                voltaje_gabpar = st.selectbox("Voltaje GABPAR:", TODOS_LOS_VOLTAJES, key="ui_voltaje_gabpar")
        else:
            cantidad_ups = "1"
            gabconx = False
            voltaje_gabconx = voltaje_req_in_cliente
            voltaje_gabpar = voltaje_req_out_cliente
            config_trafo_in = "Capacidad total del sistema"

        opc_filtros = ["Ninguno", "FAP", "FAPA", "FAA", "CR FA"]
        asegurar_opcion_estado("ui_filtro", opc_filtros, "Ninguno")
        filtro = st.selectbox("Filtro de Armónicos/Reactivos:", opc_filtros, disabled=es_filtro, key="ui_filtro")
        if es_filtro:
            filtro = "Ninguno"

        if filtro in ["FAA", "CR FA"]:
            if filtro == "FAA":
                opciones_faa_acc = sorted(list(set(CAPACIDADES_FAA_L + CAPACIDADES_FAA_H)), key=int) + ["Otra"]
                asegurar_opcion_estado("ui_cap_faa_acc", opciones_faa_acc, opciones_faa_acc[0])
                cap_sel = st.selectbox("Capacidad FAA (Amp):", opciones_faa_acc, key="ui_cap_faa_acc")
                if cap_sel == "Otra":
                    if "ui_cap_faa_acc_custom" not in st.session_state:
                        st.session_state["ui_cap_faa_acc_custom"] = 600
                    cap_filtro_acc = str(st.number_input("Ingrese la capacidad manual (Amperes):", min_value=1, step=1, key="ui_cap_faa_acc_custom"))
                else:
                    cap_filtro_acc = cap_sel
            else:
                opciones_crfa_acc = sorted(list(set(CAPACIDADES_CRFA_L + CAPACIDADES_CRFA_H)), key=int) + ["Otra"]
                asegurar_opcion_estado("ui_cap_crfa_acc", opciones_crfa_acc, opciones_crfa_acc[0])
                cap_sel = st.selectbox("Capacidad CR FA (kVAR):", opciones_crfa_acc, key="ui_cap_crfa_acc")
                if cap_sel == "Otra":
                    if "ui_cap_crfa_acc_custom" not in st.session_state:
                        st.session_state["ui_cap_crfa_acc_custom"] = 500
                    cap_filtro_acc = str(st.number_input("Ingrese la capacidad manual (kVAR):", min_value=1, step=1, key="ui_cap_crfa_acc_custom"))
                else:
                    cap_filtro_acc = cap_sel
        else:
            cap_filtro_acc = "N/A"

        if "ui_bpe" not in st.session_state:
            st.session_state["ui_bpe"] = False
        bpe_dis = ("Paralelo" in topologia and not paralelo_disabled) or es_filtro
        bpe = st.toggle("Incluir Bypass (BPE)", disabled=bpe_dis, key="ui_bpe")

        if "ui_spv" not in st.session_state:
            st.session_state["ui_spv"] = False
        spv_disabled = ("Paralelo" in topologia and not paralelo_disabled and not gabconx) or es_filtro
        spv = st.toggle("Incluir SPV", disabled=spv_disabled, key="ui_spv")

        if spv and not spv_disabled:
            opc_spv = ["50 kA", "100 kA", "200 kA", "400 kA", "530 kA"]
            asegurar_opcion_estado("ui_cap_spv", opc_spv, "100 kA")
            cap_spv = st.selectbox("Capacidad SPV:", opc_spv, key="ui_cap_spv")
        else:
            cap_spv = "N/A"

fecha_hoy_sistema = datetime.now().strftime("%m/%y")

with col4:
    with st.container(border=True):
        st.markdown('<div class="tarjeta-base color-diseno">✍️ Diseño y Revisión</div>', unsafe_allow_html=True)

        if "ui_numero_diagrama" not in st.session_state:
            st.session_state["ui_numero_diagrama"] = "000000"
        numero_diagrama = st.text_input("No. de Diagrama:", max_chars=7, key="ui_numero_diagrama")

        c_r1, c_r2 = st.columns([1, 1.35])
        with c_r1:
            asegurar_opcion_estado("ui_revision_actual", ORDEN_REVISIONES, "0")
            revision_actual = st.selectbox("Revisión:", ORDEN_REVISIONES, key="ui_revision_actual")
        with c_r2:
            if "ui_usar_nombre_heredado" not in st.session_state:
                st.session_state["ui_usar_nombre_heredado"] = False
            st.write("")
            usar_nombre_heredado = st.toggle(
                "🔒 Nombre original",
                key="ui_usar_nombre_heredado",
                help="Mantiene el nombre exacto del archivo antiguo y solo agrega 'REV A/B...' al final.",
            )

        # Si acaba de pasar manualmente de REV 0 a REV A, congelamos los datos originales de REV 0
        prev_rev_ui = st.session_state.get("_prev_rev_ui", "0")
        if prev_rev_ui == "0" and revision_actual != "0":
            _asignar_selector_iniciales("ui_dib_orig_sel", "nuevo_dib_orig", LISTA_DIBUJANTES, st.session_state.get("_ultimo_dib_rev0", "AACR"), "AACR")
            _asignar_selector_iniciales("ui_rev_orig_sel", "nuevo_rev_orig", LISTA_REVISORES, st.session_state.get("_ultimo_rev_rev0", "JAAB"), "JAAB")
            if "ui_fecha_original" not in st.session_state:
                st.session_state["ui_fecha_original"] = st.session_state.get("_ultima_fecha_rev0", fecha_hoy_sistema)
        st.session_state["_prev_rev_ui"] = revision_actual

        if usar_nombre_heredado:
            if "ui_nombre_base_heredado" not in st.session_state:
                st.session_state["ui_nombre_base_heredado"] = ""
            nombre_base_heredado = st.text_input(
                "Nombre base heredado (sin folio ni REV):",
                key="ui_nombre_base_heredado",
            )
        else:
            nombre_base_heredado = st.session_state.get("ui_nombre_base_heredado", "")

        st.divider()

        if revision_actual == "0":
            c_f1, c_f2 = st.columns(2)
            with c_f1:
                asegurar_opcion_estado("ui_dibujo_sel", LISTA_DIBUJANTES, "AACR")
                dibujo_sel = st.selectbox("Dibujó:", LISTA_DIBUJANTES, key="ui_dibujo_sel")
            with c_f2:
                asegurar_opcion_estado("ui_reviso_sel", LISTA_REVISORES, "JAAB")
                reviso_sel = st.selectbox("Revisó:", LISTA_REVISORES, key="ui_reviso_sel")

            dibujo = (st.text_input("Iniciales Dibujó:", key="nuevo_dibujo") if dibujo_sel == "Nuevo..." else dibujo_sel).strip().upper()
            reviso = (st.text_input("Iniciales Revisó:", key="nuevo_reviso") if reviso_sel == "Nuevo..." else reviso_sel).strip().upper()

            dibujo_original = dibujo
            reviso_original = reviso
            fecha_original = fecha_hoy_sistema
            realizo_revision = dibujo
            descripcion_revision = ""

            st.session_state["_ultimo_dib_rev0"] = dibujo
            st.session_state["_ultimo_rev_rev0"] = reviso
            st.session_state["_ultima_fecha_rev0"] = fecha_hoy_sistema
        else:
            st.caption("📌 **Emisión Original (Fija a la izquierda del cajetín):**")
            co1, co2, co3 = st.columns([1.05, 1.05, 0.9])
            with co1:
                asegurar_opcion_estado("ui_dib_orig_sel", LISTA_DIBUJANTES, "AACR")
                dib_orig_sel = st.selectbox("Dibujó (Orig.):", LISTA_DIBUJANTES, key="ui_dib_orig_sel")
            with co2:
                asegurar_opcion_estado("ui_rev_orig_sel", LISTA_REVISORES, "JAAB")
                rev_orig_sel = st.selectbox("Revisó (Orig.):", LISTA_REVISORES, key="ui_rev_orig_sel")
            with co3:
                if "ui_fecha_original" not in st.session_state:
                    st.session_state["ui_fecha_original"] = fecha_hoy_sistema
                fecha_original = st.text_input("Fecha Orig.:", max_chars=8, key="ui_fecha_original").strip().upper() or fecha_hoy_sistema

            dibujo_original = (st.text_input("Iniciales Dibujó Orig.:", key="nuevo_dib_orig") if dib_orig_sel == "Nuevo..." else dib_orig_sel).strip().upper()
            reviso_original = (st.text_input("Iniciales Revisó Orig.:", key="nuevo_rev_orig") if rev_orig_sel == "Nuevo..." else rev_orig_sel).strip().upper()

            st.caption(f"✏️ **Revisión Actual — REV {revision_actual} (Derecha del cajetín):**")
            cr_a, cr_f = st.columns([1.4, 1.0])
            with cr_a:
                asegurar_opcion_estado("ui_autor_rev_sel", LISTA_DIBUJANTES, "AACR")
                aut_rev_sel = st.selectbox(f"Realizó REV {revision_actual}:", LISTA_DIBUJANTES, key="ui_autor_rev_sel")
            with cr_f:
                st.text_input("Fecha nueva (Hoy):", value=fecha_hoy_sistema, disabled=True)

            realizo_revision = (st.text_input(f"Iniciales REV {revision_actual}:", key="nuevo_autor_rev") if aut_rev_sel == "Nuevo..." else aut_rev_sel).strip().upper()
            dibujo = realizo_revision
            reviso = reviso_original

            if "ui_desc_revision" not in st.session_state:
                st.session_state["ui_desc_revision"] = ""
            descripcion_revision = st.text_input(
                "Motivo interno (solo se guarda en .json):",
                placeholder="Opcional: nota interna del cambio",
                key="ui_desc_revision",
            )

        hist_guardado = st.session_state.get("historial_revisiones", [])
        with st.expander(f"📜 Historial de Revisiones ({len(hist_guardado)})", expanded=False):
            lbl_btn_sig = (
                "⏭️ Congelar emisión original y crear REV A"
                if revision_actual == "0"
                else f"⏭️ Archivar REV {revision_actual} y subir a REV {calcular_siguiente_revision(revision_actual)}"
            )
            st.button(lbl_btn_sig, on_click=cb_avanzar_siguiente_revision, type="secondary", use_container_width=True)

            if hist_guardado:
                for item_h in sorted(hist_guardado, key=lambda x: str(x.get("rev", ""))):
                    st.caption(f"Fila **{item_h.get('rev', '')}** ➔ Autor: **{item_h.get('autor', '')}** | Fecha: `{item_h.get('fecha', '')}`")
                if st.button("🗑️ Quitar última revisión archivada", type="secondary", use_container_width=True):
                    st.session_state["historial_revisiones"].pop()
                    st.rerun()
            else:
                st.caption("Las revisiones se apilan de abajo hacia arriba (B encima de A) y solo se circula la letra activa.")

datos_base = {
    "Tipo Equipo": tipo_equipo,
    "Capacidad": capacidad,
    "Capacidad UI": cap_seleccionada_ui,
    "Capacidad Custom UI": cap_custom_ui,
    "Familia": familia if familia not in ["Ninguna", "HF"] else "",
    "Familia UI": familia,
    "Voltaje Nativo UPS": cfg_nativa.get("v_nativo") or "",
    "Voltaje Req In UI": voltaje_req_in_cliente,
    "Voltaje Req Out UI": voltaje_req_out_cliente,
    "Conexion In": conn_in if tipo_equipo in ["TA", "AT"] else "Estrella",
    "Conexion Out": conn_out if tipo_equipo in ["TA", "AT"] else "Estrella",
    "Voltaje Multi UI": voltaje_seleccionado if calc_multivoltaje else "",
    "Voltaje Red": voltaje_red,
    "Voltaje In": voltaje_in_efectivo,
    "Voltaje Out": voltaje_out_efectivo,
    "Trafo Entrada": tipo_trafo_in,
    "Trafo Salida": tipo_trafo_out,
    "Gabinete Doble Trafo": gabinete_trafo,
    "Topología": "Unitario" if (tipo_equipo == "AMCR" or paralelo_disabled) else topologia,
    "Cantidad UPS": cantidad_ups,
    "GABCONX": "Sí" if gabconx else "No",
    "Modo Calculo": modo_calculo,
    "Voltaje GABCONX": voltaje_gabconx,
    "Voltaje GABPAR": voltaje_gabpar,
    "Bypass Externo": "Sí" if bpe and not bpe_dis else "No",
    "Tipo Batería": bat_tipo,
    "Ubicación Batería": bat_ubi,
    "Config Trafo In": config_trafo_in,
    "SPV": "Sí" if (spv and not spv_disabled) else "No",
    "Capacidad SPV": cap_spv,
    "Filtro": filtro,
    "Capacidad Filtro Acc": cap_filtro_acc,
    "Multivoltaje": calc_multivoltaje,
    "Dibujó": dibujo,
    "Revisó": reviso,
    "Dibujó Original": dibujo_original,
    "Revisó Original": reviso_original,
    "Fecha Original": fecha_original,
    "Realizó Revisión": realizo_revision,
    "Fecha Revisión": fecha_hoy_sistema,
    "Numero Diagrama": numero_diagrama,
    "Revision Actual": revision_actual,
    "Descripcion Revision": descripcion_revision,
    "Usar Nombre Heredado": usar_nombre_heredado,
    "Nombre Base Heredado": nombre_base_heredado,
    "Historial Revisiones": list(st.session_state.get("historial_revisiones", [])),
}

firma_electrica_actual = (
    datos_base["Tipo Equipo"], str(datos_base["Capacidad"]), datos_base["Voltaje In"],
    datos_base["Voltaje Out"], datos_base["Voltaje Red"], datos_base["Topología"],
    str(datos_base["Cantidad UPS"]), datos_base["GABCONX"],
    datos_base["Voltaje GABCONX"], datos_base["Voltaje GABPAR"],
)
if st.session_state.pop("_hidratar_firma_ajustes", False):
    st.session_state["_firma_elec_ajustes"] = firma_electrica_actual
elif st.session_state.get("_firma_elec_ajustes") != firma_electrica_actual:
    st.session_state["ajustes_manuales_cargados"] = {}

voltaje_sel_multi = voltaje_seleccionado if calc_multivoltaje else ""


# ==========================================================
#   ⚡ PANEL AISLADO (@st.fragment): TABLA + PREVIEW + CACHÉ
# ==========================================================
@fragmento_ui
def renderizar_panel_inferior(datos_iniciales: dict, taps_multivoltaje_str: str):
    datos = dict(datos_iniciales)
    ajustes_json = st.session_state.get("ajustes_manuales_cargados", {})

    t_equipo = datos["Tipo Equipo"]
    cap_actual = datos["Capacidad"]
    fam_actual = datos["Familia"]
    v_red = datos["Voltaje Red"]
    v_in = datos["Voltaje In"]
    v_out = datos["Voltaje Out"]
    t_trafo_in = datos["Trafo Entrada"]
    t_trafo_out = datos["Trafo Salida"]
    lleva_trafo_in = t_trafo_in != "Ninguno"
    lleva_trafo_out = t_trafo_out != "Ninguno"
    topo_actual = datos["Topología"]
    cant_ups = datos["Cantidad UPS"]
    usa_gabconx = datos["GABCONX"] == "Sí"
    v_gabconx = datos["Voltaje GABCONX"]
    v_gabpar = datos["Voltaje GABPAR"]
    cfg_trafo_in = datos["Config Trafo In"]
    filtro_actual = datos["Filtro"]
    modo_calc = datos["Modo Calculo"]
    es_multi = datos["Multivoltaje"]
    es_75_single = modo_calc == "Estándar 75°C (Un solo voltaje)"

    kva_u_front = float(str(cap_actual).replace(" KVA", ""))
    num_ups_front = int(cant_ups)
    kva_tot_front = kva_u_front * num_ups_front if "Paralelo por Capacidad" in topo_actual else kva_u_front

    def buscar_indice(tabla, calibre):
        try:
            return next(i for i, v in enumerate(tabla) if v[0] == calibre)
        except StopIteration:
            return 0

    def extraer_ampacidad(texto):
        try:
            return int(texto.split("Soporta ")[1].replace("A)", ""))
        except Exception:
            return 0

    hay_riesgo_global = False

    def renderizar_tabla_ui(tipo_inst, prefix_key):
        nonlocal hay_riesgo_global

        sufijo_trafo_in = "" if es_multi else (f" + Trafo {t_trafo_in.split(' ')[0]}" if lleva_trafo_in else "")
        sufijo_trafo_out = "" if es_multi else (f" + Trafo {t_trafo_out.split(' ')[0]}" if lleva_trafo_out else "")
        sufijo_filtro = f" + Filtro {filtro_actual}" if filtro_actual != "Ninguno" else ""

        lista_taps = [v.strip() for v in taps_multivoltaje_str.split(",")] if (es_multi and taps_multivoltaje_str) else ["Unico"]

        for i_tap, tap_val in enumerate(lista_taps):
            filas_resumen = []
            v_in_base = tap_val if es_multi else v_in
            v_out_base = tap_val if es_multi else v_out
            v_red_base = tap_val if es_multi else v_red
            v_gabconx_base = tap_val if es_multi else (v_gabconx if usa_gabconx else v_in)
            v_gabpar_base = tap_val if es_multi else v_gabpar

            suf_llave = f"_{i_tap}"

            if t_equipo == "FAA":
                eng_f = calcular_ingenieria_filtros(cap_actual, v_in_base, t_equipo, tipo_inst)
                filas_resumen.append({
                    "tipo": "in_faa", "titulo": f"🟢 Conexión de {t_equipo} (Fases)",
                    "eng": eng_f, "corriente_str": f"{eng_f['corriente_fase']} A",
                    "lbl_corriente": "Corriente de Fases (+25%)", "lbl_fase": "Calibre Fases:",
                    "val_fase": eng_f["calibre_fase"], "val_hf": eng_f["hilos_fase"],
                    "pr": "PR_FILTRO", "cf": "CF_FILTRO", "ct": "CT_FILTRO", "hf": "HF_FILTRO", "ht": "HT_FILTRO",
                    "lleva_breaker": True, "mostrar_tierra": True, "idx_tap": i_tap, "suf_llave": suf_llave
                })
                filas_resumen.append({
                    "tipo": "in_faa_n", "titulo": f"⚪ Conexión de {t_equipo} (Neutro)",
                    "eng": eng_f, "corriente_str": f"{eng_f['corriente_neutro']} A",
                    "lbl_corriente": "Corriente de Neutro", "lbl_fase": "Calibre Neutro:",
                    "val_fase": eng_f["calibre_neutro"], "val_hf": eng_f["hilos_neutro"],
                    "pr": "PR_FILTRO_N", "cf": "CN_FILTRO", "ct": "CT_FILTRO_N", "hf": "HN_FILTRO", "ht": "HT_FILTRO_N",
                    "lleva_breaker": False, "mostrar_tierra": False, "es_neutro": True, "idx_tap": i_tap, "suf_llave": suf_llave
                })
            elif t_equipo == "CR FA":
                eng_f = calcular_ingenieria_filtros(cap_actual, v_in_base, t_equipo, tipo_inst)
                filas_resumen.append({
                    "tipo": "in_crfa", "titulo": f"🟢 Conexión de {t_equipo}",
                    "eng": eng_f, "corriente_str": f"{eng_f['corriente_fase']} A",
                    "lbl_corriente": "Corriente (+25%)", "lbl_fase": "Calibre Fase/Neutro:",
                    "val_fase": eng_f["calibre_fase"], "val_hf": eng_f["hilos_fase"],
                    "pr": "PR_FILTRO", "cf": "CF_FILTRO", "ct": "CT_FILTRO", "hf": "HF_FILTRO", "ht": "HT_FILTRO",
                    "lleva_breaker": True, "mostrar_tierra": True, "idx_tap": i_tap, "suf_llave": suf_llave
                })
            elif t_equipo in ["TA", "AT"]:
                cap_num = int(str(cap_actual).replace(" KVA", ""))
                modelo_trafo_ui = f"{t_equipo}-30{cap_num:03d}"

                eng_in = calcular_ingenieria_trafo_puro(cap_num, v_in_base, tipo_inst)
                filas_resumen.append({
                    "tipo": "in", "titulo": f"🟢 Entrada a {modelo_trafo_ui}",
                    "eng": eng_in, "pr": "PR_TRAFO_IN", "cf": "CF_TRAFO_IN", "ct": "CT_TRAFO_IN", "hf": "HF_TRAFO_IN", "ht": "HT_TRAFO_IN",
                    "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                })

                eng_out = calcular_ingenieria_trafo_puro(cap_num, v_out_base, tipo_inst)
                filas_resumen.append({
                    "tipo": "out", "titulo": f"🟠 Salida de {modelo_trafo_ui}",
                    "eng": eng_out, "pr": "PR_TRAFO_OUT", "cf": "CF_TRAFO_OUT", "ct": "CT_TRAFO_OUT", "hf": "HF_TRAFO_OUT", "ht": "HT_TRAFO_OUT",
                    "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                })
            elif t_equipo == "AMCR":
                modelo_amcr_ui = f"AMCR 23{int(kva_u_front):02d}"
                if lleva_trafo_in:
                    filas_resumen.append({
                        "tipo": "in", "titulo": f"🟢 Entrada a Transformador ({t_trafo_in.split(' ')[0]})",
                        "eng": calcular_ingenieria_pura(kva_u_front, v_red_base, False, t_equipo, tipo_inst),
                        "pr": "PR_TRAFO_IN", "cf": "CF_TRAFO_IN", "ct": "CT_TRAFO_IN", "hf": "HF_TRAFO_IN", "ht": "HT_TRAFO_IN",
                        "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                    })
                    filas_resumen.append({
                        "tipo": "in", "titulo": f"🟢 Entrada del {modelo_amcr_ui} (Desde Trafo)",
                        "eng": calcular_ingenieria_pura(kva_u_front, v_in_base, False, t_equipo, tipo_inst),
                        "pr": "PR_AMCR_IN", "cf": "CF_AMCR_IN", "ct": "CT_AMCR_IN", "hf": "HF_AMCR_IN", "ht": "HT_AMCR_IN",
                        "lleva_breaker": False, "idx_tap": i_tap, "suf_llave": suf_llave
                    })
                else:
                    filas_resumen.append({
                        "tipo": "in", "titulo": f"🟢 Entrada del {modelo_amcr_ui}",
                        "eng": calcular_ingenieria_pura(kva_u_front, v_in_base, False, t_equipo, tipo_inst),
                        "pr": "PR_AMCR_IN", "cf": "CF_AMCR_IN", "ct": "CT_AMCR_IN", "hf": "HF_AMCR_IN", "ht": "HT_AMCR_IN",
                        "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                    })

                filas_resumen.append({
                    "tipo": "out", "titulo": f"🟠 Salida del {modelo_amcr_ui}",
                    "eng": calcular_ingenieria_pura(kva_u_front, v_out_base, False, t_equipo, tipo_inst),
                    "pr": "PR_AMCR_OUT", "cf": "CF_AMCR_OUT", "ct": "CT_AMCR_OUT", "hf": "HF_AMCR_OUT", "ht": "HT_AMCR_OUT",
                    "lleva_breaker": filtro_actual == "Ninguno", "idx_tap": i_tap, "suf_llave": suf_llave
                })
            else:
                if t_equipo == "CFR":
                    modelo_ui = f"CFR-IND 13{int(kva_u_front):02d}"
                else:
                    familia_str = f" {fam_actual}" if fam_actual else ""
                    modelo_ui = f"UPS-IND-HF-13{int(kva_u_front):02d}{familia_str}"

                if "Paralelo" in topo_actual and usa_gabconx:
                    es_trafo_global = lleva_trafo_in and cfg_trafo_in == "Capacidad total del sistema"
                    es_trafo_indiv = lleva_trafo_in and cfg_trafo_in == "Individual por UPS"

                    if es_trafo_global:
                        filas_resumen.append({
                            "tipo": "in", "titulo": f"🟢 Entrada de Transformador Global (AT/TA) [{v_red_base}]",
                            "eng": calcular_ingenieria_pura(kva_tot_front, v_red_base, True, t_equipo, tipo_inst),
                            "pr": "PR_TRAFO_IN", "cf": "CF_TRAFO_IN", "ct": "CT_TRAFO_IN", "hf": "HF_TRAFO_IN", "ht": "HT_TRAFO_IN",
                            "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                        })
                    else:
                        filas_resumen.append({
                            "tipo": "in", "titulo": f"🟢 Entrada de Red Principal (GABCONX) [{v_gabconx_base}]",
                            "eng": calcular_ingenieria_pura(kva_tot_front, v_gabconx_base, True, t_equipo, tipo_inst),
                            "pr": "PR_GABCONX_IN", "cf": "CF_GABCONX_IN", "ct": "CT_GABCONX_IN", "hf": "HF_GABCONX_IN", "ht": "HT_GABCONX_IN",
                            "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                        })

                    if es_trafo_indiv:
                        filas_resumen.append({
                            "tipo": "in", "titulo": f"🟢 Entrada de Transformador Individual (AT/TA) [{v_gabconx_base}]",
                            "eng": calcular_ingenieria_pura(kva_u_front, v_gabconx_base, False, t_equipo, tipo_inst),
                            "pr": "PR_TRAFO_IN", "cf": "CF_TRAFO_IN", "ct": "CT_TRAFO_IN", "hf": "HF_TRAFO_IN", "ht": "HT_TRAFO_IN",
                            "lleva_breaker": False, "idx_tap": i_tap, "suf_llave": suf_llave
                        })

                sufijo_trafo_ups_in = sufijo_trafo_in if not ("Paralelo" in topo_actual and usa_gabconx) else ""
                lleva_brk_in = not ("Paralelo" in topo_actual and usa_gabconx)
                filas_resumen.append({
                    "tipo": "in", "titulo": f"🟢 Entrada de {modelo_ui}{sufijo_trafo_ups_in} [{v_in_base}]",
                    "eng": calcular_ingenieria_pura(kva_u_front, v_in_base, lleva_brk_in, t_equipo, tipo_inst),
                    "pr": "PR_UPS_IN", "cf": "CF_UPS_IN", "ct": "CT_UPS_IN", "hf": "HF_UPS_IN", "ht": "HT_UPS_IN",
                    "lleva_breaker": lleva_brk_in, "idx_tap": i_tap, "suf_llave": suf_llave
                })

                sufijo_extras_ups_out = sufijo_trafo_out + sufijo_filtro if "Paralelo" not in topo_actual else ""
                lleva_brk_out = not ("Paralelo" in topo_actual or filtro_actual != "Ninguno")
                filas_resumen.append({
                    "tipo": "out", "titulo": f"🟠 Salida de {modelo_ui}{sufijo_extras_ups_out} [{v_out_base}]",
                    "eng": calcular_ingenieria_pura(kva_u_front, v_out_base, False, t_equipo, tipo_inst),
                    "pr": "PR_UPS_OUT", "cf": "CF_UPS_OUT", "ct": "CT_UPS_OUT", "hf": "HF_UPS_OUT", "ht": "HT_UPS_OUT",
                    "lleva_breaker": lleva_brk_out, "idx_tap": i_tap, "suf_llave": suf_llave
                })

                if "Paralelo" in topo_actual:
                    filas_resumen.append({
                        "tipo": "out", "titulo": f"🟠 Salida de Gabinete Paralelo (Carga){sufijo_trafo_out}{sufijo_filtro} [{v_gabpar_base}]",
                        "eng": calcular_ingenieria_pura(kva_tot_front, v_gabpar_base, False, t_equipo, tipo_inst),
                        "pr": "PR_GABPAR_OUT", "cf": "CF_GABPAR_OUT", "ct": "CT_GABPAR_OUT", "hf": "HF_GABPAR_OUT", "ht": "HT_GABPAR_OUT",
                        "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                    })

            firma_estado = f"{prefix_key}_{t_equipo}_{cap_actual}_{v_red}_{v_in}_{v_out}_{topo_actual}_{cant_ups}_{usa_gabconx}_{filtro_actual}_{lleva_trafo_in}_{lleva_trafo_out}_{v_gabconx}_{v_gabpar}_tap{i_tap}"
            tabla_fase_actual = TABLA_FASE_CHAROLA_75 if tipo_inst == "Charola" else (TABLA_FASE_LIBRE_75 if tipo_inst == "Libre" else TABLA_FASE_NEUTRO)
            opciones_fase_limpias = [f"{calibre} (Soporta {amp}A)" for calibre, amp in tabla_fase_actual]
            opciones_tierra_limpias = [f"{calibre} (Soporta {amp}A)" for calibre, amp in TABLA_TIERRA]

            titulo_acordeon = f"⚡ Tensión: {tap_val}" if es_multi else "⚡ Ajustes de Calibres y Breakers"

            with st.expander(titulo_acordeon, expanded=(i_tap == 0)):
                for f in filas_resumen:
                    st.markdown(f"**{f['titulo']}**")
                    c1, c2, c3_h, c3_c, c4_h, c4_c, c5 = st.columns([1.1, 1.1, 0.8, 1.8, 0.8, 1.8, 1])

                    lbl_corr = f.get("lbl_corriente", "Corriente entrada (25%)" if f["tipo"] == "in" and t_equipo == "UPS" else ("Corriente de entrada" if f["tipo"] == "in" else "Corriente de salida"))
                    corriente_val = f.get("corriente_str", f"{f['eng']['corriente']} A")
                    lleva_breaker = f.get("lleva_breaker", True)

                    with c1:
                        st.markdown(f"<div style='margin-bottom:5px;'><div style='font-size:14px; color:#a0aab2;'>{lbl_corr}</div><div style='font-size:24px; font-weight:bold; color:white;'>{corriente_val}</div></div>", unsafe_allow_html=True)

                    with c2:
                        if lleva_breaker:
                            st.markdown(f"<div style='margin-bottom:5px;'><div style='font-size:14px; color:#a0aab2;'>Protección</div><div style='font-size:24px; font-weight:900; color:#FFD700;'>{f['eng']['proteccion']} A</div></div>", unsafe_allow_html=True)
                        else:
                            st.markdown("<div style='margin-bottom:5px;'><div style='font-size:14px; color:#a0aab2;'>Protección</div><div style='font-size:24px; font-weight:900; color:#777;'>N/A</div></div>", unsafe_allow_html=True)

                    idx_tap_actual = f.get("idx_tap", 0)
                    lbl_fase = f.get("lbl_fase", "Calibre Fase/Neutro:")

                    # Respetamos ajustes manuales si provienen de un proyecto .json cargado
                    val_fase_eng = ajustes_json.get(
                        f"{f['cf']}_{tipo_inst}_{idx_tap_actual}",
                        ajustes_json.get(f["cf"], f.get("val_fase", f["eng"]["calibre_fase"])),
                    )
                    val_hf_eng = int(ajustes_json.get(
                        f"{f['hf']}_{tipo_inst}_{idx_tap_actual}",
                        ajustes_json.get(f["hf"], f.get("val_hf", f["eng"]["hilos_fase"])),
                    ))
                    val_tierra_eng = ajustes_json.get(
                        f"{f['ct']}_{tipo_inst}_{idx_tap_actual}",
                        ajustes_json.get(f["ct"], f["eng"]["tierra"]),
                    )
                    val_ht_eng = int(ajustes_json.get(
                        f"{f['ht']}_{tipo_inst}_{idx_tap_actual}",
                        ajustes_json.get(f["ht"], f["eng"]["hilos_tierra"]),
                    ))

                    idx_f = buscar_indice(tabla_fase_actual, val_fase_eng)
                    idx_t = buscar_indice(TABLA_TIERRA, val_tierra_eng)
                    mostrar_tierra = f.get("mostrar_tierra", True)

                    suf = f.get("suf_llave", "_0")
                    key_hf = f"hf_{f['cf']}_{firma_estado}{suf}"
                    key_cf = f"cf_{f['cf']}_{firma_estado}{suf}"
                    key_ht = f"ht_{f['ct']}_{firma_estado}{suf}"
                    key_ct = f"ct_{f['ct']}_{firma_estado}{suf}"

                    with c3_h:
                        sel_hf = st.number_input("Hilos:", min_value=1, max_value=99, value=max(1, val_hf_eng), key=key_hf)
                    with c3_c:
                        sel_f = st.selectbox(lbl_fase, options=opciones_fase_limpias, index=idx_f, key=key_cf)
                        amp_f_base = extraer_ampacidad(sel_f)
                        capacidad_total_f = amp_f_base * sel_hf
                        st.markdown(f"<div style='font-size:13px; color:#a0aab2; margin-top:-10px; text-align:right;'>⚡ Capacidad total: <b><span style='color:white;'>{capacidad_total_f} A</span></b></div>", unsafe_allow_html=True)

                    with c4_h:
                        if mostrar_tierra:
                            sel_ht = st.number_input("Hilos T:", min_value=1, max_value=99, value=max(1, val_ht_eng), key=key_ht)
                        else:
                            sel_ht = 0
                    with c4_c:
                        if mostrar_tierra:
                            sel_t = st.selectbox("Calibre Tierra:", options=opciones_tierra_limpias, index=idx_t, key=key_ct)
                            amp_t_base = extraer_ampacidad(sel_t)
                            capacidad_total_t = amp_t_base * sel_ht
                            st.markdown(f"<div style='font-size:13px; color:#a0aab2; margin-top:-10px; text-align:right;'>⚡ Capacidad total: <b><span style='color:white;'>{capacidad_total_t} A</span></b></div>", unsafe_allow_html=True)
                        else:
                            sel_t = "N/A"

                    proteccion_req = f["eng"]["proteccion"] * 2 if f.get("es_neutro") else f["eng"]["proteccion"]
                    cumple_f = capacidad_total_f > proteccion_req
                    cumple_t = (capacidad_total_t > f["eng"]["proteccion"]) if mostrar_tierra else True

                    if cumple_f and cumple_t:
                        v_icon, v_color, v_text = "✅", "#38ef7d", "Seguro"
                    else:
                        v_icon, v_color, v_text = "❌", "#ff4b2b", "Riesgo"
                        hay_riesgo_global = True

                    with c5:
                        st.markdown(f"""
                        <div style='text-align:center; margin-top:24px; background-color:rgba(255,255,255,0.05); padding:6px; border-radius:8px;'>
                            <div style='font-size:18px; line-height:1;'>{v_icon}</div>
                            <div style='font-size:12px; font-weight:bold; color:{v_color}; margin-top:4px;'>{v_text}</div>
                        </div>""", unsafe_allow_html=True)

                    val_pr = f["eng"]["proteccion"] if lleva_breaker else 0
                    val_cf = sel_f.split(" (")[0]
                    val_ct = sel_t.split(" (")[0] if sel_t != "N/A" else "N/A"

                    datos[f"{f['pr']}_{tipo_inst}_{idx_tap_actual}"] = val_pr
                    datos[f"{f['cf']}_{tipo_inst}_{idx_tap_actual}"] = val_cf
                    datos[f"{f['ct']}_{tipo_inst}_{idx_tap_actual}"] = val_ct
                    datos[f"{f['hf']}_{tipo_inst}_{idx_tap_actual}"] = sel_hf
                    datos[f"{f['ht']}_{tipo_inst}_{idx_tap_actual}"] = sel_ht

                    if t_equipo == "CR FA":
                        datos[f"CN_FILTRO_{tipo_inst}_{idx_tap_actual}"] = val_cf
                        datos[f"HN_FILTRO_{tipo_inst}_{idx_tap_actual}"] = sel_hf

                    if (prefix_key == "charola" or tipo_inst == "Defecto") and idx_tap_actual == 0:
                        datos[f["pr"]] = val_pr
                        datos[f["cf"]] = val_cf
                        datos[f["ct"]] = val_ct
                        datos[f["hf"]] = sel_hf
                        datos[f["ht"]] = sel_ht
                        if t_equipo == "CR FA":
                            datos["CN_FILTRO"] = val_cf
                            datos["HN_FILTRO"] = sel_hf
                    st.write("")

    with st.container(border=True):
        st.markdown("### 📊 Resumen de Información (Ajustes de Calibres y Breakers)")
        if es_multi or es_75_single:
            tab_charola, tab_libre = st.tabs(["📌 75°C Ducto", "📌 75°C Aire Libre"])
            with tab_charola:
                renderizar_tabla_ui("Charola", "charola")
            with tab_libre:
                renderizar_tabla_ui("Libre", "libre")
        else:
            renderizar_tabla_ui("Defecto", "defecto")

    # Sincronizamos el historial efectivo antes de mostrar nombre y calcular firma
    fecha_hoy_ui = datetime.now().strftime("%m/%y")
    datos["Historial Revisiones"] = obtener_historial_efectivo(datos, fecha_hoy_ui)

    st.markdown("### 📄 Nombre Final del Archivo")
    titulo_oficial_ui = obtener_titulo_oficial(datos)
    nombre_entrega_ui = construir_nombre_entrega(
        datos.get("Numero Diagrama", "000000"),
        titulo_oficial_ui,
        datos.get("Revision Actual", "0"),
    )
    st.code(nombre_entrega_ui, language="plaintext")

    # ==========================================================
    #   VERIFICACIÓN DE FIRMA EN CACHÉ (0 RETRABAJO)
    # ==========================================================
    firma_actual = construir_firma_plano(datos)
    cache = st.session_state.setdefault(
        "plano_cache",
        {
            "firma": None,
            "doc": None,
            "dxf_data": None,
            "file_name": None,
            "preview_imgs_bytes": None,
            "pdf_bytes": None,
            "zip_bytes": None,
            "json_bytes": None,
        },
    )

    if cache["firma"] is not None and cache["firma"] != firma_actual:
        cache.update(
            {
                "firma": None,
                "doc": None,
                "dxf_data": None,
                "file_name": None,
                "preview_imgs_bytes": None,
                "pdf_bytes": None,
                "zip_bytes": None,
                "json_bytes": None,
            }
        )
        st.session_state["aviso_cambio_cfg"] = True

    # --- ENCABEZADO Y BOTÓN DE VISTA PREVIA BAJO DEMANDA ---
    col_titulo, col_boton, _ = st.columns([1.8, 2, 4])
    with col_titulo:
        st.markdown("<h3 id='titulo-vista-previa' style='margin: 0; padding: 0; line-height: 38px;'>Vista Previa del Plano</h3>", unsafe_allow_html=True)
    with col_boton:
        actualizar = st.button("Actualizar previsualización", type="secondary")

    if actualizar:
        with st.spinner("Generando vista previa y preparando archivos (DXF / PDF / JSON)..."):
            try:
                cache = asegurar_formatos_cache(datos, pedir_preview=True, pedir_pdf=True)
                st.session_state["aviso_cambio_cfg"] = False
            except Exception as e:
                st.warning(f"No se pudo cargar la vista previa: {e}")

    if cache["firma"] == firma_actual and cache["preview_imgs_bytes"]:
        imgs_actuales = cache["preview_imgs_bytes"]
        if len(imgs_actuales) == 1:
            _, c_img, _ = st.columns([1, 2, 1])
            with c_img:
                st.image(imgs_actuales[0], use_container_width=True)
        elif len(imgs_actuales) >= 2:
            _, col_h1, _, col_h2, _ = st.columns([0.2, 4, 0.2, 4, 0.2])
            with col_h1:
                st.markdown("<div style='text-align: center; color: #a0aab2; margin-bottom: 10px;'><b>--- HOJA 1 ---</b></div>", unsafe_allow_html=True)
                st.image(imgs_actuales[0], use_container_width=True)
            with col_h2:
                st.markdown("<div style='text-align: center; color: #a0aab2; margin-bottom: 10px;'><b>--- HOJA 2 ---</b></div>", unsafe_allow_html=True)
                st.image(imgs_actuales[1], use_container_width=True)
    elif st.session_state.get("aviso_cambio_cfg"):
        st.info("🔄 Parámetros modificados. Presiona **Actualizar previsualización** o genera el plano cuando termines tus ajustes.")

    # --- VALIDACIÓN DE SEGURIDAD Y GENERACIÓN DIFERIDA ---
    if hay_riesgo_global:
        st.error("⚠️ **ALERTA DE SEGURIDAD:** Uno o más calibres seleccionados tienen marca de **Riesgo** (la capacidad del cable es menor o igual a la protección del Breaker).")
        autorizar_riesgo = st.checkbox("Soy consciente del riesgo y autorizo la generación del plano bajo mi propia responsabilidad.")
    else:
        autorizar_riesgo = True

    col_btn, col_descargas, _ = st.columns(3)
    bloquear_gen = hay_riesgo_global and not autorizar_riesgo
    lbl_completo = "GENERAR CON RIESGO (DXF + PDF)" if (hay_riesgo_global and autorizar_riesgo) else "GENERAR PLANO CAD (DXF + PDF)"
    lbl_solo_dxf = "⚡ PREPARAR SOLO DXF (CON RIESGO)" if (hay_riesgo_global and autorizar_riesgo) else "⚡ PREPARAR SOLO DXF (INSTANTÁNEO)"

    with col_btn:
        generar_completo = st.button(lbl_completo, type="primary", use_container_width=True, disabled=bloquear_gen)
        generar_solo_dxf = st.button(lbl_solo_dxf, type="secondary", use_container_width=True, disabled=bloquear_gen)

    error_pdf_msg = None
    if generar_solo_dxf:
        try:
            cache = asegurar_formatos_cache(datos, pedir_preview=False, pedir_pdf=False)
            st.session_state["aviso_cambio_cfg"] = False
        except Exception as e:
            st.error(f"Ocurrió un error al ensamblar el DXF. Detalle: {e}")

    if generar_completo:
        with st.spinner("Preparando paquete CAD, PDF y proyecto JSON..."):
            try:
                cache = asegurar_formatos_cache(datos, pedir_preview=False, pedir_pdf=False)
                st.session_state["aviso_cambio_cfg"] = False
                try:
                    cache = asegurar_formatos_cache(datos, pedir_preview=False, pedir_pdf=True)
                except Exception as e_pdf:
                    error_pdf_msg = str(e_pdf)
            except Exception as e:
                st.error(f"Ocurrió un error al generar el plano. Detalle: {e}")

    # --- DESCARGAS PERSISTENTES DESDE CACHÉ + RESPALDO JSON SIEMPRE DISPONIBLE ---
    json_actual_bytes = cache.get("json_bytes") if (cache["firma"] == firma_actual and cache.get("json_bytes")) else construir_proyecto_json_bytes(datos)

    with col_descargas:
        if cache["firma"] == firma_actual and cache["dxf_data"] is not None and autorizar_riesgo:
            nombre_archivo = cache["file_name"]
            nombre_pdf = nombre_archivo.replace(".dxf", ".pdf")
            nombre_json = nombre_archivo.replace(".dxf", ".json")
            nombre_zip = nombre_archivo.replace(".dxf", ".zip")

            if error_pdf_msg:
                st.warning(f"El DXF se generó, pero el PDF falló: {error_pdf_msg}")

            st.download_button(
                label="⬇️ Descargar plano (DXF)",
                data=cache["dxf_data"],
                file_name=nombre_archivo,
                mime="application/dxf",
                use_container_width=True,
                key="dl_dxf_cached",
            )

            if cache["pdf_bytes"] is not None:
                st.download_button(
                    label="📄 Descargar documento (PDF)",
                    data=cache["pdf_bytes"],
                    file_name=nombre_pdf,
                    mime="application/pdf",
                    use_container_width=True,
                    key="dl_pdf_cached",
                )

            st.download_button(
                label="🗂️ Descargar proyecto (JSON)",
                data=json_actual_bytes,
                file_name=nombre_json,
                mime="application/json",
                use_container_width=True,
                key="dl_json_cached",
            )

            if cache["zip_bytes"] is not None:
                st.download_button(
                    label="📦 Descargar Todo (ZIP: DXF + PDF + JSON)",
                    data=cache["zip_bytes"],
                    file_name=nombre_zip,
                    mime="application/zip",
                    use_container_width=True,
                    key="dl_zip_cached",
                )
        else:
            st.download_button(
                label="💾 Guardar borrador de proyecto (JSON)",
                data=json_actual_bytes,
                file_name=f"{nombre_entrega_ui}.json",
                mime="application/json",
                use_container_width=True,
                key="dl_json_borrador",
            )


renderizar_panel_inferior(datos_base, voltaje_sel_multi)

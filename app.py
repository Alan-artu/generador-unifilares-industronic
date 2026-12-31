import os
import io
import re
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

CAPACIDADES_UPS = ["10 KVA", "15 KVA", "20 KVA", "30 KVA", "40 KVA", "50 KVA", "60 KVA", "80 KVA", "100 KVA", "120 KVA", "140 KVA", "150 KVA", "200 KVA", "250 KVA", "300 KVA", "400 KVA", "500 KVA", "600 KVA", "800 KVA", "1000 KVA", "1200 KVA"]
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
        voltaje_in_sistema = datos["Voltaje GABCONX"] if datos["GABCONX"] == "Sí" else datos["Voltaje In"]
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
        secciones.append({"num": str(contador), "lineas": [
            f"SPV-IND {mapa_spv.get(datos['Capacidad SPV'], '')}", "MARCA INDUSTRONIC", f"CAPACIDAD: {datos['Capacidad SPV']}",
            f"VOLTAJE: {datos['Voltaje GABCONX'] if datos['GABCONX'] == 'Sí' else datos['Voltaje In']} VCA", "PROTECCIÓN Y CABLEADO SUMINISTRADO POR EL USUARIO"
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
    modo_calculo_actual = datos.get("Modo Calculo", "Temperatura 90°C")
    es_modo_75 = "75" in modo_calculo_actual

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
        nombre_oficial = generar_nombre_base(datos)
        numero_diag = datos.get("Numero Diagrama", "000000")

        t_nom = msp.add_text(nombre_oficial, height=2.0 * factor_escala)
        t_nom.set_placement((insert_x + (COORD_X_CAJETIN_NOMBRE * factor_escala), insert_y + (COORD_Y_CAJETIN_NOMBRE * factor_escala)))
        t_nom.dxf.color = 6

        t_dib = msp.add_text(datos["Dibujó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_dib.set_placement((insert_x + (COORD_X_CAJETIN_DIBUJO * factor_escala), insert_y + (COORD_Y_CAJETIN_DIBUJO * factor_escala)))
        t_dib.dxf.color = 4
        t_f_dib = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_f_dib.set_placement((insert_x + (COORD_X_CAJETIN_FECH_D * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_D * factor_escala)))
        t_f_dib.dxf.color = 2

        t_rev = msp.add_text(datos["Revisó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_rev.set_placement((insert_x + (COORD_X_CAJETIN_REVISO * factor_escala), insert_y + (COORD_Y_CAJETIN_REVISO * factor_escala)))
        t_rev.dxf.color = 30
        t_f_rev = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_f_rev.set_placement((insert_x + (COORD_X_CAJETIN_FECH_R * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_R * factor_escala)))
        t_f_rev.dxf.color = 2

        t_apr = msp.add_text(datos["Revisó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_apr.set_placement((insert_x + (COORD_X_CAJETIN_APROBO * factor_escala), insert_y + (COORD_Y_CAJETIN_APROBO * factor_escala)))
        t_apr.dxf.color = 30
        t_f_apr = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_f_apr.set_placement((insert_x + (COORD_X_CAJETIN_FECH_A * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_A * factor_escala)))
        t_f_apr.dxf.color = 2

        t_num = msp.add_text(numero_diag, height=TAMANO_TEXTO_NUMERO * factor_escala)
        t_num.set_placement((insert_x + (COORD_X_CAJETIN_NUMERO * factor_escala), insert_y + (COORD_Y_CAJETIN_NUMERO * factor_escala)))
        t_num.dxf.color = 1

        t_num_top = msp.add_text(numero_diag, height=TAMANO_TEXTO_NUMERO * factor_escala)
        t_num_top.set_placement((insert_x + (COORD_X_CAJETIN_NUMERO_TOP * factor_escala), insert_y + (COORD_Y_CAJETIN_NUMERO_TOP * factor_escala)))
        t_num_top.dxf.color = 1
        t_num_top.dxf.rotation = 180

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

        return doc, f"{numero_diag} {nombre_oficial}.dxf"

    # --- LÓGICA ESTÁNDAR UPS / CFR / AMCR ---
    es_sin_gabconx = datos["GABCONX"] == "No" and "Paralelo" in datos["Topología"]
    kva_u = float(str(datos["Capacidad"]).replace(" KVA", ""))
    num_ups = int(datos["Cantidad UPS"])
    kva_tot = kva_u * num_ups if "Paralelo por Capacidad" in datos["Topología"] else kva_u
    tipo_inst_base = "Charola" if es_modo_75 else "Defecto"

    eng_in_ups = calcular_ingenieria_pura(kva_u, datos["Voltaje In"], True, datos["Tipo Equipo"], tipo_inst_base)
    eng_out_ups = calcular_ingenieria_pura(kva_u, datos["Voltaje Out"], False, datos["Tipo Equipo"], tipo_inst_base)

    if "Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí":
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

        if "Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí":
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
        v_main = datos["Voltaje GABCONX"] if ("Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí") else (datos["Voltaje Red"] if datos["Tipo Equipo"] == "AMCR" and datos["Trafo Entrada"] != "Ninguno" else datos["Voltaje In"])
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
            elif "Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí":
                dibujar_globo(x_c + OFFSET_GLOBO_ENTRADA_PRINCIPAL[0], y - 25, "ENTRADA_TRAFO")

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

    modo_calculo = datos.get("Modo Calculo", "Temperatura 90°C")
    requiere_hoja_2 = modo_calculo in ["Multivoltaje 75°C", "Estándar 75°C (Un solo voltaje)"]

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
    nombre_oficial = generar_nombre_base(datos)
    numero_diag = datos.get("Numero Diagrama", "000000")

    if modo_calculo == "Multivoltaje 75°C":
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

    nombre_completo = f"{numero_diag} {nombre_oficial}"

    TAMANO_IDEAL_TITULO = 2.2
    LIMITE_CARACTERES = 40
    factor_ajuste_titulo = LIMITE_CARACTERES / len(nombre_oficial) if len(nombre_oficial) > LIMITE_CARACTERES else 1.0

    t_nom = msp.add_text(nombre_oficial, height=TAMANO_IDEAL_TITULO * factor_escala * factor_ajuste_titulo)
    t_nom.set_placement((insert_x + (COORD_X_CAJETIN_NOMBRE * factor_escala), insert_y + (COORD_Y_CAJETIN_NOMBRE * factor_escala)))
    t_nom.dxf.color = 6
    t_dib = msp.add_text(datos["Dibujó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_dib.set_placement((insert_x + (COORD_X_CAJETIN_DIBUJO * factor_escala), insert_y + (COORD_Y_CAJETIN_DIBUJO * factor_escala)))
    t_dib.dxf.color = 4
    t_f_dib = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_f_dib.set_placement((insert_x + (COORD_X_CAJETIN_FECH_D * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_D * factor_escala)))
    t_f_dib.dxf.color = 2
    t_rev = msp.add_text(datos["Revisó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_rev.set_placement((insert_x + (COORD_X_CAJETIN_REVISO * factor_escala), insert_y + (COORD_Y_CAJETIN_REVISO * factor_escala)))
    t_rev.dxf.color = 30
    t_f_rev = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_f_rev.set_placement((insert_x + (COORD_X_CAJETIN_FECH_R * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_R * factor_escala)))
    t_f_rev.dxf.color = 2
    t_apr = msp.add_text(datos["Revisó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_apr.set_placement((insert_x + (COORD_X_CAJETIN_APROBO * factor_escala), insert_y + (COORD_Y_CAJETIN_APROBO * factor_escala)))
    t_apr.dxf.color = 30
    t_f_apr = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
    t_f_apr.set_placement((insert_x + (COORD_X_CAJETIN_FECH_A * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_A * factor_escala)))
    t_f_apr.dxf.color = 2
    t_num = msp.add_text(numero_diag, height=TAMANO_TEXTO_NUMERO * factor_escala)
    t_num.set_placement((insert_x + (COORD_X_CAJETIN_NUMERO * factor_escala), insert_y + (COORD_Y_CAJETIN_NUMERO * factor_escala)))
    t_num.dxf.color = 1
    t_num_top = msp.add_text(numero_diag, height=TAMANO_TEXTO_NUMERO * factor_escala)
    t_num_top.set_placement((insert_x + (COORD_X_CAJETIN_NUMERO_TOP * factor_escala), insert_y + (COORD_Y_CAJETIN_NUMERO_TOP * factor_escala)))
    t_num_top.dxf.color = 1
    t_num_top.dxf.rotation = 180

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

        t_dib_h2 = msp.add_text(datos["Dibujó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_dib_h2.set_placement((x_h2 + (COORD_X_CAJETIN_DIBUJO * factor_escala), insert_y + (COORD_Y_CAJETIN_DIBUJO * factor_escala)))
        t_dib_h2.dxf.color = 4
        t_f_dib_h2 = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_f_dib_h2.set_placement((x_h2 + (COORD_X_CAJETIN_FECH_D * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_D * factor_escala)))
        t_f_dib_h2.dxf.color = 2
        t_rev_h2 = msp.add_text(datos["Revisó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_rev_h2.set_placement((x_h2 + (COORD_X_CAJETIN_REVISO * factor_escala), insert_y + (COORD_Y_CAJETIN_REVISO * factor_escala)))
        t_rev_h2.dxf.color = 30
        t_f_rev_h2 = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_f_rev_h2.set_placement((x_h2 + (COORD_X_CAJETIN_FECH_R * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_R * factor_escala)))
        t_f_rev_h2.dxf.color = 2
        t_apr_h2 = msp.add_text(datos["Revisó"], height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_apr_h2.set_placement((x_h2 + (COORD_X_CAJETIN_APROBO * factor_escala), insert_y + (COORD_Y_CAJETIN_APROBO * factor_escala)))
        t_apr_h2.dxf.color = 30
        t_f_apr_h2 = msp.add_text(fecha_actual, height=TAMANO_TEXTO_FIRMAS * factor_escala)
        t_f_apr_h2.set_placement((x_h2 + (COORD_X_CAJETIN_FECH_A * factor_escala), insert_y + (COORD_Y_CAJETIN_FECH_A * factor_escala)))
        t_f_apr_h2.dxf.color = 2

        t_num_h2 = msp.add_text(numero_diag, height=TAMANO_TEXTO_NUMERO * factor_escala)
        t_num_h2.set_placement((x_h2 + (COORD_X_CAJETIN_NUMERO * factor_escala), insert_y + (COORD_Y_CAJETIN_NUMERO * factor_escala)))
        t_num_h2.dxf.color = 1
        t_num_top_h2 = msp.add_text(numero_diag, height=TAMANO_TEXTO_NUMERO * factor_escala)
        t_num_top_h2.set_placement((x_h2 + (COORD_X_CAJETIN_NUMERO_TOP * factor_escala), insert_y + (COORD_Y_CAJETIN_NUMERO_TOP * factor_escala)))
        t_num_top_h2.dxf.color = 1
        t_num_top_h2.dxf.rotation = 180

        t_nom_h2 = msp.add_text(nombre_oficial, height=TAMANO_IDEAL_TITULO * factor_escala * factor_ajuste_titulo)
        t_nom_h2.set_placement((x_h2 + (COORD_X_CAJETIN_NOMBRE * factor_escala), insert_y + (COORD_Y_CAJETIN_NOMBRE * factor_escala)))
        t_nom_h2.dxf.color = 6

        v_in_orig = datos["Voltaje GABCONX"] if ("Paralelo" in datos["Topología"] and datos["GABCONX"] == "Sí") else (datos["Voltaje Red"] if datos["Tipo Equipo"] == "AMCR" and datos["Trafo Entrada"] != "Ninguno" else datos["Voltaje In"])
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
    """Genera una tupla inmutable con todos los parámetros que modifican el plano final."""
    pares = sorted((str(k), str(v)) for k, v in datos.items())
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
            }
        )
    return cache


def asegurar_formatos_cache(datos: dict, pedir_preview: bool = False, pedir_pdf: bool = False):
    """Garantiza generación diferida (Lazy): construye doc 1 sola vez y renderiza PNG/PDF únicamente bajo demanda."""
    firma_actual = construir_firma_plano(datos)
    cache = obtener_o_generar_doc(firma_actual, lambda: construir_doc_dxf(datos))

    es_doble_hoja = "75" in str(datos.get("Modo Calculo", ""))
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
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(nombre_dxf, cache["dxf_data"])
            zf.writestr(nombre_pdf, cache["pdf_bytes"])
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

# --- ⚙️ OPCIONES AVANZADAS DE INGENIERÍA ---
with st.expander("⚙️ Otros Calculos", expanded=False):
    modo_calculo = st.radio(
        "Selecciona el modo de cálculo:",
        ["Estándar 75°C (Un solo voltaje)", "Multivoltaje 75°C", "Temperatura 90°C"],
        index=0,
        horizontal=True
    )
    
calc_multivoltaje = modo_calculo == "Multivoltaje 75°C"
calc_75_single = modo_calculo == "Estándar 75°C (Un solo voltaje)"
st.write("")

col1, col2, col3, col4 = st.columns(4)

with col1:
    with st.container(border=True):
        st.markdown('<div class="tarjeta-base color-equipo">⚡ Equipo Principal</div>', unsafe_allow_html=True)
        
        # --- FILTRO DINÁMICO DE EQUIPOS ---
        opciones_equipos = ["UPS", "CFR", "AMCR"] if calc_multivoltaje else ["UPS", "CFR", "AMCR", "FAA", "CR FA", "TA", "AT"]
        tipo_equipo = st.radio("Tipo de Equipo:", opciones_equipos, horizontal=True)
        
        voltajes_l = ["120/208V", "127/220V", "139/240V"]
        voltajes_h = ["230/400V", "254/440V", "265/460V", "277/480V"]
        
        es_trafo_puro = tipo_equipo in ["TA", "AT"]
        
        if es_trafo_puro:
            familia = "Ninguna"
            cap_input = st.number_input(f"Capacidad {tipo_equipo} (KVA):", min_value=1, max_value=2000, value=50)
            capacidad = f"{cap_input} KVA"
            
            c_in1, c_in2 = st.columns(2)
            with c_in1: conn_in = st.selectbox("Conexión Entrada:", ["Estrella", "Delta"])
            with c_in2: voltaje_in = st.selectbox("Voltaje de Entrada:", VOLTAJES_ESTRELLA if conn_in == "Estrella" else VOLTAJES_DELTA)
            
            c_out1, c_out2 = st.columns(2)
            with c_out1: conn_out = st.selectbox("Conexión Salida:", ["Estrella", "Delta"])
            with c_out2: voltaje_out = st.selectbox("Voltaje de Salida:", VOLTAJES_ESTRELLA if conn_out == "Estrella" else VOLTAJES_DELTA)

        else:
            if tipo_equipo == "UPS":
                # Agregamos "Otra..." al final de la lista de capacidades
                opciones_capacidad = CAPACIDADES_UPS + ["Otra..."]
                cap_seleccionada = st.selectbox("Capacidad UPS:", opciones_capacidad)
                
                if cap_seleccionada == "Otra...":
                    with st.container(border=True):
                        # Título personalizado en amarillo
                        st.markdown("<p style='color: #FFD700; font-weight: bold; margin-bottom: 5px; font-size: 14px;'>Ingresa la capacidad (KVA):</p>", unsafe_allow_html=True)
                        # Caja de texto oculta su label nativo para usar el nuestro
                        cap_custom = st.text_input("cap_oculta", placeholder="Ej. 1250", label_visibility="collapsed")
                        
                        # Validamos para evitar errores si lo dejan en blanco o escriben texto
                        if cap_custom.strip().isdigit() and int(cap_custom.strip()) > 0:
                            capacidad = f"{int(cap_custom.strip())} KVA"
                        else:
                            capacidad = "10 KVA" 
                else:
                    capacidad = cap_seleccionada
                    
                familia = st.selectbox("Familia UPS:", ["M1", "N1", "R1", "MR1", "HF"])
                opciones_v = TODOS_LOS_VOLTAJES
            elif tipo_equipo == "CFR":
                capacidad = st.selectbox("Capacidad CFR:", CAPACIDADES_CFR)
                familia = "Ninguna"
                opciones_v = TODOS_LOS_VOLTAJES
            elif tipo_equipo == "AMCR":
                capacidad = st.selectbox("Capacidad AMCR:", CAPACIDADES_AMCR)
                familia = "Ninguna"
                cap_num = int(capacidad.replace(" KVA", ""))
                opciones_v = voltajes_h if cap_num >= 400 else TODOS_LOS_VOLTAJES
            elif tipo_equipo == "FAA":
                familia = "Ninguna"
                opciones_faa = sorted(list(set(CAPACIDADES_FAA_L + CAPACIDADES_FAA_H)), key=int)
                opciones_faa.append("Otra")
                capacidad_seleccionada = st.selectbox("Capacidad FAA (Amp):", opciones_faa)
        
                if capacidad_seleccionada == "Otra":
                    capacidad = st.number_input("Ingrese la capacidad manual (Amperes):", min_value=1.0, value=60.0, step=1.0)
                    opciones_v = TODOS_LOS_VOLTAJES
                else:
                    capacidad = float(capacidad_seleccionada)
                    if capacidad_seleccionada in CAPACIDADES_FAA_L and capacidad_seleccionada not in CAPACIDADES_FAA_H: opciones_v = voltajes_l
                    elif capacidad_seleccionada in CAPACIDADES_FAA_H and capacidad_seleccionada not in CAPACIDADES_FAA_L: opciones_v = voltajes_h
                    else: opciones_v = TODOS_LOS_VOLTAJES
            
            else:
                familia = "Ninguna"
                opciones_crfa = sorted(list(set(CAPACIDADES_CRFA_L + CAPACIDADES_CRFA_H)), key=int)
                opciones_crfa.append("Otra")
                capacidad_seleccionada = st.selectbox("Capacidad CR FA (kVAR):", opciones_crfa)
        
                if capacidad_seleccionada == "Otra":
                    capacidad = st.number_input("Ingrese la capacidad manual (kVAR):", min_value=1.0, value=60.0, step=1.0)
                    opciones_v = TODOS_LOS_VOLTAJES
                else:
                    capacidad = float(capacidad_seleccionada)
                    if capacidad_seleccionada in CAPACIDADES_CRFA_L and capacidad_seleccionada not in CAPACIDADES_CRFA_H: opciones_v = voltajes_l
                    elif capacidad_seleccionada in CAPACIDADES_CRFA_H and capacidad_seleccionada not in CAPACIDADES_CRFA_L: opciones_v = voltajes_h
                    else: opciones_v = TODOS_LOS_VOLTAJES

            if tipo_equipo in ["FAA", "CR FA"]:
                voltaje_in = st.selectbox("Voltaje de Conexión:", opciones_v)
                voltaje_out = voltaje_in
            elif calc_multivoltaje:
                opciones_multi = [
                    "115/200V, 120/208V, 127/220V", "208D, 220D",
                    "220/380V, 230/400V", "380D, 400D",
                    "254/440V, 266/460V, 277/480V", "440D, 460D, 480D"
                ]
                voltaje_seleccionado = st.selectbox("Voltaje Nominal de la Familia:", opciones_multi)
                # Extraemos el primer voltaje internamente para que la lógica base no colapse
                voltaje_in = voltaje_seleccionado.split(",")[0].strip()
                voltaje_out = voltaje_in
            else:
                voltaje_in = st.selectbox("Voltaje de entrada del Equipo:", opciones_v)
                voltaje_out = st.selectbox("Voltaje de salida del Equipo:", opciones_v)

with col2:
    with st.container(border=True):
        st.markdown('<div class="tarjeta-base color-bateria">🔋 Baterías y Trafos</div>', unsafe_allow_html=True)
        
        es_filtro = tipo_equipo in ["FAA", "CR FA", "TA", "AT"]
        bat_index = 0 if tipo_equipo in ["CFR", "AMCR", "FAA", "CR FA", "TA", "AT"] else 1
        bat_disabled = True if tipo_equipo in ["AMCR", "FAA", "CR FA", "TA", "AT"] else False
        bat_tipo = st.selectbox("Tipo de Batería:", ["Ninguna", "Plomo-ácido", "Litio"], index=bat_index, disabled=bat_disabled)
        bat_ubi = st.selectbox("Ubicación Batería:", ["Externo", "Interno"], disabled=bat_disabled)
        st.write("")
        
        # --- LÓGICA INTELIGENTE DE TRANSFORMADORES ---
        def obtener_idx_trafo(voltaje_str):
            # Si el voltaje tiene 'D' (Delta), regresa 1 (TA). Si no, regresa 0 (AT).
            return 1 if "D" in voltaje_str.upper() else 0
            
        if calc_multivoltaje and not es_filtro:
            st.success("Trafos Automáticos Activados")
            trafo_in = True
            trafo_out = True
            
            idx_multi = obtener_idx_trafo(voltaje_seleccionado)
            opciones_trafo = ["AT (Autotransformador)", "TA (Transformador de Aislamiento)"]
            tipo_trafo_in = opciones_trafo[idx_multi]
            tipo_trafo_out = opciones_trafo[idx_multi]
            
            voltaje_red = voltaje_in
            gabinete_trafo = st.radio("Configuración de gabinetes:", ["Gabinetes Separados", "Un Solo Gabinete"], index=1)
        else:
            trafo_in = st.toggle("Incluir Transformador de Entrada", disabled=es_filtro)
            if trafo_in and not es_filtro:
                if tipo_equipo == "AMCR": 
                    voltaje_red = st.selectbox("Voltaje de Red (Entrada Trafo):", TODOS_LOS_VOLTAJES)
                    idx_in = obtener_idx_trafo(voltaje_red)
                else: 
                    voltaje_red = voltaje_in
                    idx_in = obtener_idx_trafo(voltaje_in)
                    
                # El selectbox toma el índice automático pero te deja cambiarlo si fuera necesario
                tipo_trafo_in = st.selectbox("Tipo de transformador:", ["AT (Autotransformador)", "TA (Transformador de Aislamiento)"], index=idx_in, key="trafo_in_secreto")
            else:
                tipo_trafo_in = "Ninguno"
                voltaje_red = voltaje_in

            trafo_out = st.toggle("Incluir Transformador de Salida", disabled=True if tipo_equipo in ["AMCR", "FAA", "CR FA"] else False)
            if trafo_out and not es_filtro: 
                idx_out = obtener_idx_trafo(voltaje_out)
                tipo_trafo_out = st.selectbox("Tipo de transformador:", ["AT (Autotransformador)", "TA (Transformador de Aislamiento)"], index=idx_out, key="trafo_out_secreto")
            else: 
                tipo_trafo_out = "Ninguno"

            gabinete_trafo = "Separados" 
            if trafo_in and trafo_out and not es_filtro:
                st.info("⚡ Doble transformador detectado")
                # Se establece el index=1 para que sea la opción por defecto en modo normal
                gabinete_trafo = st.radio("Configuración de gabinetes:", ["Gabinetes Separados", "Un Solo Gabinete"], index=1)

with col3:
    with st.container(border=True):
        st.markdown('<div class="tarjeta-base color-extras">🔄 Topología y Extras</div>', unsafe_allow_html=True)
        paralelo_disabled = True if (tipo_equipo in ["AMCR", "FAA", "CR FA", "TA", "AT"] or calc_multivoltaje) else False
        topologia = st.selectbox("Sistema Paralelo:", ["Unitario", "Paralelo Redundante", "Paralelo por Capacidad"], disabled=paralelo_disabled)
        
        if "Paralelo" in topologia and not paralelo_disabled:
            cantidad_ups = st.selectbox(f"Cantidad {tipo_equipo}:", ["2", "3", "4"])
            gabconx = st.toggle("GABCONX Entrada", value=True)
            if gabconx: 
                voltaje_gabconx = st.selectbox("Voltaje GABCONX:", TODOS_LOS_VOLTAJES)
                if trafo_in:
                    config_trafo_in = st.selectbox("Configuración del Transformador:", ["Capacidad total del sistema", "Individual por UPS"])
                else:
                    config_trafo_in = "Capacidad total del sistema"
            else: 
                voltaje_gabconx = voltaje_in
                config_trafo_in = "Capacidad total del sistema"
            voltaje_gabpar = st.selectbox("Voltaje GABPAR:", TODOS_LOS_VOLTAJES)
        else:
            cantidad_ups = "1"
            gabconx = False
            voltaje_gabconx = voltaje_in
            voltaje_gabpar = voltaje_out
            config_trafo_in = "Capacidad total del sistema"

        filtro = st.selectbox("Filtro de Armónicos/Reactivos:", ["Ninguno", "FAP", "FAPA", "FAA", "CR FA"], disabled=es_filtro)
            
        if filtro in ["FAA", "CR FA"]:
            if filtro == "FAA":
                opciones_faa = sorted(list(set(CAPACIDADES_FAA_L + CAPACIDADES_FAA_H)), key=int)
                opciones_faa.append("Otra")
                cap_sel = st.selectbox("Capacidad FAA (Amp):", opciones_faa)
                if cap_sel == "Otra":
                    cap_filtro_acc = str(st.number_input("Ingrese la capacidad manual (Amperes):", min_value=1, value=600, step=1))
                else:
                    cap_filtro_acc = cap_sel
            else:
                opciones_crfa = sorted(list(set(CAPACIDADES_CRFA_L + CAPACIDADES_CRFA_H)), key=int)
                opciones_crfa.append("Otra")
                cap_sel = st.selectbox("Capacidad CR FA (kVAR):", opciones_crfa)
                if cap_sel == "Otra":
                    cap_filtro_acc = str(st.number_input("Ingrese la capacidad manual (kVAR):", min_value=1, value=500, step=1))
                else:
                    cap_filtro_acc = cap_sel
        else: 
            cap_filtro_acc = "N/A"

        bpe = st.toggle("Incluir Bypass (BPE)", disabled=(("Paralelo" in topologia and not paralelo_disabled) or es_filtro))
        
        # Candado: Bloquear SPV si es sistema Paralelo SIN GABCONX
        spv_disabled = True if ("Paralelo" in topologia and not gabconx) else False
        spv = st.toggle("Incluir SPV", disabled=spv_disabled)
        
        if spv and not spv_disabled: 
            cap_spv = st.selectbox("Capacidad SPV:", ["50 kA", "100 kA", "200 kA", "400 kA", "530 kA"])
        else: 
            cap_spv = "N/A"

with col4:
    with st.container(border=True):
        st.markdown('<div class="tarjeta-base color-diseno">✍️ Diseño y Revisión</div>', unsafe_allow_html=True)
        numero_diagrama = st.text_input("No. de Diagrama:", value="000000", max_chars=6)
        dibujo = st.selectbox("Dibujó:", ["AACR", "YGHG", "JCTF", "IMC", "MRE", "Nuevo..."])
        if dibujo == "Nuevo...": dibujo = st.text_input("Ingresa iniciales (Ej. ABC):", key="nuevo_dibujo")

        reviso = st.selectbox("Revisó:", ["JAAB", "Nuevo..."])
        if reviso == "Nuevo...": reviso = st.text_input("Ingresa iniciales (Ej. XYZ):", key="nuevo_reviso")

datos_base = {
    "Tipo Equipo": tipo_equipo,
    "Capacidad": capacidad,
    "Familia": familia if familia not in ["Ninguna", "HF"] else "",
    "Conexion In": conn_in if tipo_equipo in ["TA", "AT"] else "Estrella",
    "Conexion Out": conn_out if tipo_equipo in ["TA", "AT"] else "Estrella",
    "Voltaje Red": voltaje_red,
    "Voltaje In": voltaje_in,
    "Voltaje Out": voltaje_out,
    "Trafo Entrada": tipo_trafo_in,
    "Trafo Salida": tipo_trafo_out,
    "Gabinete Doble Trafo": gabinete_trafo,
    "Topología": "Unitario" if (tipo_equipo == "AMCR" or paralelo_disabled) else topologia,
    "Cantidad UPS": cantidad_ups,
    "GABCONX": "Sí" if gabconx else "No",
    "Modo Calculo": modo_calculo,
    "Voltaje GABCONX": voltaje_gabconx,
    "Voltaje GABPAR": voltaje_gabpar,
    "Bypass Externo": "Sí" if bpe and ("Paralelo" not in topologia or paralelo_disabled) else "No",
    "Tipo Batería": bat_tipo,
    "Ubicación Batería": bat_ubi,
    "Config Trafo In": config_trafo_in,
    "SPV": "Sí" if spv else "No",
    "Capacidad SPV": cap_spv,
    "Filtro": filtro,
    "Capacidad Filtro Acc": cap_filtro_acc,
    "Multivoltaje": calc_multivoltaje,
    "Dibujó": dibujo,
    "Revisó": reviso,
    "Numero Diagrama": numero_diagrama,
}

voltaje_sel_multi = voltaje_seleccionado if calc_multivoltaje else ""


# ==========================================================
#   ⚡ PANEL AISLADO (@st.fragment): TABLA + PREVIEW + CACHÉ
# ==========================================================
@fragmento_ui
def renderizar_panel_inferior(datos_iniciales: dict, taps_multivoltaje_str: str):
    datos = dict(datos_iniciales)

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
                            "tipo": "in", "titulo": "🟢 Entrada de Transformador Global (AT/TA)",
                            "eng": calcular_ingenieria_pura(kva_tot_front, v_red_base, True, t_equipo, tipo_inst),
                            "pr": "PR_TRAFO_IN", "cf": "CF_TRAFO_IN", "ct": "CT_TRAFO_IN", "hf": "HF_TRAFO_IN", "ht": "HT_TRAFO_IN",
                            "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                        })
                    else:
                        filas_resumen.append({
                            "tipo": "in", "titulo": "🟢 Entrada de Red Principal (GABCONX)",
                            "eng": calcular_ingenieria_pura(kva_tot_front, v_gabconx_base, True, t_equipo, tipo_inst),
                            "pr": "PR_GABCONX_IN", "cf": "CF_GABCONX_IN", "ct": "CT_GABCONX_IN", "hf": "HF_GABCONX_IN", "ht": "HT_GABCONX_IN",
                            "lleva_breaker": True, "idx_tap": i_tap, "suf_llave": suf_llave
                        })

                    if es_trafo_indiv:
                        filas_resumen.append({
                            "tipo": "in", "titulo": "🟢 Entrada de Transformador Individual (AT/TA)",
                            "eng": calcular_ingenieria_pura(kva_u_front, v_gabconx_base, False, t_equipo, tipo_inst),
                            "pr": "PR_TRAFO_IN", "cf": "CF_TRAFO_IN", "ct": "CT_TRAFO_IN", "hf": "HF_TRAFO_IN", "ht": "HT_TRAFO_IN",
                            "lleva_breaker": False, "idx_tap": i_tap, "suf_llave": suf_llave
                        })

                sufijo_trafo_ups_in = sufijo_trafo_in if not ("Paralelo" in topo_actual and usa_gabconx) else ""
                lleva_brk_in = not ("Paralelo" in topo_actual and usa_gabconx)
                filas_resumen.append({
                    "tipo": "in", "titulo": f"🟢 Entrada de {modelo_ui}{sufijo_trafo_ups_in}",
                    "eng": calcular_ingenieria_pura(kva_u_front, v_in_base, lleva_brk_in, t_equipo, tipo_inst),
                    "pr": "PR_UPS_IN", "cf": "CF_UPS_IN", "ct": "CT_UPS_IN", "hf": "HF_UPS_IN", "ht": "HT_UPS_IN",
                    "lleva_breaker": lleva_brk_in, "idx_tap": i_tap, "suf_llave": suf_llave
                })

                sufijo_extras_ups_out = sufijo_trafo_out + sufijo_filtro if "Paralelo" not in topo_actual else ""
                lleva_brk_out = not ("Paralelo" in topo_actual or filtro_actual != "Ninguno")
                filas_resumen.append({
                    "tipo": "out", "titulo": f"🟠 Salida de {modelo_ui}{sufijo_extras_ups_out}",
                    "eng": calcular_ingenieria_pura(kva_u_front, v_out_base, False, t_equipo, tipo_inst),
                    "pr": "PR_UPS_OUT", "cf": "CF_UPS_OUT", "ct": "CT_UPS_OUT", "hf": "HF_UPS_OUT", "ht": "HT_UPS_OUT",
                    "lleva_breaker": lleva_brk_out, "idx_tap": i_tap, "suf_llave": suf_llave
                })

                if "Paralelo" in topo_actual:
                    filas_resumen.append({
                        "tipo": "out", "titulo": f"🟠 Salida de Gabinete Paralelo (Carga){sufijo_trafo_out}{sufijo_filtro}",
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

                    lbl_fase = f.get("lbl_fase", "Calibre Fase/Neutro:")
                    val_fase_eng = f.get("val_fase", f["eng"]["calibre_fase"])
                    val_hf_eng = f.get("val_hf", f["eng"]["hilos_fase"])
                    idx_f = buscar_indice(tabla_fase_actual, val_fase_eng)

                    idx_t = buscar_indice(TABLA_TIERRA, f["eng"]["tierra"])
                    mostrar_tierra = f.get("mostrar_tierra", True)

                    suf = f.get("suf_llave", "_0")
                    key_hf = f"hf_{f['cf']}_{firma_estado}{suf}"
                    key_cf = f"cf_{f['cf']}_{firma_estado}{suf}"
                    key_ht = f"ht_{f['ct']}_{firma_estado}{suf}"
                    key_ct = f"ct_{f['ct']}_{firma_estado}{suf}"

                    with c3_h:
                        sel_hf = st.number_input("Hilos:", min_value=1, max_value=99, value=val_hf_eng, key=key_hf)
                    with c3_c:
                        sel_f = st.selectbox(lbl_fase, options=opciones_fase_limpias, index=idx_f, key=key_cf)
                        amp_f_base = extraer_ampacidad(sel_f)
                        capacidad_total_f = amp_f_base * sel_hf
                        st.markdown(f"<div style='font-size:13px; color:#a0aab2; margin-top:-10px; text-align:right;'>⚡ Capacidad total: <b><span style='color:white;'>{capacidad_total_f} A</span></b></div>", unsafe_allow_html=True)

                    with c4_h:
                        if mostrar_tierra:
                            sel_ht = st.number_input("Hilos T:", min_value=1, max_value=99, value=f["eng"]["hilos_tierra"], key=key_ht)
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

                    idx_tap_actual = f.get("idx_tap", 0)
                    val_pr = f["eng"]["proteccion"] if lleva_breaker else 0
                    val_cf = sel_f.split(" (")[0]
                    val_ct = sel_t.split(" (")[0] if sel_t != "N/A" else "N/A"

                    # Llaves específicas por instalación y tap (sincroniza ediciones manuales con Hoja 1 y Hoja 2)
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

    st.markdown("### 📄 Nombre del Diagrama")
    nombre_puro = generar_nombre_base(datos)
    if es_multi:
        taps_t = obtener_familia_voltajes(datos["Voltaje In"])
        taps_limpios = ",".join(taps_t)
        if "VN " in nombre_puro:
            nombre_puro = re.sub(r"VN \S+", f"VN {taps_limpios}", nombre_puro)
        elif "VE " in nombre_puro:
            nombre_puro = re.sub(r"VE \S+( \+ VS \S+)?", f"VN {taps_limpios}", nombre_puro)
    st.code(nombre_puro, language="plaintext")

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
            }
        )
        st.session_state["aviso_cambio_cfg"] = True

    # --- ENCABEZADO Y BOTÓN DE VISTA PREVIA BAJO DEMANDA ---
    col_titulo, col_boton, col_vacia_prev = st.columns([1.8, 2, 4])
    with col_titulo:
        st.markdown("<h3 id='titulo-vista-previa' style='margin: 0; padding: 0; line-height: 38px;'>Vista Previa del Plano</h3>", unsafe_allow_html=True)
    with col_boton:
        actualizar = st.button("Actualizar previsualización", type="secondary")

    if actualizar:
        with st.spinner("Generando vista previa y preparando archivos (DXF/PDF)..."):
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
    lbl_solo_dxf = "⚡ PREPARAR SOLO DXF (CON RIESGO)" if (hay_riesgo_global and autorizar_riesgo) else "GENERAR DXF"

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
        with st.spinner("Preparando paquete CAD y PDF de alta resolución..."):
            try:
                # 1. Asegura primero el DXF en caché
                cache = asegurar_formatos_cache(datos, pedir_preview=False, pedir_pdf=False)
                st.session_state["aviso_cambio_cfg"] = False
                # 2. Renderiza PDF + ZIP reutilizando el mismo objeto doc en memoria
                try:
                    cache = asegurar_formatos_cache(datos, pedir_preview=False, pedir_pdf=True)
                except Exception as e_pdf:
                    error_pdf_msg = str(e_pdf)
            except Exception as e:
                st.error(f"Ocurrió un error al generar el plano. Detalle: {e}")

    # --- DESCARGAS PERSISTENTES DESDE CACHÉ (0 SEGUNDOS AL REPETIR CLIC) ---
    if cache["firma"] == firma_actual and cache["dxf_data"] is not None and autorizar_riesgo:
        nombre_archivo = cache["file_name"]
        nombre_pdf = nombre_archivo.replace(".dxf", ".pdf")
        nombre_zip = nombre_archivo.replace(".dxf", ".zip")

        with col_descargas:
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

            if cache["zip_bytes"] is not None:
                st.download_button(
                    label="📦 Descargar Ambos (ZIP)",
                    data=cache["zip_bytes"],
                    file_name=nombre_zip,
                    mime="application/zip",
                    use_container_width=True,
                    key="dl_zip_cached",
                )


renderizar_panel_inferior(datos_base, voltaje_sel_multi)

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pentágono · Buscador de contactos públicos de empresas (Chile y Ecuador)
=======================================================================

Arma una base de contactos de EMPRESAS (corredoras, estudios de abogados,
inmobiliarias, administradoras de condominios, constructoras, gremios) a partir de:

  1) modo "web":  una lista de sitios web que usted indica en semillas.csv.
                  Visita la página principal y las páginas de "contacto" del mismo sitio
                  y anota correos, teléfonos y direcciones publicados.
  2) modo "mapa": OpenStreetMap (datos abiertos). Busca oficinas por tipo dentro de
                  una ciudad y anota nombre, teléfono, web, correo y dirección.

No necesita instalar nada además de Python 3.8 o superior.

Reglas que el programa respeta siempre:
  - Lee el archivo robots.txt de cada sitio y no entra donde el sitio lo prohíbe.
  - Espera 2 segundos entre páginas del mismo sitio (no satura servidores).
  - Solo guarda datos que la empresa publica para ser contactada.
  - No entra a redes sociales ni a páginas con usuario y contraseña.

Uso de la base (importante):
  - Es para contactar EMPRESAS y profesionales (B2B), uno a uno, presentándose.
  - No usar para envíos masivos ni para contactar personas naturales sin su permiso.
  - Chile: Ley 19.628 (y Ley 21.719 cuando entre en vigencia). Ecuador: LOPDP.

Ejemplos:
  python pentagono_contactos.py web  --semillas semillas.csv --salida contactos_web.csv
  python pentagono_contactos.py mapa --ciudad "Valparaíso" --pais CL --salida contactos_mapa.csv
  python pentagono_contactos.py mapa --ciudad "Guayaquil" --pais EC --tipos seguros,abogados
  python pentagono_contactos.py unir contactos_web.csv contactos_mapa.csv --salida base_final.csv
"""

import argparse
import csv
import glob
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

VERSION = "1.0 · 30 nov 2026"
# Escriba aquí un correo real del equipo: los sitios lo ven y pueden pedir que no se les revise.
CONTACTO = "escriba-su-correo@pentagono"
AGENTE = f"PentagonoContactos/1.0 (investigacion de mercado B2B; contacto: {CONTACTO})"
ESPERA = 2.0          # segundos entre páginas de un mismo sitio
MAX_PAGINAS = 6       # páginas por sitio (inicio + contacto + nosotros...)
TIEMPO_MAX = 20       # segundos por página
OVERPASS = "https://overpass-api.de/api/interpreter"

COLUMNAS = ["pais", "ciudad", "segmento", "empresa", "web", "correo", "telefono",
            "direccion", "fuente", "pagina_origen", "fecha", "notas"]

# Tipos de OpenStreetMap que interesan a Pentágono
TIPOS_MAPA = {
    "seguros":      ['"office"="insurance"'],
    "abogados":     ['"office"="lawyer"'],
    "inmobiliarias": ['"office"="estate_agent"', '"shop"="estate_agent"'],
    "administradoras": ['"office"="property_management"'],
    "constructoras": ['"office"="construction_company"', '"craft"="builder"'],
    "notarias":     ['"office"="notary"'],
    "contadores":   ['"office"="accountant"'],
}

PALABRAS_CONTACTO = ("contact", "contacto", "contactanos", "contáctanos", "nosotros",
                     "quienes-somos", "quienes_somos", "about", "equipo", "oficinas",
                     "sucursales", "ubicacion", "ubicación")

RE_CORREO = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Teléfonos de Chile (+56) y Ecuador (+593), con o sin prefijo de país
RE_TEL = re.compile(
    r"(?:\+\s?(?:56|593)[\s\-\.]?)?(?:\(\d{1,2}\)[\s\-\.]?)?\d(?:[\s\-\.]?\d){6,10}"
)
RE_DIRECCION = re.compile(
    r"\b(?:Av\.?|Avenida|Calle|Pasaje|Psje\.?|Camino|Paseo|Alameda|Boulevard|Blvd\.?|Edificio|Edif\.?)"
    r"\s[^\n<>|]{4,90}", re.IGNORECASE)
CORREOS_BASURA = ("example.", "sentry", "wixpress", "@2x", ".png", ".jpg", ".webp", ".gif",
                  "domain.com", "email.com", "tu@", "usuario@", "nombre@")


def hoy():
    return time.strftime("%Y-%m-%d")


def decir(msg):
    print(msg, flush=True)


# ----------------------------------------------------------------- lectura de páginas
class Lector(HTMLParser):
    """Extrae texto visible, enlaces y los 'mailto:' / 'tel:' de una página."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.texto, self.enlaces, self.mailto, self.tel = [], [], [], []
        self.titulo, self._en_titulo, self._salto = "", False, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "svg"):
            self._salto += 1
        if tag == "title":
            self._en_titulo = True
        if tag == "a" and a.get("href"):
            h = a["href"].strip()
            if h.lower().startswith("mailto:"):
                self.mailto.append(urllib.parse.unquote(h[7:].split("?")[0]))
            elif h.lower().startswith("tel:"):
                self.tel.append(urllib.parse.unquote(h[4:]))
            else:
                self.enlaces.append(h)
        if tag in ("a", "span", "td", "br", "p", "div", "li", "tr", "h1", "h2", "h3", "footer", "address", "nav"):
            self.texto.append("\n")

    def handle_endtag(self, tag):
        if tag in ("a", "span", "td", "p", "div", "li"):
            self.texto.append("\n")
        if tag in ("script", "style", "noscript", "svg") and self._salto:
            self._salto -= 1
        if tag == "title":
            self._en_titulo = False

    def handle_data(self, data):
        if self._salto:
            return
        if self._en_titulo:
            self.titulo += data
        self.texto.append(data)


class Robots:
    def __init__(self):
        self.cache = {}

    def permite(self, url):
        p = urllib.parse.urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self.cache:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(base + "/robots.txt")
            try:
                rp.read()
            except Exception:
                rp = None  # si no hay robots.txt se permite
            self.cache[base] = rp
        rp = self.cache[base]
        return True if rp is None else rp.can_fetch(AGENTE, url)


def bajar(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept-Language": "es"})
    with urllib.request.urlopen(req, timeout=TIEMPO_MAX) as r:
        tipo = r.headers.get("Content-Type", "")
        if "html" not in tipo and not url.lower().startswith("file:"):
            return ""
        datos = r.read(2_000_000)
        cod = r.headers.get_content_charset() or "utf-8"
    try:
        return datos.decode(cod, errors="replace")
    except LookupError:
        return datos.decode("utf-8", errors="replace")


def limpiar_tel(t, pais):
    d = re.sub(r"[^\d+]", "", t)
    solo = d.lstrip("+")
    if len(solo) < 7 or len(solo) > 13:
        return ""
    if re.fullmatch(r"(19|20)\d{2}", solo[:4]) and len(solo) == 8:
        return ""  # parece una fecha o un año
    pref = "56" if pais == "CL" else "593" if pais == "EC" else ""
    if pref and not solo.startswith(pref):
        if pais == "EC" and solo.startswith("0"):
            solo = solo[1:]
        solo = pref + solo
    return "+" + solo


def extraer(htmltxt, url, pais):
    lec = Lector()
    try:
        lec.feed(htmltxt)
    except Exception:
        pass
    texto = html.unescape("".join(lec.texto))
    correos = set(c.lower().strip(".") for c in RE_CORREO.findall(texto) + lec.mailto)
    correos = {c for c in correos if not any(b in c for b in CORREOS_BASURA)}
    tels = set()
    for t in lec.tel:
        x = limpiar_tel(t, pais)
        if x:
            tels.add(x)
    # en el texto solo se aceptan números escritos con prefijo de país o en líneas con "tel", "fono", "llámanos"
    for linea in texto.split("\n"):
        l = linea.lower()
        if re.search(r"\+\s?(56|593)", linea) or any(k in l for k in ("tel", "fono", "llám", "llam", "whatsapp", "cel")):
            for t in RE_TEL.findall(linea):
                x = limpiar_tel(t, pais)
                if x:
                    tels.add(x)
    dirs = []
    for m in RE_DIRECCION.findall(texto):
        m = re.sub(r"\s+", " ", m).strip(" ,.-")
        if m not in dirs:
            dirs.append(m)
    enlaces = []
    for h in lec.enlaces:
        absu = urllib.parse.urljoin(url, h).split("#")[0]
        enlaces.append(absu)
    return {
        "titulo": re.sub(r"\s+", " ", lec.titulo).strip()[:120],
        "correos": sorted(correos), "telefonos": sorted(tels),
        "direcciones": dirs[:3], "enlaces": enlaces,
    }


def mismo_sitio(a, b):
    na = urllib.parse.urlparse(a).netloc.replace("www.", "")
    nb = urllib.parse.urlparse(b).netloc.replace("www.", "")
    return na == nb


def leer_semillas(ruta):
    filas = []
    with open(ruta, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
            if r.get("url") and not r["url"].startswith("#"):
                filas.append(r)
    return filas


def modo_web(args):
    semillas = leer_semillas(args.semillas)
    if not semillas:
        decir("No encontré sitios en " + args.semillas + ". Revise que tenga la columna 'url'.")
        return 1
    robots = Robots()
    salida = []
    decir(f"Voy a revisar {len(semillas)} sitios. Esto toma unos {len(semillas)*MAX_PAGINAS*ESPERA/60:.0f} minutos como máximo.\n")
    for i, s in enumerate(semillas, 1):
        url = s["url"] if "://" in s["url"] else "https://" + s["url"]
        pais = (s.get("pais") or args.pais or "").upper()
        decir(f"[{i}/{len(semillas)}] {url}")
        por_visitar, vistas = [url], set()
        acum = {"correos": set(), "telefonos": set(), "direcciones": [], "titulo": "", "origen": []}
        while por_visitar and len(vistas) < MAX_PAGINAS:
            u = por_visitar.pop(0)
            if u in vistas:
                continue
            vistas.add(u)
            if not u.startswith("file:") and not robots.permite(u):
                decir("    el sitio no permite revisar " + u + " (robots.txt): lo salto")
                continue
            try:
                h = bajar(u)
            except Exception as e:
                decir(f"    no pude abrir {u}: {str(e)[:80]}")
                continue
            d = extraer(h, u, pais)
            if not acum["titulo"]:
                acum["titulo"] = d["titulo"]
            if d["correos"] or d["telefonos"]:
                acum["origen"].append(u)
            acum["correos"].update(d["correos"])
            acum["telefonos"].update(d["telefonos"])
            for x in d["direcciones"]:
                if x not in acum["direcciones"]:
                    acum["direcciones"].append(x)
            if len(vistas) == 1:  # solo desde la portada se buscan páginas de contacto
                cand = [e for e in d["enlaces"] if mismo_sitio(e, url)
                        and any(k in e.lower() for k in PALABRAS_CONTACTO)]
                for e in cand:
                    if e not in por_visitar and e not in vistas:
                        por_visitar.append(e)
            time.sleep(ESPERA)
        empresa = s.get("empresa") or acum["titulo"].split("|")[0].split(" - ")[0].strip()
        salida.append({
            "pais": pais, "ciudad": s.get("ciudad", ""), "segmento": s.get("segmento", ""),
            "empresa": empresa, "web": url,
            "correo": "; ".join(sorted(acum["correos"])[:4]),
            "telefono": "; ".join(sorted(acum["telefonos"])[:4]),
            "direccion": acum["direcciones"][0] if acum["direcciones"] else "",
            "fuente": "sitio web", "pagina_origen": " ".join(acum["origen"][:2]),
            "fecha": hoy(), "notas": s.get("notas", ""),
        })
        decir(f"    correos: {len(acum['correos'])} · teléfonos: {len(acum['telefonos'])}")
    escribir(args.salida, salida)
    return 0


def modo_mapa(args):
    tipos = [t.strip() for t in args.tipos.split(",") if t.strip()]
    malos = [t for t in tipos if t not in TIPOS_MAPA]
    if malos:
        decir("Tipos no válidos: " + ", ".join(malos) + ". Use: " + ", ".join(TIPOS_MAPA))
        return 1
    pais = args.pais.upper()
    filtros = "".join(
        f'nwr[{f}](area.a);' for t in tipos for f in TIPOS_MAPA[t])
    consulta = (f'[out:json][timeout:60];'
                f'area["ISO3166-1"="{pais}"]->.p;'
                f'area["name"="{args.ciudad}"]["boundary"="administrative"](area.p)->.a;'
                f'({filtros});out center tags;')
    decir(f"Consultando OpenStreetMap: {', '.join(tipos)} en {args.ciudad} ({pais})…")
    datos = urllib.parse.urlencode({"data": consulta}).encode()
    req = urllib.request.Request(OVERPASS, data=datos, headers={"User-Agent": AGENTE})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            res = json.load(r)
    except Exception as e:
        decir("No pude consultar OpenStreetMap: " + str(e)[:120])
        decir("Pruebe de nuevo en unos minutos o con otra red.")
        return 1
    inv = {f: t for t, fs in TIPOS_MAPA.items() for f in fs}
    salida = []
    for el in res.get("elements", []):
        tg = el.get("tags", {})
        nombre = tg.get("name") or tg.get("brand") or ""
        if not nombre:
            continue
        seg = ""
        for f, t in inv.items():
            k, v = [x.strip('"') for x in f.split("=")]
            if tg.get(k) == v:
                seg = t
        calle = " ".join(x for x in [tg.get("addr:street", ""), tg.get("addr:housenumber", "")] if x)
        dirc = ", ".join(x for x in [calle, tg.get("addr:city", "")] if x)
        tel = tg.get("phone") or tg.get("contact:phone") or tg.get("contact:mobile") or ""
        tel = "; ".join(filter(None, (limpiar_tel(t, pais) for t in re.split(r"[;,/]", tel))))
        salida.append({
            "pais": pais, "ciudad": args.ciudad, "segmento": seg, "empresa": nombre,
            "web": tg.get("website") or tg.get("contact:website") or "",
            "correo": tg.get("email") or tg.get("contact:email") or "",
            "telefono": tel, "direccion": dirc,
            "fuente": "OpenStreetMap (ODbL)",
            "pagina_origen": f"https://www.openstreetmap.org/{el.get('type')}/{el.get('id')}",
            "fecha": hoy(), "notas": "",
        })
    decir(f"Encontré {len(salida)} lugares con nombre.")
    escribir(args.salida, salida)
    if salida:
        sem = os.path.splitext(args.salida)[0] + "_semillas.csv"
        con_web = [r for r in salida if r["web"]]
        with open(sem, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["url", "pais", "ciudad", "segmento", "empresa", "notas"])
            for r in con_web:
                w.writerow([r["web"], pais, args.ciudad, r["segmento"], r["empresa"], ""])
        decir(f"{len(con_web)} tienen sitio web: los dejé en {sem} para pasarlos por el modo web.")
    return 0


def clave(r):
    w = urllib.parse.urlparse(r.get("web", "")).netloc.replace("www.", "")
    return w or re.sub(r"\W+", "", (r.get("empresa", "") + r.get("ciudad", "")).lower())


def modo_unir(args):
    base = {}
    rutas = []
    for a in args.archivos:  # Windows no expande comodines como contactos_*.csv
        rutas += sorted(glob.glob(a)) or [a]
    rutas = [r for r in dict.fromkeys(rutas) if os.path.abspath(r) != os.path.abspath(args.salida)]
    for ruta in rutas:
        with open(ruta, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                k = clave(r)
                if k not in base:
                    base[k] = {c: r.get(c, "") for c in COLUMNAS}
                else:
                    for c in ("correo", "telefono", "direccion", "web", "segmento"):
                        a = set(filter(None, base[k][c].split("; ")))
                        a.update(filter(None, (r.get(c) or "").split("; ")))
                        base[k][c] = "; ".join(sorted(a))
    filas = list(base.values())
    filas.sort(key=lambda r: (r["pais"], r["ciudad"], r["segmento"], r["empresa"]))
    escribir(args.salida, filas)
    return 0


def escribir(ruta, filas):
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:  # con BOM para que Excel lea tildes
        w = csv.DictWriter(f, fieldnames=COLUMNAS, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)
    con = sum(1 for r in filas if r.get("correo") or r.get("telefono"))
    decir(f"\nListo: {len(filas)} filas ({con} con correo o teléfono) en {os.path.abspath(ruta)}")


def main():
    ap = argparse.ArgumentParser(description="Buscador de contactos públicos de empresas · Pentágono " + VERSION)
    sub = ap.add_subparsers(dest="modo")
    w = sub.add_parser("web", help="revisar los sitios de semillas.csv")
    w.add_argument("--semillas", default="semillas.csv")
    w.add_argument("--pais", default="", help="CL o EC si semillas.csv no trae la columna pais")
    w.add_argument("--salida", default="contactos_web.csv")
    m = sub.add_parser("mapa", help="buscar oficinas en OpenStreetMap")
    m.add_argument("--ciudad", required=True, help='nombre oficial, p. ej. "Valparaíso" o "Guayaquil"')
    m.add_argument("--pais", required=True, choices=["CL", "EC", "cl", "ec"])
    m.add_argument("--tipos", default="seguros,abogados,inmobiliarias,administradoras")
    m.add_argument("--salida", default="contactos_mapa.csv")
    u = sub.add_parser("unir", help="unir varios CSV y quitar repetidos")
    u.add_argument("archivos", nargs="+")
    u.add_argument("--salida", default="base_final.csv")
    args = ap.parse_args()
    if args.modo == "web":
        return modo_web(args)
    if args.modo == "mapa":
        return modo_mapa(args)
    if args.modo == "unir":
        return modo_unir(args)
    ap.print_help()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        decir("\nDetenido por el usuario. Lo ya revisado no se guardó en esta corrida.")
        sys.exit(1)

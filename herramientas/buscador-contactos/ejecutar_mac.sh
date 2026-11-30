#!/bin/bash
# Pentágono · Buscador de contactos (Mac y Linux)
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "No encontré Python 3. En Mac abra Terminal y escriba: xcode-select --install"
  echo "o instálelo desde https://www.python.org/downloads/"
  exit 1
fi
while true; do
  echo
  echo " ===== Pentágono · Buscador de contactos ====="
  echo "  1. Revisar los sitios de semillas.csv"
  echo "  2. Buscar oficinas en el mapa (OpenStreetMap)"
  echo "  3. Unir todos los CSV en base_final.csv"
  echo "  4. Salir"
  read -r -p "Elija una opción (1-4): " op
  case "$op" in
    1) python3 pentagono_contactos.py web --semillas semillas.csv --salida contactos_web.csv ;;
    2) read -r -p "Ciudad (por ejemplo Valparaíso, Concepción, Guayaquil, Manta): " ciudad
       read -r -p "País (CL o EC): " pais
       python3 pentagono_contactos.py mapa --ciudad "$ciudad" --pais "$pais" --salida "contactos_mapa_${ciudad// /_}.csv" ;;
    3) python3 pentagono_contactos.py unir contactos_*.csv --salida base_final.csv ;;
    4) exit 0 ;;
  esac
done

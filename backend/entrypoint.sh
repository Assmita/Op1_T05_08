#!/bin/bash
set -e
echo "Iniciando backend..."
# Ejecutamos la aplicación directamente. 
# La lógica de esperar a Postgres ya está en app.py
exec "$@"
#!/bin/bash

echo "Generando tráfico durante 2 minutos hacia http://localhost:5000..."

# Validamos que el backend responda antes de empezar
if ! curl -s http://localhost:5000/health > /dev/null; then
    echo "Error: El backend no responde en http://localhost:5000. Verifica el contenedor."
    exit 1
fi

for i in $(seq 1 120); do
    # 1. GET a las notas
    curl -s http://localhost:5000/api/notes > /dev/null
    
    # 2. GET a health check
    curl -s http://localhost:5000/health > /dev/null
    
    # 3. Cada 10 iteraciones, generamos una nueva nota (POST)
    if [ $((i % 10)) -eq 0 ]; then
        curl -s -X POST http://localhost:5000/api/notes \
          -H "Content-Type: application/json" \
          -d "{\"title\": \"Nota $i\", \"content\": \"Generada automáticamente por script\"}" \
          > /dev/null
    fi
    
    sleep 1
    echo -ne "  Progreso: $i/120 requests enviados...\r"
done

echo -e "\nTráfico generado con éxito."
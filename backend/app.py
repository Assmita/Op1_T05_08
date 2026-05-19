from flask import Flask, jsonify, request, Response
from flask_cors import CORS
from prometheus_client import (
    Counter, Histogram, Gauge,
    generate_latest, CONTENT_TYPE_LATEST
)
import psycopg2, os, datetime, time, sys

app = Flask(__name__)
CORS(app)
START_TIME = time.time()

# ── Métricas Prometheus ───────────────────────────────────
REQUEST_COUNT = Counter('app_requests_total', 'Total de requests HTTP', ['method', 'endpoint', 'status'])
REQUEST_LATENCY = Histogram('app_request_duration_seconds', 'Latencia de requests', ['endpoint'], buckets=[0.01, 0.05, 0.1, 0.5, 1.0])
NOTES_TOTAL = Gauge('app_notes_total', 'Cantidad total de notas')
DB_ERRORS = Counter('app_db_errors_total', 'Total de errores de conexión a DB')

# ── Helpers DB ────────────────────────────────────────────
def get_conn():
    return psycopg2.connect(
        host=os.getenv('DB_HOST', 'db'),
        port=os.getenv('DB_PORT', '5432'),
        dbname=os.getenv('DB_NAME', 'notesdb'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'postgres')
    )

def init_db():
    """Lógica de reintento para esperar a que Postgres esté listo"""
    retries = 15
    while retries > 0:
        try:
            print(f"Intentando conectar a la base de datos... (Intentos restantes: {retries})")
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS notes (
                    id SERIAL PRIMARY KEY,
                    title VARCHAR(200) NOT NULL,
                    content TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                )
            """)
            conn.commit()
            cur.close(); conn.close()
            print("¡Base de datos inicializada correctamente!")
            return
        except Exception as e:
            retries -= 1
            print(f"Postgres no disponible: {e}. Reintentando en 3s...")
            time.sleep(3)
    print("Error crítico: No se pudo conectar a la base de datos tras 15 intentos.")
    sys.exit(1)

# --- MODIFICACIÓN CLAVE: Se ejecuta al importar el módulo para Gunicorn ---
init_db()

# ── Middlewares ───────────────────────────────────────────
@app.before_request
def start_timer():
    request._start_time = time.time()

@app.after_request
def record_metrics(response):
    if request.path != '/metrics':
        latency = time.time() - getattr(request, '_start_time', time.time())
        REQUEST_COUNT.labels(request.method, request.path, response.status_code).inc()
        REQUEST_LATENCY.labels(request.path).observe(latency)
    return response

# ── Endpoints ─────────────────────────────────────────────
@app.route('/metrics')
def metrics():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM notes")
        NOTES_TOTAL.set(cur.fetchone()[0])
        cur.close(); conn.close()
    except Exception:
        DB_ERRORS.inc()
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

@app.route('/health')
def health():
    return jsonify({'status': 'ok', 'time': datetime.datetime.utcnow().isoformat()})

@app.route('/api/notes', methods=['GET'])
def get_notes():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute('SELECT id, title, content, created_at FROM notes ORDER BY created_at DESC')
        rows = cur.fetchall()
        cur.close(); conn.close()
        return jsonify([{'id': r[0], 'title': r[1], 'content': r[2], 'created_at': str(r[3])} for r in rows])
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/notes', methods=['POST'])
def create_note():
    data = request.get_json()
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute('INSERT INTO notes (title, content) VALUES (%s, %s) RETURNING id', (data['title'], data.get('content', '')))
        note_id = cur.fetchone()[0]
        conn.commit()
        cur.close(); conn.close()
        return jsonify({'id': note_id, 'message': 'nota creada'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/notes/<int:note_id>', methods=['DELETE'])
def delete_note(note_id):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute('DELETE FROM notes WHERE id = %s', (note_id,))
        conn.commit()
        cur.close(); conn.close()
        return jsonify({'message': 'nota eliminada'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
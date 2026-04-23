# Taller de Fortalezas Personales

Aplicación web en tiempo real para un taller de psicología sobre fortalezas personales con 15-25 participantes.

## Desarrollo local

```bash
pip install -r requirements.txt
python app.py
```

Abrir:
- Participantes: http://localhost:3000/
- Facilitador: http://localhost:3000/facilitador (contraseña: `admin`)

## Despliegue en Render

1. Subir el repositorio a GitHub.
2. En Render, crear un nuevo **Web Service** apuntando al repositorio.
3. Render detecta `render.yaml` automáticamente. Si no, usar:
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn --worker-class eventlet -w 1 --bind 0.0.0.0:$PORT app:app`
4. Variable de entorno opcional: `FACILITATOR_PASSWORD` (por defecto `admin`).

## Flujo de la dinámica

1. Participantes ingresan su nombre desde su móvil.
2. Facilitador divide los grupos (hasta 4, balanceados) y elige modo.
3. Cada grupo vota sus fortalezas (4 en corto, 6 en largo).
4. Facilitador presenta escenarios uno a uno.
5. Cada grupo vota qué fortaleza aplicar: 3 puntos si es nueva, 1 si ya se usó.
6. Puntaje final y ganador.

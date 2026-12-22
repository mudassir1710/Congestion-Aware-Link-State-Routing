FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY routing.py simulate.py metrics.py topology.py traffic.py run_campaign.py campaign_plan.py hotspot_metrics.py research_data.py /app/
COPY configs/evaluation_config.json /app/configs/evaluation_config.json
COPY backend /app/backend
EXPOSE 8080
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080}"]

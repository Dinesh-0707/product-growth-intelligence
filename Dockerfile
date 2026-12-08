# Serves the API or dashboard from artifacts built on the host by `python -m growth.pipeline`.
FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
# The last line (-e .) is skipped: the source is put on PYTHONPATH instead.
RUN grep -v '^-e' requirements.txt > runtime.txt && pip install --no-cache-dir -r runtime.txt
COPY src src
ENV PYTHONPATH=/app/src
COPY api api
COPY dashboard dashboard
COPY .streamlit .streamlit
COPY models models
RUN useradd --create-home app
USER app
EXPOSE 8000 8501
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

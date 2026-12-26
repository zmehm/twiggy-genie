FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TWIGGY_DB=/data/twiggy.sqlite3
WORKDIR /app
COPY requirements.lock.txt .
RUN pip install --no-cache-dir -r requirements.lock.txt
COPY pyproject.toml .
COPY twiggy ./twiggy
COPY 1797832421911-twiggy_genie_v1 ./1797832421911-twiggy_genie_v1
RUN pip install --no-cache-dir --no-deps . && mkdir -p /data
EXPOSE 8000
CMD ["python", "-m", "twiggy.serve"]

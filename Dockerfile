FROM python:3.12-slim
WORKDIR /app
COPY bot.py ./
RUN useradd --create-home bot && mkdir /data && chown bot /data
USER bot
ENV DB_PATH=/data/orders.db PYTHONUNBUFFERED=1
CMD ["python", "bot.py"]

# Используем официальный образ Playwright — в нём уже есть Chromium и все системные зависимости
FROM mcr.microsoft.com/playwright/python:v1.44.0-jammy

WORKDIR /app

# Копируем зависимости и устанавливаем
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Устанавливаем браузер (уже в образе, но обновляем)
RUN playwright install chromium --with-deps

# Копируем исходный код
COPY . .

# Render динамически присваивает PORT через env-переменную
ENV PORT=8001

# Healthcheck для Render — проверяет что сервис жив
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD curl -f http://localhost:${PORT}/health || exit 1

EXPOSE ${PORT}

# Запускаем через переменную PORT (Render требует это)
CMD uvicorn main:app --host 0.0.0.0 --port ${PORT}


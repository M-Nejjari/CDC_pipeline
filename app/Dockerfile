FROM python:3.12.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m -u 1001 app
COPY . .
USER app
ENTRYPOINT ["streamlit", "run"]
CMD ["boutique.py"]

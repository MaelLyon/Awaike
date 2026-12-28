# À construire depuis la racine du dépôt : docker build -f deploiement/Dockerfile -t awaike .
FROM python:3.13-slim
WORKDIR /source
COPY pyproject.toml README.md ./
COPY awaike awaike
COPY debat debat
COPY poc_taches poc_taches
RUN pip install --no-cache-dir '.[claude]' && rm -rf /source/* && useradd -m awaike && mkdir /donnees && chown awaike /donnees
USER awaike
WORKDIR /donnees
ENV AWAIKE_DOSSIER=/donnees OMP_NUM_THREADS=1 PYTHONUNBUFFERED=1
VOLUME /donnees
EXPOSE 8787
HEALTHCHECK --interval=30s --start-period=20s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/sante', timeout=3)"
CMD ["awaike", "saas", "--hote", "0.0.0.0"]

FROM python:3.13-slim
RUN pip install --no-cache-dir "Pillow>=10" "segno>=1.6" "pi-heif>=1.0; platform_machine in 'x86_64 aarch64'" && useradd --create-home --uid 1000 hub && mkdir /data && chown hub /data
WORKDIR /app
COPY homehub ./homehub
USER hub
ENV HOMEHUB_DATA=/data PYTHONDONTWRITEBYTECODE=1
VOLUME /data
EXPOSE 8090
CMD ["python", "-m", "homehub"]

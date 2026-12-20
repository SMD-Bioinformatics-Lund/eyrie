FROM python:3.11.13-bullseye

WORKDIR /app

COPY pyproject.toml .
RUN python -m pip install --upgrade pip --no-cache-dir

COPY eyrie/ ./eyrie/
RUN python -m pip install --no-cache-dir .[production]

RUN groupadd --gid 1000 worker && \
    useradd -g worker --uid 1000 --shell /usr/sbin/nologin --create-home worker && \
    chown -R worker:worker /app

USER worker

EXPOSE 5000

# Several worker processes, so a slow negative control comparison doesn't hold up other requests, and threads in
# each, so idle browser connections cannot block other requests. Set WEB_CONCURRENCY to change the number of workers.
ENV WEB_CONCURRENCY=2
CMD ["gunicorn", "--worker-class", "gthread", "--threads", "8", "--bind", "0.0.0.0:5000", "--access-logfile", "-", "--error-logfile", "-", "eyrie.wsgi:app"]

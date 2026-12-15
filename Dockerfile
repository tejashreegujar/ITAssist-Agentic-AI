FROM python:3.14-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /opt/itassist
COPY requirements.txt requirements-api.txt requirements-ui.txt requirements-hybrid.txt ./
RUN python -m pip install \
    -r requirements.txt \
    -r requirements-api.txt \
    -r requirements-ui.txt

ARG INSTALL_HYBRID=false

RUN if [ "$INSTALL_HYBRID" = "true" ]; then \
        python -m pip install "torch==2.15.0+cpu" \
        --index-url https://download.pytorch.org/whl/cpu && \
        python -m pip install -r requirements-hybrid.txt && \
        python -m pip check && \
        python -c "import torch; import sentence_transformers; assert torch.version.cuda is None; print('CPU-only Hybrid RAG validated')"; \
    fi
RUN groupadd --gid 10001 itassist && useradd --uid 10001 --gid 10001 --create-home itassist && mkdir -p data logs
COPY --chown=10001:10001 app/ app/
COPY --chown=10001:10001 scripts/ scripts/
COPY --chown=10001:10001 run_api.py run_dashboard.py run_itassist.py ./
COPY --chown=10001:10001 data/employees.json data/knowledge_base.json data/
COPY --chown=10001:10001 .streamlit/config.toml .streamlit/config.toml
RUN chown -R 10001:10001 data logs
USER 10001:10001
EXPOSE 8000 8501
ENV ITASSIST_BIND_HOST=0.0.0.0
CMD ["python", "run_api.py"]

FROM runtime AS test
COPY --chown=10001:10001 tests/ tests/
COPY --chown=10001:10001 pytest.ini ./
CMD ["python", "-m", "pytest", "tests", "-q", "--tb=short", "--import-mode=importlib"]

FROM runtime AS release

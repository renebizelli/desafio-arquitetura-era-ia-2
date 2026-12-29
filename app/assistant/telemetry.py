"""Traces da aplicação, exportados por OTLP/HTTP para o OpenTelemetry Collector.

A aplicação decide o que capturar (set_content). O Collector redige CPF e salário antes do Jaeger (otel/collector.yaml).
"""

from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from . import config

# Só development captura conteúdo. Um valor desconhecido de APP_ENV se comporta como production.
CAPTURE_CONTENT = config.APP_ENV == "development"

_tracer = trace.get_tracer("assistant")


def setup() -> None:
    resource = Resource.create({"service.name": config.OTEL_SERVICE_NAME,
                                "deployment.environment.name": config.APP_ENV})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=f"{config.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces")
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=1000))
    trace.set_tracer_provider(provider)


@contextmanager
def span(name: str, kind: trace.SpanKind = trace.SpanKind.INTERNAL):
    """Span de uma etapa. Um erro registra só o tipo: a mensagem de uma exceção pode trazer conteúdo."""
    with _tracer.start_as_current_span(name, kind=kind, record_exception=False,
                                       set_status_on_exception=False) as current:
        try:
            yield current
        except Exception as exc:
            current.set_attribute("error.type", type(exc).__name__)
            current.set_status(trace.StatusCode.ERROR)
            raise


def set_content(current: trace.Span, key: str, value: str) -> None:
    """Único caminho para gravar pergunta, mensagens ou resposta num span."""
    if CAPTURE_CONTENT:
        current.set_attribute(key, value)

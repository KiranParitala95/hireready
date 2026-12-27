"""The status screen: health and the service metrics, for an admin key."""

import streamlit as st

from ui import api_client
from ui.api_client import ApiClient, ApiError
from ui.components import cached, forget, show_error

ADMIN_KEY_FIELD = "admin_key"
HEALTH_CACHE = "status_health"
METRICS_CACHE = "status_metrics"
LOADED = "status_loaded"


def render(client: ApiClient) -> None:
    """Reads nothing until asked. All four tabs redraw on every interaction,
    so a tab that polled by itself would spend the caller's rate limit.
    """
    heading, refresh = st.columns([5, 1], vertical_alignment="bottom")
    heading.subheader("Service status")
    reader = admin_client(client)

    if refresh.button("Refresh"):
        forget(HEALTH_CACHE)
        forget(METRICS_CACHE)
        st.session_state[LOADED] = True

    if not st.session_state.get(LOADED):
        st.info("Press Refresh to read the service health and metrics.")
        return

    _health(client)
    st.divider()
    _metrics(reader)


def _health(client: ApiClient) -> None:
    try:
        health = cached(HEALTH_CACHE, client.health)
    except ApiError as error:
        show_error(error)
        return
    columns = st.columns(3)
    columns[0].metric("Status", health.get("status", "unknown"))
    columns[1].metric("Environment", health.get("environment", "unknown"))
    columns[2].metric("Version", health.get("version", "unknown"))
    st.caption(f"API: {client.base_url}")


def admin_client(client: ApiClient) -> ApiClient:
    """A second client, carrying the admin key instead of the ordinary one."""
    key = st.text_input(
        "Admin key",
        value=api_client.env_admin_key(),
        type="password",
        key=ADMIN_KEY_FIELD,
        help="Operational figures are admin only. Set ADMIN_API_KEYS in .env.",
    )
    return api_client.ApiClient(base_url=client.base_url, api_key=key)


def _metrics(reader: ApiClient) -> None:
    st.markdown("**Service metrics**")
    try:
        body = cached(METRICS_CACHE, reader.metrics)
    except ApiError as error:
        show_error(error)
        return

    requests = body.get("requests", {})
    st.caption(f"Total requests since start: {requests.get('total', 0)}")
    _latency_table(body.get("latency_ms", {}), requests.get("by_endpoint", {}))

    left, right = st.columns(2)
    with left:
        _counters("Guardrails", body.get("guardrails", {}))
    with right:
        _counters("Workflow", body.get("workflow", {}))
    _tokens(body.get("tokens", {}))


def _latency_table(latency: dict, by_endpoint: dict) -> None:
    if not latency:
        st.info("No requests have been measured yet.")
        return
    rows = [
        {
            "Endpoint": endpoint,
            "Calls": figures.get("count", 0),
            "Failed": sum(
                count
                for status_class, count in by_endpoint.get(endpoint, {}).items()
                if status_class in ("4xx", "5xx")
            ),
            "Avg ms": figures.get("avg", 0),
            "p50 ms": figures.get("p50", 0),
            "p95 ms": figures.get("p95", 0),
            "Max ms": figures.get("max", 0),
        }
        for endpoint, figures in latency.items()
    ]
    st.dataframe(rows, hide_index=True, width="stretch")


def _counters(title: str, counters: dict) -> None:
    st.markdown(f"**{title}**")
    if not counters:
        st.caption("Nothing recorded yet.")
        return
    for name, count in counters.items():
        st.write(f"{name.replace('_', ' ').capitalize()}: {count}")


def _tokens(tokens: dict) -> None:
    st.markdown("**Tokens used**")
    rows = [
        {
            "Agent": agent,
            "Input": figures.get("input", 0),
            "Output": figures.get("output", 0),
        }
        for agent, figures in tokens.items()
        if isinstance(figures, dict)
    ]
    if not rows:
        st.caption("No model calls yet.")
        return
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption(f"Total tokens: {tokens.get('total', 0)}")

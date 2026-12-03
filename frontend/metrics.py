"""Display current operational counts separately from held-out evaluation."""

import streamlit as st

from frontend.api_client import APIClient, APIError


def render_metrics(api: APIClient) -> None:
    st.button("Refresh metrics")
    try:
        with st.spinner("Loading metrics…"):
            metrics = api.metrics()
    except APIError as error:
        st.error(str(error))
        return

    st.subheader("Operational metrics")
    st.caption("Current document counts")
    total, ready = st.columns(2)
    total.metric("Total documents", f"{metrics.operational.documents_total:,}")
    ready.metric("Ready documents", f"{metrics.operational.documents_ready:,}")

    st.divider()
    st.subheader("Held-out experiments")
    st.caption(f"Synthetic evaluation · {metrics.experiments.held_out_cases:,} cases")

    st.markdown("**Retrieval**")
    if metrics.experiments.retrieval:
        st.dataframe(
            [result.model_dump() for result in metrics.experiments.retrieval],
            hide_index=True,
            column_config={
                "method": st.column_config.TextColumn("Method"),
                "recall_at_5": st.column_config.NumberColumn(
                    "Recall@5", format="percent"
                ),
                "mrr_at_5": st.column_config.NumberColumn("MRR@5", format="%.4f"),
                "p95_ms": st.column_config.NumberColumn(
                    "P95 latency (ms)", format="%.2f"
                ),
            },
        )
    else:
        st.info("No retrieval results are available.")

    st.markdown("**Generation**")
    generation = metrics.experiments.generation
    complete, support, latency = st.columns(3)
    complete.metric(
        "Complete cases",
        f"{generation.complete:,} / {generation.cases:,}",
        help="Includes correct abstentions.",
    )
    support.metric(
        "Citation support",
        f"{generation.citation_support:.1%}",
        help="Mean literal source support across cases with citations.",
    )
    latency.metric("QA P95 latency", f"{generation.p95_ms:,.2f} ms")

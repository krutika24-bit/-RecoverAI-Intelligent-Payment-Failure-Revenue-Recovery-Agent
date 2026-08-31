"""
RecoverAI merchant dashboard (Streamlit).

Run from project root (with the API running separately):
    streamlit run src/dashboard/app.py

Set RECOVERAI_API_URL and RECOVERAI_API_KEY env vars, or edit the
sidebar fields at runtime.
"""

import os

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="RecoverAI Dashboard", layout="wide")

DEFAULT_API_URL = os.getenv("RECOVERAI_API_URL", "http://localhost:8000")
DEFAULT_API_KEY = os.getenv("RECOVERAI_API_KEY", "change-me-local-dev-key")

st.sidebar.title("RecoverAI")
api_url = st.sidebar.text_input("API URL", DEFAULT_API_URL)
api_key = st.sidebar.text_input("API Key", DEFAULT_API_KEY, type="password")
headers = {"X-API-Key": api_key}

page = st.sidebar.radio("View", ["Overview", "Pending Human Review", "Transaction Detail"])


def api_get(path, **kwargs):
    try:
        r = requests.get(f"{api_url}{path}", headers=headers, timeout=10, **kwargs)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        st.error(f"API error calling {path}: {e}")
        return None


def api_post(path, json_body=None, **kwargs):
    try:
        r = requests.post(f"{api_url}{path}", headers=headers, json=json_body, timeout=10, **kwargs)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        st.error(f"API error calling {path}: {e}")
        return None


if page == "Overview":
    st.title("Revenue Recovery Overview")
    summary = api_get("/dashboard/summary")
    if summary:
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Transactions Processed", summary.get("total_events", 0))
        c2.metric("Pending Human Reviews", summary.get("pending_reviews", 0))
        by_action = summary.get("by_action_taken", {})
        c3.metric("Escalations to Human", by_action.get("escalate_to_human", 0))

        st.subheader("Actions Breakdown")
        if by_action:
            df = pd.DataFrame(list(by_action.items()), columns=["action", "count"])
            st.bar_chart(df.set_index("action"))
        else:
            st.info("No actions recorded yet — ingest some transactions first.")

    st.subheader("Ingest Transactions")
    uploaded = st.file_uploader("Upload a cleaned transactions CSV", type=["csv"])
    if uploaded and st.button("Run RecoverAI on this file"):
        files = {"file": (uploaded.name, uploaded.getvalue(), "text/csv")}
        try:
            r = requests.post(f"{api_url}/transactions/ingest", headers=headers, files=files, timeout=60)
            r.raise_for_status()
            st.success("Processed successfully.")
            st.json(r.json())
        except Exception as e:
            st.error(f"Ingest failed: {e}")

elif page == "Pending Human Review":
    st.title("Pending Human Review")
    data = api_get("/reviews/pending")
    if data and data.get("pending"):
        for item in data["pending"]:
            with st.expander(
                f"{item['transaction_id']}  ·  confidence {item['combined_confidence']:.2f}  ·  "
                f"{item['recommended_action']}"
            ):
                st.write("**Explanation:**", item.get("explanation_text"))
                st.write("**Guardrail reason:**", item.get("guardrail_reason"))
                st.write("**Combined confidence:**", item.get("combined_confidence"))
                col1, col2, col3 = st.columns([1, 1, 3])
                reviewer = col3.text_input("Reviewer name", value="ops_team", key=f"reviewer_{item['event_id']}")
                if col1.button("Approve", key=f"approve_{item['event_id']}"):
                    res = api_post(
                        f"/reviews/{item['event_id']}/approve",
                        json_body={"reviewed_by": reviewer, "notes": "Approved via dashboard"},
                    )
                    if res:
                        st.success("Approved and executed.")
                        st.rerun()
                if col2.button("Reject", key=f"reject_{item['event_id']}"):
                    res = api_post(
                        f"/reviews/{item['event_id']}/reject",
                        json_body={"reviewed_by": reviewer, "notes": "Rejected via dashboard"},
                    )
                    if res:
                        st.info("Rejected.")
                        st.rerun()
    else:
        st.info("No pending reviews right now.")

elif page == "Transaction Detail":
    st.title("Transaction Detail")
    txn_id = st.text_input("Transaction ID")
    if txn_id and st.button("Look up"):
        audit = api_get(f"/transactions/{txn_id}/audit")
        if audit:
            st.subheader("Audit Trail Timeline")
            for event in audit["events"]:
                st.markdown(
                    f"**{event['timestamp']}** — guardrail: `{event['guardrail_status']}`, "
                    f"action: `{event['action_taken']}`, confidence: {event['combined_confidence']}"
                )
                st.caption(event["explanation_text"])
                st.divider()

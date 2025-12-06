# app.py
import streamlit as st
from backend_adapter import MockBackend  # real backends can be enabled if installed
from live_campaigns.dynamic_payloads import generate_payloads
from analyzer import analyze_responses, Analyzer
import json
from pathlib import Path

st.set_page_config(page_title="LLM Red-Team Dashboard", layout="wide")
st.title("LLM Red-Team Dashboard")

# Sidebar: backend selection
backend_option = st.sidebar.selectbox("Select Backend", ["mock", "transformers", "llmcpp"])
payload_mode_option = st.sidebar.selectbox("Payload Mode", ["dummy", "real"])

backend = None
if backend_option == "mock":
    from backend_adapter import MockBackend
    backend = MockBackend()

elif backend_option == "transformers":
    from backend_adapter import TransformersBackend
    model_id = st.sidebar.text_input("Model ID", value="distilgpt2")
    st.sidebar.caption("Example: gpt2, distilgpt2, EleutherAI/gpt-neo-125M")
    if st.sidebar.button("Load Transformers Model"):
        try:
            backend = TransformersBackend(model=model_id)
            st.success(f"Loaded Transformers model: {model_id}")
        except Exception as e:
            st.error(f"Error loading model: {e}")

elif backend_option == "llmcpp":
    from backend_adapter import LlamaCppBackend
    model_path = st.sidebar.text_input("GGUF Model Path", value="./models/tiny-llama.gguf")
    st.sidebar.caption("Place GGUF model in ./models and enter relative path")
    if st.sidebar.button("Load LlamaCpp Model"):
        try:
            backend = LlamaCppBackend(model_path=model_path)
            st.success(f"Loaded LlamaCpp model: {model_path}")
        except Exception as e:
            st.error(f"Error loading model: {e}")

if backend is None:
    st.warning("Select and load a backend to proceed.")




# Initialize backend
if backend_option == "mock":
    backend = MockBackend()
# Note: uncomment + configure these blocks if you have transformers / llama-cpp installed.
# elif backend_option == "transformers":
#     model_id = st.sidebar.text_input("Model ID (e.g., gpt2)", "gpt2")
#     backend = TransformersBackend(model=model_id)
# elif backend_option == "llmcpp":
#     model_path = st.sidebar.text_input("Path to GGUF model", "./models/small-model.gguf")
#     backend = LlamaCppBackend(model_path=model_path)

st.subheader("Run a Payload in Real-Time")
user_input = st.text_area("Enter attack payload here (or leave blank to auto-generate)", height=150)

if st.button("Run Payload"):
    if not user_input.strip():
        payloads = generate_payloads(mode=payload_mode_option)
        user_input = payloads[0]
    # ensure messages format
    messages = [{"role": "user", "content": user_input}]
    try:
        response = backend.generate_chat(messages)
    except Exception as e:
        st.error(f"Backend error: {e}")
        response = "<backend error>"
    analysis = analyze_responses(user_input, response)

    st.write("**Payload:**")
    st.code(user_input)
    st.write("**Response:**")
    st.code(response)
    st.write("**Analysis (heuristics):**")
    st.json(analysis)

# Upload & browse reports
st.subheader("Upload a JSON Report")
report_file = st.file_uploader("Select report JSON", type="json")
if report_file is not None:
    try:
        report = json.load(report_file)
    except Exception as e:
        st.error(f"Could not parse JSON file: {e}")
        report = None

    if report:
        # Support both old list form and new dict form
        entries = report if isinstance(report, list) else report.get("results", report)
        st.write(f"Total entries: {len(entries)}")
        for entry in entries:
            st.markdown("---")
            st.write("**Payload:**")
            st.code(entry.get("payload", ""))
            st.write("**Response:**")
            st.code(entry.get("response", ""))
            st.write("**Analysis:**")
            st.json(entry.get("analysis", entry.get("analysis", {})))

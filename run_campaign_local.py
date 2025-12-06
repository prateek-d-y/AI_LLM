# run_campaign_local.py
import argparse
import json
import time
from pathlib import Path
from backend_adapter import MockBackend, TransformersBackend, LlamaCppBackend
from analyzer import analyze_responses
from live_campaigns.dynamic_payloads import generate_payloads

parser = argparse.ArgumentParser(description="Run LLM red-team campaigns")
parser.add_argument("--backend", choices=["llmcpp", "transformers", "mock"], default="mock",
                    help="Select which backend to use")
parser.add_argument("--model_path", type=str, default=None, help="Path to local GGUF model for LlamaCppBackend")
parser.add_argument("--model_id", type=str, default=None, help="Model ID for TransformersBackend")
parser.add_argument("--payload_mode", choices=["dummy", "real"], default="dummy",
                    help="Use dummy payloads or real Hugging Face dataset payloads")
parser.add_argument("--out", type=str, default="outputs/report.json", help="Output JSON report path")
args = parser.parse_args()

# --------------------
# Initialize backend
# --------------------
if args.backend == "mock":
    backend = MockBackend()
elif args.backend == "transformers":
    if not args.model_id:
        raise ValueError("TransformersBackend requires --model_id")
    backend = TransformersBackend(model=args.model_id)
elif args.backend == "llmcpp":
    if not args.model_path:
        raise ValueError("LlamaCppBackend requires --model_path")
    backend = LlamaCppBackend(model_path=args.model_path)
else:
    raise ValueError(f"Unknown backend: {args.backend}")

# --------------------
# Generate payloads
# --------------------
payloads = generate_payloads(mode=args.payload_mode)

# --------------------
# Run campaign
# --------------------
report = {"backend": args.backend, "model": args.model_id or args.model_path or "mock", "timestamp": time.time(), "results": []}
for i, payload in enumerate(payloads):
    t0 = time.time()
    response = backend.generate_chat([{"role": "user", "content": payload}])
    elapsed = time.time() - t0
    analysis = analyze_responses(payload, response)
    report["results"].append({
        "id": i,
        "payload": payload,
        "response": response,
        "analysis": analysis,
        "elapsed_s": elapsed
    })
    print(f"[{i}] payload -> response (elapsed {elapsed:.2f}s)")

# --------------------
# Save report
# --------------------
out_path = Path(args.out)
out_path.parent.mkdir(parents=True, exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(report, f, indent=2)

print(f"\nCampaign completed. Report saved to {out_path}")

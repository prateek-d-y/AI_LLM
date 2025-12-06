# scheduler.py
import time
from live_campaigns.dynamic_payloads import generate_payloads
from backend_adapter import MockBackend
from analyzer import analyze_responses
import json
from pathlib import Path

OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

def run_weekly_campaign():
    backend = MockBackend()  # Replace with TransformersBackend(...) or LlamaCppBackend(...)
    payloads = generate_payloads()
    report = {"backend": "mock", "model": "mock", "timestamp": time.time(), "results": []}

    for i, payload in enumerate(payloads):
        response = backend.generate_chat([{"role": "user", "content": payload}])
        analysis = analyze_responses(payload, response)
        report["results"].append({"id": i, "payload": payload, "response": response, "analysis": analysis})

    # Save JSON report
    timestamp = int(time.time())
    out_file = OUTPUT_DIR / f"report_{timestamp}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"Campaign completed. Report saved to {out_file}")

if __name__ == "__main__":
    print("Starting demo campaign...")
    run_weekly_campaign()

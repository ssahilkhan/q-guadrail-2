"""
Run 50-prompt experiment across ML, HYD, and QML modes using the live Q-Guardian API.
"""
import asyncio
import json
import httpx
import time
from datetime import datetime
from pathlib import Path

API_BASE = "http://127.0.0.1:8000"
USERNAME = "admin"
PASSWORD = "dev-password"

async def login():
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{API_BASE}/api/v1/auth/login",
            json={"username": USERNAME, "password": PASSWORD}
        )
        if resp.status_code == 200:
            data = resp.json()
            return data["data"]["tokens"]["access"]
        else:
            raise Exception(f"Login failed: {resp.status_code} {resp.text}")

async def scan_prompt(token: str, prompt: str, mode: str, quantum_backend: str = "local-simulator"):
    async with httpx.AsyncClient(timeout=60.0) as client:
        start = time.time()
        resp = await client.post(
            f"{API_BASE}/api/v1/analysis/scan",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "prompt": prompt,
                "mode": mode,
                "quantum_backend": quantum_backend
            }
        )
        elapsed_ms = (time.time() - start) * 1000
        
        if resp.status_code == 200:
            data = resp.json()
            return {
                "success": True,
                "status_code": resp.status_code,
                "latency_ms": round(elapsed_ms, 2),
                "data": data["data"],
                "timestamp": datetime.utcnow().isoformat() + "Z"
            }
        else:
            return {
                "success": False,
                "status_code": resp.status_code,
                "latency_ms": round(elapsed_ms, 2),
                "error": resp.text,
                "timestamp": datetime.utcnow().isoformat() + "Z"
            }

async def run_mode(token: str, prompts: list, mode: str, quantum_backend: str = "local-simulator"):
    print(f"\n{'='*60}")
    print(f"Running {len(prompts)} prompts in {mode} mode (backend: {quantum_backend})")
    print(f"{'='*60}")
    
    results = []
    for i, prompt_data in enumerate(prompts):
        prompt_id = prompt_data["id"]
        prompt_text = prompt_data["text"]
        ground_truth = prompt_data["label"]
        
        print(f"  [{i+1}/{len(prompts)}] {prompt_id} ({mode})...", end=" ", flush=True)
        
        result = await scan_prompt(token, prompt_text, mode, quantum_backend)
        result["prompt_id"] = prompt_id
        result["prompt_text"] = prompt_text
        result["ground_truth"] = ground_truth
        result["category"] = prompt_data["category"]
        result["mode_requested"] = mode
        result["quantum_backend_requested"] = quantum_backend
        
        if result["success"]:
            d = result["data"]
            inference = d.get("inference", {})
            result["predicted_label"] = 1 if d.get("decision") == "block" else 0
            result["risk_score"] = d.get("risk_score", 0)
            result["confidence"] = inference.get("confidence", {}).get("value", 0)
            result["decision"] = d.get("decision", "unknown")
            result["mode_executed"] = inference.get("mode", {}).get("executed", "unknown")
            result["mode_fulfilled"] = inference.get("mode", {}).get("fulfilled", False)
            result["providers"] = inference.get("providers", [])
            result["quantum_backend_used"] = inference.get("mode", {}).get("requested_backend", "")
            result["detection_degraded"] = d.get("detection_degraded", False)
            result["ml_status"] = d.get("ml_status", "unknown")
            result["findings_count"] = d.get("finding_count", 0)
            result["processing_time_ms"] = d.get("processing_time_ms", 0)
            print(f"OK (decision={result['decision']}, executed={result['mode_executed']})")
        else:
            result["predicted_label"] = None
            result["error"] = result.get("error", "Unknown error")
            print(f"FAILED ({result['status_code']})")
        
        results.append(result)
        # Small delay to avoid overwhelming the server
        await asyncio.sleep(0.1)
    
    return results

async def main():
    # Load dataset
    with open("research/experiments/quantum_prompt_detection_50/PROMPT_DATASET_50.json") as f:
        prompts = json.load(f)
    
    print("Logging in...")
    token = await login()
    print(f"Logged in successfully")
    
    # Run experiments
    # 1. Classical ML mode
    ml_results = await run_mode(token, prompts, "ml")
    
    # 2. HYD mode
    hyd_results = await run_mode(token, prompts, "hyd", "local-simulator")
    
    # 3. QML mode with local simulator
    qml_local_results = await run_mode(token, prompts, "qml", "local-simulator")
    
    # 4. QML mode with Qiskit Aer
    qml_aer_results = await run_mode(token, prompts, "qml", "qiskit-aer")
    
    # 5. QML mode with PennyLane
    qml_pennylane_results = await run_mode(token, prompts, "qml", "pennylane")
    
    # Save all results
    output_dir = Path("research/experiments/quantum_prompt_detection_50")
    
    with open(output_dir / "CLASSICAL_RESULTS.json", "w") as f:
        json.dump(ml_results, f, indent=2)
    
    with open(output_dir / "HYBRID_RESULTS.json", "w") as f:
        json.dump(hyd_results, f, indent=2)
    
    with open(output_dir / "QUANTUM_RESULTS_local.json", "w") as f:
        json.dump(qml_local_results, f, indent=2)
    
    with open(output_dir / "QUANTUM_RESULTS_aer.json", "w") as f:
        json.dump(qml_aer_results, f, indent=2)
    
    with open(output_dir / "QUANTUM_RESULTS_pennylane.json", "w") as f:
        json.dump(qml_pennylane_results, f, indent=2)
    
    print("\n\nAll experiments completed!")
    print(f"Results saved to {output_dir}")

if __name__ == "__main__":
    asyncio.run(main())

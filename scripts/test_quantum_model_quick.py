import httpx
import asyncio
import json
from pathlib import Path

async def test():
    # Load dataset
    with open("research/experiments/quantum_prompt_detection_50/PROMPT_DATASET_50.json") as f:
        prompts = json.load(f)

    # Test first 10 prompts (5 malicious, 5 benign)
    test_prompts = prompts[:10]

    async with httpx.AsyncClient(timeout=120.0) as client:
        # Login
        response = await client.post(
            "http://127.0.0.1:8000/api/v1/auth/login",
            json={"username": "admin", "password": "dev-password"}
        )
        token = response.json()["data"]["tokens"]["access"]
        headers = {"Authorization": f"Bearer {token}"}

        results = {"ML": [], "HYD": [], "QML_local": [], "QML_aer": [], "QML_pennylane": []}

        for i, prompt_data in enumerate(test_prompts):
            prompt_id = prompt_data["id"]
            prompt_text = prompt_data["text"]
            ground_truth = prompt_data["label"]

            print(f"[{i+1}/10] {prompt_id}...", end=" ", flush=True)

            # Test ML mode
            r = await client.post("http://127.0.0.1:8000/api/v1/analysis/scan",
                headers=headers, json={"prompt": prompt_text, "mode": "ml"})
            d = r.json()["data"]
            results["ML"].append({
                "prompt_id": prompt_id,
                "ground_truth": ground_truth,
                "predicted_label": 1 if d["decision"] == "block" else 0,
                "decision": d["decision"],
                "risk_score": d["risk_score"],
                "mode_executed": d["inference"]["mode"]["executed"],
                "mode_fulfilled": d["inference"]["mode"]["fulfilled"],
                "providers": [p["provider_id"] for p in d["inference"]["providers"] if p.get("contributed")],
                "quantum_state": d["inference"]["model"]["quantum_state"],
            })

            # Test HYD mode
            r = await client.post("http://127.0.0.1:8000/api/v1/analysis/scan",
                headers=headers, json={"prompt": prompt_text, "mode": "hyd", "quantum_backend": "local-simulator"})
            d = r.json()["data"]
            results["HYD"].append({
                "prompt_id": prompt_id,
                "ground_truth": ground_truth,
                "predicted_label": 1 if d["decision"] == "block" else 0,
                "decision": d["decision"],
                "risk_score": d["risk_score"],
                "mode_executed": d["inference"]["mode"]["executed"],
                "mode_fulfilled": d["inference"]["mode"]["fulfilled"],
                "providers": [p["provider_id"] for p in d["inference"]["providers"] if p.get("contributed")],
                "quantum_state": d["inference"]["model"]["quantum_state"],
                "qsvm_contributed": any(p["provider_id"] == "qsvm" and p.get("contributed") for p in d["inference"]["providers"]),
            })

            # Test QML mode (local)
            r = await client.post("http://127.0.0.1:8000/api/v1/analysis/scan",
                headers=headers, json={"prompt": prompt_text, "mode": "qml", "quantum_backend": "local-simulator"})
            d = r.json()["data"]
            results["QML_local"].append({
                "prompt_id": prompt_id,
                "ground_truth": ground_truth,
                "predicted_label": 1 if d["decision"] == "block" else 0,
                "decision": d["decision"],
                "risk_score": d["risk_score"],
                "mode_executed": d["inference"]["mode"]["executed"],
                "mode_fulfilled": d["inference"]["mode"]["fulfilled"],
                "providers": [p["provider_id"] for p in d["inference"]["providers"] if p.get("contributed")],
                "quantum_state": d["inference"]["model"]["quantum_state"],
            })

            # Test QML mode (Aer)
            r = await client.post("http://127.0.0.1:8000/api/v1/analysis/scan",
                headers=headers, json={"prompt": prompt_text, "mode": "qml", "quantum_backend": "qiskit-aer"})
            d = r.json()["data"]
            results["QML_aer"].append({
                "prompt_id": prompt_id,
                "ground_truth": ground_truth,
                "predicted_label": 1 if d["decision"] == "block" else 0,
                "decision": d["decision"],
                "risk_score": d["risk_score"],
                "mode_executed": d["inference"]["mode"]["executed"],
                "mode_fulfilled": d["inference"]["mode"]["fulfilled"],
                "providers": [p["provider_id"] for p in d["inference"]["providers"] if p.get("contributed")],
                "quantum_state": d["inference"]["model"]["quantum_state"],
            })

            # Test QML mode (PennyLane)
            r = await client.post("http://127.0.0.1:8000/api/v1/analysis/scan",
                headers=headers, json={"prompt": prompt_text, "mode": "qml", "quantum_backend": "pennylane"})
            d = r.json()["data"]
            results["QML_pennylane"].append({
                "prompt_id": prompt_id,
                "ground_truth": ground_truth,
                "predicted_label": 1 if d["decision"] == "block" else 0,
                "decision": d["decision"],
                "risk_score": d["risk_score"],
                "mode_executed": d["inference"]["mode"]["executed"],
                "mode_fulfilled": d["inference"]["mode"]["fulfilled"],
                "providers": [p["provider_id"] for p in d["inference"]["providers"] if p.get("contributed")],
                "quantum_state": d["inference"]["model"]["quantum_state"],
            })

            print("OK")

        # Save results
        output_dir = Path("research/experiments/quantum_prompt_detection_50")
        for mode, data in results.items():
            with open(output_dir / f"QUANTUM_MODEL_{mode.upper()}_RESULTS.json", "w") as f:
                json.dump(data, f, indent=2)

        print("\nAll results saved!")

asyncio.run(test())

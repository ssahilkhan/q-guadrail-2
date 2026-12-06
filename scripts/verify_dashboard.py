import asyncio
from q_guardian.api.services.analysis import get_analysis_service
from q_guardian.database.client import get_db_client

async def verify_dashboard():
    client = get_db_client()
    await client.connect()
    svc = get_analysis_service()
    
    summary = await svc.summary()
    print('=== Dashboard Summary ===')
    print(f'Total stored: {summary["history"]["total_stored"]}')
    print(f'Displayed: {summary["history"]["displayed"]}')
    print(f'Decisions: {summary["history"]}')
    
    history = await svc.history()
    print(f'\nHistory count: {len(history)}')
    if history:
        print(f'First record: decision={history[0].get("decision")}, analysis_id={history[0].get("analysis_id")}')
    
    if history:
        first_id = history[0].get('analysis_id')
        record = await svc.get(first_id)
        print(f'\nGet by ID ({first_id}): {record is not None}')
    
    models = svc.models_status()
    print(f'\nML Active: {models["ml"]["active"]}')
    print(f'ML Config Enabled: {models["ml"]["config"]["enabled"]}')
    print(f'Quantum Active: {models["quantum"]["active"]}')
    print(f'Quantum scan backends: {[b["id"] for b in models["quantum"]["scan_backends"]]}')
    print(f'Fusion strategies: {models["quantum"]["fusion_strategies"]}')
    
    components = svc.components()
    print(f'\nComponents: {len(components)}')
    for c in components:
        print(f'  {c["id"]}: {c["status"]} - {c["detail"][:60]}...')
    
    await client.disconnect()

asyncio.run(verify_dashboard())
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

async def check_extra():
    client1 = AsyncIOMotorClient('mongodb://localhost:27017', serverSelectionTimeoutMS=5000)
    client2 = AsyncIOMotorClient('mongodb://localhost:27117', serverSelectionTimeoutMS=5000)
    
    try:
        ids1 = set()
        async for doc in client1['q_guardian']['analysis_history'].find({}, {'analysis_id': 1}):
            ids1.add(doc.get('analysis_id'))
        
        ids2 = set()
        async for doc in client2['q_guardian']['analysis_history'].find({}, {'analysis_id': 1}):
            ids2.add(doc.get('analysis_id'))
        
        extra = ids2 - ids1
        print('Extra IDs in new DB:', extra)
        
        for eid in extra:
            doc = await client2['q_guardian']['analysis_history'].find_one({'analysis_id': eid})
            print(f'  {eid}: decision={doc.get("decision")}, created_at={doc.get("created_at")}')
    finally:
        client1.close()
        client2.close()

asyncio.run(check_extra())
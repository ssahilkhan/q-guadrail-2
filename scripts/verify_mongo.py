import asyncio
from motor.motor_asyncio import AsyncIOMotorClient

async def deep_verify():
    client1 = AsyncIOMotorClient('mongodb://localhost:27017', serverSelectionTimeoutMS=5000)
    client2 = AsyncIOMotorClient('mongodb://localhost:27117', serverSelectionTimeoutMS=5000)
    
    try:
        ids1 = set()
        async for doc in client1['q_guardian']['analysis_history'].find({}, {'analysis_id': 1}):
            ids1.add(doc.get('analysis_id'))
        
        ids2 = set()
        async for doc in client2['q_guardian']['analysis_history'].find({}, {'analysis_id': 1}):
            ids2.add(doc.get('analysis_id'))
        
        print(f'Old DB unique IDs: {len(ids1)}')
        print(f'New DB unique IDs: {len(ids2)}')
        print(f'IDs match: {ids1 == ids2}')
        print(f'Missing in new: {len(ids1 - ids2)}')
        print(f'Extra in new: {len(ids2 - ids1)}')
        
        # Check for duplicates in new DB
        pipeline = [
            {'$group': {'_id': '$analysis_id', 'count': {'$sum': 1}}},
            {'$match': {'count': {'$gt': 1}}}
        ]
        duplicates = []
        async for doc in client2['q_guardian']['analysis_history'].aggregate(pipeline):
            duplicates.append(doc)
        print(f'Duplicates in new DB: {len(duplicates)}')
        
        # Check indexes
        indexes = await client2['q_guardian']['analysis_history'].index_information()
        print(f'Indexes in new DB: {list(indexes.keys())}')
        
    finally:
        client1.close()
        client2.close()

asyncio.run(deep_verify())
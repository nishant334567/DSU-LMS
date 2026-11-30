import os
from pymongo import AsyncMongoClient

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "my_database")

# Create a single global client instance (manages connection pooling automatically)
client = AsyncMongoClient(MONGO_URI)
db = client[DB_NAME]

# Dependency to inject into routes
async def get_db():
    return db

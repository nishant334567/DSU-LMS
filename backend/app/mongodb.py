import os
from pathlib import Path

from dotenv import load_dotenv
from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import AsyncMongoClient, MongoClient

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "DSU-LMS")

client = AsyncMongoClient(MONGODB_URI)
db = client[DB_NAME]


def create_checkpoint_saver() -> tuple[MongoClient, MongoDBSaver]:
    checkpoint_client = MongoClient(MONGODB_URI)
    return checkpoint_client, MongoDBSaver(checkpoint_client, DB_NAME)


async def get_db():
    return db

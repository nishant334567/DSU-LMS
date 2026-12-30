"""MongoDB connection shared by the app, and the quiz graph's checkpoint store."""

import os

from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import AsyncMongoClient, MongoClient

import app.config  # noqa: F401  (loads .env)

MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "DSU-LMS")

client = AsyncMongoClient(MONGODB_URI)
db = client[DB_NAME]


def create_checkpoint_saver() -> tuple[MongoClient, MongoDBSaver]:
    """Return a synchronous client and the checkpoint saver using it; the caller closes the client."""
    checkpoint_client = MongoClient(MONGODB_URI)
    return checkpoint_client, MongoDBSaver(checkpoint_client, DB_NAME)

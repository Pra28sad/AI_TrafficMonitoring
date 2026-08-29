import os
from typing import Optional, Any

try:
    from pymongo import MongoClient
except ImportError:
    MongoClient = None

def get_mongo_collection(uri: str, db_name: str, collection_name: str) -> Optional[Any]:
    """
    Connects to MongoDB using pymongo and returns the requested collection.
    Returns None if connection fails or pymongo is not installed.
    """
    if MongoClient is None:
        print("pymongo is not installed. MongoDB connection disabled.")
        return None

    if not uri or not db_name or not collection_name:
        print("MongoDB connection details missing from configuration.")
        return None

    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=2000)
        # Check connection by pinging
        client.admin.command('ping')
        db = client[db_name]
        collection = db[collection_name]
        return collection
    except Exception as e:
        print(f"Failed to connect to MongoDB at {uri}: {e}")
        return None

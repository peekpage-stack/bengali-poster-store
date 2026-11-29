"""
MongoDB Connection Module
-------------------------
Manages connection pooling to MongoDB Atlas (or local MongoDB) using PyMongo.
This keeps administrator authentication data and security audit logs isolated
from the main PostgreSQL e-commerce database.
"""

import pymongo
from django.conf import settings

# Module-level variable for client reuse across requests
_mongo_client = None

def get_mongo_client():
    """
    Initializes and returns a singleton PyMongo MongoClient instance.
    Uses MONGO_URI defined in settings.py (sourced from .env).
    """
    global _mongo_client
    if _mongo_client is None:
        mongo_options = {}
        if settings.MONGO_TLS:
            mongo_options['tls'] = True
        _mongo_client = pymongo.MongoClient(
            settings.MONGO_URI,
            serverSelectionTimeoutMS=settings.MONGO_CONNECT_TIMEOUT_MS,
            connectTimeoutMS=settings.MONGO_CONNECT_TIMEOUT_MS,
            **mongo_options,
        )
    return _mongo_client

def get_mongo_db():
    """
    Returns the designated admin database instance (e.g., 'admin_portal_db').
    """
    client = get_mongo_client()
    return client[settings.MONGO_DB_NAME]

def get_admin_collection():
    """
    Returns the collection storing administrative user credentials:
    Document schema:
    {
        "_id": ObjectId(...),
        "username": "admin",
        "password": "<bcrypt_hash>",
        "role": "admin",
        "created_at": ISODate(...)
    }
    """
    db = get_mongo_db()
    return db['admin_users']

def get_admin_logs_collection():
    """
    Returns the collection storing security audit logs (logins, catalog edits, etc.):
    Document schema:
    {
        "_id": ObjectId(...),
        "admin": "admin",
        "action": "LOGIN",
        "ip": "127.0.0.1",
        "timestamp": ISODate(...)
    }
    """
    db = get_mongo_db()
    return db['admin_audit_logs']

def get_roles_collection():
    """Returns configurable administrator roles and permission assignments."""
    db = get_mongo_db()
    return db['admin_roles']
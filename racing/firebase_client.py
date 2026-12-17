import os
from pathlib import Path

from django.conf import settings

_firebase_app = None
_firestore_client = None


def _resolve_credentials_path():
    env_path = os.environ.get('FIREBASE_CREDENTIALS_PATH') or getattr(settings, 'FIREBASE_CREDENTIALS_PATH', '')
    if env_path:
        path = Path(env_path)
        if not path.is_absolute():
            path = Path(settings.BASE_DIR) / path
        return path
    return Path(settings.BASE_DIR) / 'secrets' / 'firebase-service-account.json'


def get_firestore_client():
    """Initialize Firebase Admin SDK lazily and return a Firestore client."""
    global _firebase_app, _firestore_client
    if _firestore_client is not None:
        return _firestore_client

    import firebase_admin
    from firebase_admin import credentials, firestore

    cred_path = _resolve_credentials_path()
    if not cred_path.exists():
        raise FileNotFoundError(
            f'Firebase service account JSON not found at: {cred_path}. '
            'Place your service account JSON there or set FIREBASE_CREDENTIALS_PATH in .env.'
        )

    if not firebase_admin._apps:
        cred = credentials.Certificate(str(cred_path))
        _firebase_app = firebase_admin.initialize_app(cred)
    else:
        _firebase_app = firebase_admin.get_app()

    _firestore_client = firestore.client(_firebase_app)
    return _firestore_client

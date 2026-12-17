import json
import firebase_admin
from firebase_admin import credentials, firestore

# Firebase connection
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)

db = firestore.client()

# Read Django database export
with open("firebase_data.json", "r", encoding="utf-8") as f:
    data = json.load(f)

# Upload records
for item in data:
    collection = item["model"].replace(".", "_")
    doc_id = str(item["pk"])
    fields = item["fields"]

    db.collection(collection).document(doc_id).set(fields)

print("All data uploaded successfully!")
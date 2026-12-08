from hw3.agent.documents import load_documents
from hw3.agent.security import inspect_documents


documents = [
    document
    for document in load_documents()
    if document["status"] == "current"
]

accepted, rejected = inspect_documents(documents)

print(f"Total documents: {len(documents)}")
print(f"Accepted: {len(accepted)}")
print(f"Rejected: {len(rejected)}")

for document in rejected:
    print()
    print(f"Document: {document['document_id']}")
    print(f"Title: {document['title']}")
    print(f"Matches: {document['security_matches']}")
    print(f"Text: {document['text']}")
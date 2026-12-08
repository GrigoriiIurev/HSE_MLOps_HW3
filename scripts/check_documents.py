from hw3.agent.documents import load_documents, build_chunks


documents = load_documents()
chunks = build_chunks(documents)

current = [
    chunk
    for chunk in chunks
    if chunk["status"] == "current"
]

obsolete = [
    chunk
    for chunk in chunks
    if chunk["status"] == "obsolete"
]

chunk_ids = {chunk["chunk_id"] for chunk in chunks}

print("Documents:", len(documents))
print("Chunks:", len(chunks))
print("Current chunks:", len(current))
print("Obsolete chunks:", len(obsolete))
print("Unique chunk IDs:", len(chunk_ids))

assert len(documents) == 27
assert len(chunk_ids) == len(chunks)
assert chunks == build_chunks(documents)

print("Chunking test passed")
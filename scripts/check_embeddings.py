import numpy as np

from hw3.agent.embeddings import embed_documents, embed_query


documents = [
    "Максимальный размер загружаемого файла",
    "Восстановление пароля пользователя",
    "Создание обращения в техническую поддержку",
]

query = "Какой объём файла можно загрузить?"

document_embeddings = np.array(embed_documents(documents))
query_embedding = np.array(embed_query(query))

scores = document_embeddings @ query_embedding

print("Documents shape:", document_embeddings.shape)
print("Query shape:", query_embedding.shape)

for document, score in zip(documents, scores):
    print(f"{score:.4f} | {document}")

assert document_embeddings.shape == (3, 384)
assert query_embedding.shape == (384,)
assert np.argmax(scores) == 0

print("Embedding test passed")
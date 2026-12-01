import hashlib
import re
from pathlib import Path

import httpx2
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from app_config import (
    EMBEDDING_MODEL,
    PROXYAPI_API_KEY,
    PROXYAPI_BASE_URL,
    QDRANT_COLLECTION,
    QDRANT_API_KEY,
    QDRANT_URL,
)
from openai import OpenAI

client = OpenAI(
    api_key=PROXYAPI_API_KEY,
    base_url=PROXYAPI_BASE_URL,
    timeout=20.0,
    max_retries=0,
    http_client=httpx2.Client(trust_env=False),
)

qdrant = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
EMBEDDING_BATCH_SIZE = 32
KNOWLEDGE_BASE_PATH = Path(__file__).resolve().parent / "knowledge_base"


def chunk_markdown(text: str, chunk_size: int = 1000, overlap: int = 150):
    chunks = []
    start = 0

    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        start += chunk_size - overlap

    return chunks


def get_embedding(text: str):
    return get_embeddings([text])[0]


def get_embeddings(texts: list[str]) -> list[list[float]]:
    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=texts,
    )

    embeddings = [
        item.embedding for item in sorted(response.data, key=lambda item: item.index)
    ]
    if len(embeddings) != len(texts):
        raise RuntimeError("Embedding API вернул неожиданное количество векторов")
    return embeddings


def ensure_collection(dimension: int):
    if not qdrant.collection_exists(QDRANT_COLLECTION):
        qdrant.create_collection(
            collection_name=QDRANT_COLLECTION,
            vectors_config=VectorParams(
                size=dimension,
                distance=Distance.COSINE,
            ),
        )


def _matching_source(query: str) -> str | None:
    query_tokens = set(
        re.findall(r"[a-zа-яё0-9]+", query.casefold().replace("ё", "е"))
    )
    if not query_tokens or not KNOWLEDGE_BASE_PATH.is_dir():
        return None

    matches = []
    for path in KNOWLEDGE_BASE_PATH.iterdir():
        if not path.is_file():
            continue

        for alias in path.stem.split(","):
            alias_tokens = re.findall(
                r"[a-zа-яё0-9]+", alias.casefold().replace("ё", "е")
            )
            if alias_tokens and all(
                any(
                    query_token.startswith(token[: min(5, len(token))])
                    for query_token in query_tokens
                )
                for token in alias_tokens
            ):
                matches.append(
                    (len(alias_tokens), sum(map(len, alias_tokens)), path.name)
                )

    if not matches:
        return None

    best_score = max((word_count, token_length) for word_count, token_length, _ in matches)
    best_sources = {
        source
        for word_count, token_length, source in matches
        if (word_count, token_length) == best_score
    }
    return best_sources.pop() if len(best_sources) == 1 else None


def ingest_documents(folder: str = "knowledge_base"):
    files = sorted(
        file
        for file in Path(folder).glob("*")
        if file.is_file() and (file.suffix.lower() == ".md" or not file.suffix)
    )

    if not files:
        raise ValueError(
            "В папке knowledge_base нет текстовых файлов с расширением .md или без расширения"
        )

    chunks = []
    for file in files:
        text = file.read_text(encoding="utf-8")
        chunks.extend(
            (file, index, chunk)
            for index, chunk in enumerate(chunk_markdown(text))
        )

    if not chunks:
        raise ValueError("В папке knowledge_base нет непустых текстовых фрагментов")

    total_chunks = len(chunks)
    for start in range(0, total_chunks, EMBEDDING_BATCH_SIZE):
        batch = chunks[start : start + EMBEDDING_BATCH_SIZE]
        embeddings = get_embeddings([chunk for _, _, chunk in batch])

        if start == 0:
            ensure_collection(len(embeddings[0]))

        points = []
        for (file, index, chunk), embedding in zip(batch, embeddings):
            point_id = hashlib.md5(
                f"{file.name}-{index}".encode()
            ).hexdigest()
            points.append(
                PointStruct(
                    id=point_id,
                    vector=embedding,
                    payload={
                        "text": chunk,
                        "source": file.name,
                        "chunk_index": index,
                    },
                )
            )

        qdrant.upsert(collection_name=QDRANT_COLLECTION, points=points)
        processed = min(start + len(batch), total_chunks)
        print(f"Индексация: {processed}/{total_chunks} фрагментов", flush=True)

    return len(files)


def search_knowledge_base(query: str, top_k: int = 4):
    embedding = get_embedding(query)
    source = _matching_source(query)

    results = qdrant.query_points(
        collection_name=QDRANT_COLLECTION,
        query=embedding,
        limit=top_k,
        with_payload=True,
        query_filter=(
            Filter(
                must=[
                    FieldCondition(
                        key="source",
                        match=MatchValue(value=source),
                    )
                ]
            )
            if source
            else None
        ),
    )

    return [
        {
            "text": point.payload["text"],
            "source": point.payload["source"],
        }
        for point in results.points
    ]
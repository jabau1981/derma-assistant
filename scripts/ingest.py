from app_rag import ingest_documents


def main():
    count = ingest_documents()
    print(f"Загружено документов: {count}")


if __name__ == "__main__":
    main()

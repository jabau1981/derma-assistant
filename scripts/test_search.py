from app_rag import search_knowledge_base


def main():
    question = "Какие базовые рекомендации при атопическом дерматите?"
    results = search_knowledge_base(question)

    for result in results:
        print(result["source"])
        print(result["text"][:300])
        print("---")


if __name__ == "__main__":
    main()

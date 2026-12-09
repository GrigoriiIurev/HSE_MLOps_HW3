from hw3.agent.vector_store import MEMORY_COLLECTION, init_collection


def main():
    init_collection()
    init_collection(MEMORY_COLLECTION)
    print("Knowledge and memory collections initialized")


if __name__ == "__main__":
    main()

import json
from uuid import uuid4

import httpx

from hw3.config import settings


def main():
    users = {
        "alice": settings.token_alice,
        "anton": settings.token_anton,
        "olga": settings.token_olga,
        "boris": settings.token_boris,
    }

    print("NimbusDesk Support Agent")
    print("Users:", ", ".join(users))

    user = input("User: ").strip().lower()

    if user not in users:
        print("Unknown user")
        return

    headers = {
        "Authorization": f"Bearer {users[user]}"
    }

    with httpx.Client(
        base_url="http://localhost:8000",
        headers=headers,
        timeout=90,
    ) as client:
        response = client.post("/conversations")
        response.raise_for_status()

        cid = response.json()["conversation_id"]
        confirmation = None

        print("Conversation:", cid)
        print("Commands: /exit, /history, /confirm, /new")

        while True:
            query = input("\nYou: ").strip()

            if not query:
                continue

            if query == "/exit":
                break

            if query == "/new":
                response = client.post("/conversations")
                response.raise_for_status()
                cid = response.json()["conversation_id"]
                confirmation = None
                print("Conversation:", cid)
                continue

            if query == "/history":
                response = client.get(
                    f"/conversations/{cid}/history"
                )
                print(json.dumps(
                    response.json(),
                    ensure_ascii=False,
                    indent=2,
                ))
                continue

            if query == "/confirm":
                if confirmation is None:
                    print("No pending confirmation")
                    continue

                response = client.post(
                    f"/conversations/{cid}/confirm",
                    json={
                        "confirmation_id": confirmation[
                            "confirmation_id"
                        ],
                        "payload_hash": confirmation[
                            "payload_hash"
                        ],
                    },
                )

                print(response.json())

                if response.is_success:
                    confirmation = None

                continue

            event = None

            print("\nAgent: ", end="", flush=True)

            with client.stream(
                "POST",
                f"/conversations/{cid}/stream",
                headers={
                    "Idempotency-Key": uuid4().hex
                },
                json={"query": query},
            ) as response:
                response.raise_for_status()

                for line in response.iter_lines():
                    if line.startswith("event:"):
                        event = line[6:].strip()

                    elif line.startswith("data:"):
                        data = json.loads(line[5:].strip())

                        if event in {"delta", "message"}:
                            print(
                                data.get("content", ""),
                                end="",
                                flush=True,
                            )

                        elif event == "reset":
                            print("\n[Intermediate answer reset]")

                        elif event == "confirmation":
                            confirmation = data
                            print("\nUse /confirm to create ticket")

                        elif event == "error":
                            print("\nError:", data)

                        elif event == "done":
                            print(
                                "\nStatus:",
                                data.get("status"),
                            )

                            print(
                                "Trace:",
                                data.get("trace_id"),
                            )


if __name__ == "__main__":
    main()
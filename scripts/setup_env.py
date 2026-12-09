import secrets
from pathlib import Path


def main():
    path = Path(".env")

    if path.exists():
        path.chmod(0o600)
        print(".env already exists")
        return

    source = Path(".env.example").read_text()

    for name in [
        "TOKEN_ALICE",
        "TOKEN_ANTON",
        "TOKEN_OLGA",
        "TOKEN_BORIS",
        "SERVICE_INTERNAL_KEY",
    ]:
        source = source.replace(
            f"{name}=\n",
            f"{name}={secrets.token_hex(32)}\n",
        )

    path.write_text(source)
    path.chmod(0o600)

    print(".env created")
    print("Set DEEPSEEK_API_KEY in .env")


if __name__ == "__main__":
    main()

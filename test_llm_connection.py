
from app.llm.model_factory import (
    get_active_provider,
    get_chat_model
)


def main():
    try:
        provider = get_active_provider()

        print("=" * 40)
        print("ITAssist LLM Connection Test")
        print("=" * 40)

        print(f"Active Provider: {provider}")

        model = get_chat_model()

        print(f"Model Class: {type(model).__name__}")

        response = model.invoke(
            "Reply with exactly: CONNECTION SUCCESSFUL"
        )

        print(f"Response: {response.content}")
        print("Connection test completed.")

    except Exception as exc:
        print(f"Connection failed: {type(exc).__name__}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
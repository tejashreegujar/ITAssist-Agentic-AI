
from app.graph.decision import IntentDecision
from app.llm.model_factory import (
    get_active_provider,
    get_structured_model
)


def main():

    print(f"Active Provider: {get_active_provider()}")

    model = get_structured_model(IntentDecision)

    result = model.invoke(
        "Classify this IT support request: "
        "Please check ticket TKT48907D73."
    )

    print(result.model_dump_json(indent=4))

    assert result.intent == "ticket_lookup"
    assert result.ticket_id == "TKT48907D73"

    print("Structured output test PASSED")


if __name__ == "__main__":
    main()

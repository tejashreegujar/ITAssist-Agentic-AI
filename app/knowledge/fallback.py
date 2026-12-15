class KnowledgeFallbackService:

    @staticmethod
    def no_match() -> str:

        return (
            "I couldn't find a sufficiently relevant "
            "article in the IT support knowledge base.\n\n"
            "You can:\n"
            "1. Provide more details about the issue.\n"
            "2. Try describing the affected application "
            "or device.\n"
            "3. Request to create an IT support ticket "
            "if you need further assistance."
        )

    @staticmethod
    def retrieval_failed() -> str:

        return (
            "The IT support knowledge base is "
            "temporarily unavailable.\n\n"
            "Please try again later or contact "
            "IT support for further assistance."
        )
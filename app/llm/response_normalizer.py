
def normalize_response(content) -> str:
    """
    Convert provider-specific LLM responses
    into a consistent plain-text response.
    """

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text_parts = []

        for item in content:

            if isinstance(item, str):
                text_parts.append(item)

            elif isinstance(item, dict):
                if item.get("type") == "text":
                    text = item.get("text")

                    if isinstance(text, str):
                        text_parts.append(text)

        return "\n".join(text_parts).strip()

    return ""
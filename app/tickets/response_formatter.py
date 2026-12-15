from langchain_core.messages import AIMessage

from app.graph.state import empty_grounding_state


class TicketResponseFormatter:

    @staticmethod
    def _format_ticket(ticket):

        return "\n".join([
            f"Ticket ID: {ticket.get('ticket_id', 'Unknown')}",
            f"Issue: {ticket.get('issue', 'Not available')}",
            f"Category: {ticket.get('category', 'General')}",
            f"Priority: {ticket.get('priority', 'Unknown')}",
            f"Status: {ticket.get('status', 'Unknown')}"
        ])

    def execute(self, state):

        tool_result = state.get("tool_result") or {}

        operation = tool_result.get("tool")

        results = tool_result.get("results") or {}

        metadata = tool_result.get("metadata") or {}

        error = state.get("error")

        error_code = state.get("error_code")

        if error or results.get("success") is not True:

            response = (
                results.get("message")
                or "Unable to complete the ticket operation."
            )

            error = error or "Ticket operation failed."

            error_code = (
                error_code or "TICKET_OPERATION_FAILED"
            )

        elif operation == "ticket_creation":

            ticket = results.get("ticket") or {}

            if (
                results.get("created") is True
                and ticket.get("ticket_id")
            ):

                response = (
                    "Your support ticket has been "
                    "created successfully.\n\n"
                    + self._format_ticket(ticket)
                )

            elif (
                metadata.get("duplicate_detected") is True
                and ticket.get("ticket_id")
            ):

                response = (
                    "A matching unresolved ticket "
                    "already exists.\n"
                    "Duplicate ticket creation was prevented.\n\n"
                    + self._format_ticket(ticket)
                )

            else:

                response = (
                    "The ticket creation result could "
                    "not be verified."
                )

                error = "Invalid ticket creation result."

                error_code = "INVALID_TICKET_RESULT"

        elif operation == "ticket_lookup":

            ticket = results.get("ticket")

            tickets = results.get("tickets")

            if isinstance(ticket, dict):

                response = (
                    "Here are your ticket details:\n\n"
                    + self._format_ticket(ticket)
                )

            elif isinstance(tickets, list):

                if not tickets:

                    response = (
                        "No support tickets were found "
                        "for this employee."
                    )

                else:

                    response = (
                        f"Found {len(tickets)} support ticket(s).\n\n"
                        + "\n\n".join(
                            self._format_ticket(item)
                            for item in tickets
                        )
                    )

            else:

                response = "Invalid ticket lookup result."

                error = response

                error_code = "INVALID_TICKET_RESULT"

        else:

            response = "Unsupported ticket operation."

            error = response

            error_code = "UNSUPPORTED_TICKET_OPERATION"

        return {
            **empty_grounding_state(),
            "final_response": response,
            "error": error,
            "error_code": error_code,
            "messages": [
                AIMessage(content=response)
            ]
        }
import re

from app.tickets.contracts import (
    TicketCategory,
    TicketPriority,
    TicketClassification
)


class TicketClassifier:

    CATEGORY_RULES = {

        TicketCategory.SECURITY: (
            "malware",
            "ransomware",
            "phishing",
            "security breach",
            "unauthorized access",
            "compromised account"
        ),

        TicketCategory.VPN: (
            "vpn",
            "remote access",
            "vpn connection"
        ),

        TicketCategory.EMAIL: (
            "email",
            "outlook",
            "mailbox",
            "exchange"
        ),

        TicketCategory.HARDWARE: (
            "laptop",
            "keyboard",
            "monitor",
            "printer",
            "battery",
            "mouse"
        ),

        TicketCategory.NETWORK: (
            "wifi",
            "wi-fi",
            "network",
            "internet",
            "ethernet"
        ),

        TicketCategory.ACCESS: (
            "password",
            "login",
            "account locked",
            "permission",
            "access denied"
        ),

        TicketCategory.SOFTWARE: (
            "software",
            "application",
            "installation",
            "license",
            "app crash"
        )
    }

    CRITICAL_TERMS = (
        "production down",
        "security breach",
        "ransomware",
        "data loss",
        "all users affected",
        "company wide outage",

        # Additional critical impact phrases
        "production server failure",
        "production server down",
        "production database outage",
        "production sql database outage",
        "production system outage",
        "affecting all employees",
        "affecting all users",
        "all employees affected",
        "business operations are completely blocked",
        "business operations halted",
        "company-wide outage",
        "organization-wide outage"
    )

    HIGH_TERMS = (
        "unable to work",
        "cannot work",
        "urgent",
        "blocked",
        "connection failure",
        "system unavailable",
        "compromised account",
        "malware",
        "phishing"
    )

    LOW_TERMS = (
        "how to",
        "general question",
        "information request",
        "minor issue",
        "cosmetic"
    )

    @staticmethod
    def _normalize(value: str) -> str:

        return " ".join(
            value.casefold().split()
        )

    @staticmethod
    def _matches(text: str, phrase: str) -> bool:

        pattern = (
            r"(?<!\w)"
            + re.escape(phrase)
            + r"(?!\w)"
        )

        return bool(
            re.search(pattern, text)
        )

    def classify(
        self,
        issue: str
    ) -> TicketClassification:

        if not isinstance(issue, str) or not issue.strip():

            raise ValueError(
                "Ticket issue is required."
            )

        text = self._normalize(issue)

        category = TicketCategory.GENERAL

        matched_terms = []

        best_score = 0

        for candidate, keywords in self.CATEGORY_RULES.items():

            matches = [
                keyword
                for keyword in keywords
                if self._matches(text, keyword)
            ]

            if len(matches) > best_score:

                best_score = len(matches)

                category = candidate

                matched_terms = matches

            # Security takes precedence.
            if (
                candidate == TicketCategory.SECURITY
                and matches
            ):
                category = candidate
                matched_terms = matches
                best_score = len(matches)
                break

        priority = TicketPriority.MEDIUM

        priority_reason = "Default priority"

        if any(
            self._matches(text, term)
            for term in self.CRITICAL_TERMS
        ):

            priority = TicketPriority.CRITICAL

            priority_reason = "Critical impact detected"

        elif any(
            self._matches(text, term)
            for term in self.HIGH_TERMS
        ):

            priority = TicketPriority.HIGH

            priority_reason = "High impact detected"

        elif any(
            self._matches(text, term)
            for term in self.LOW_TERMS
        ):

            priority = TicketPriority.LOW

            priority_reason = "Low impact request"

        confidence = (
            min(0.95, 0.65 + best_score * 0.1)
            if best_score
            else 0.40
        )

        return TicketClassification(

            category=category,

            priority=priority,

            confidence=confidence,

            reason=(
                f"Matched terms: "
                f"{', '.join(matched_terms) or 'None'}. "
                f"{priority_reason}."
            ),

            classification_method="rule_based"
        )
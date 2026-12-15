from app.approvals.contracts import (
    ApprovalDecision,
    ApprovalPolicyContext,
    ApprovalPolicyResult,
    ApprovalReason,
    ApprovalType
)


class ApprovalPolicy:

    VERSION = "1.0.0"

    VALID_MATCH_TYPES = frozenset({
        "none",
        "exact",
        "similarity"
    })

    # ==========================================
    # INVALID CONTEXT
    # ==========================================

    def _block_invalid_context(
        self,
        context: ApprovalPolicyContext
    ) -> ApprovalPolicyResult:

        return ApprovalPolicyResult(
            decision=ApprovalDecision.BLOCK,

            reason=(
                ApprovalReason.INVALID_DUPLICATE_CONTEXT
            ),

            message=(
                "Duplicate detection information is "
                "inconsistent. Ticket creation blocked."
            ),

            approval_required=False,

            existing_ticket_id=(
                context.existing_ticket_id
            ),

            similarity_score=(
                context.similarity_score
            ),

            policy_version=self.VERSION
        )

    # ==========================================
    # EVALUATE APPROVAL POLICY
    # ==========================================

    def evaluate(
        self,
        context: ApprovalPolicyContext
    ) -> ApprovalPolicyResult:

        if not isinstance(
            context,
            ApprovalPolicyContext
        ):

            raise TypeError(
                "ApprovalPolicyContext is required."
            )

        # ======================================
        # RULE AP004: Unknown match type
        # ======================================

        if (
            context.match_type
            not in self.VALID_MATCH_TYPES
        ):

            return self._block_invalid_context(
                context
            )

        # ======================================
        # RULE AP001: No duplicate
        # ======================================

        if not context.duplicate_detected:

            if (
                context.match_type != "none"
                or context.existing_ticket_id
                or context.similarity_score != 0.0
            ):

                return self._block_invalid_context(
                    context
                )

            return ApprovalPolicyResult(
                decision=ApprovalDecision.ALLOW,

                reason=ApprovalReason.NO_DUPLICATE,

                message=(
                    "No unresolved duplicate was "
                    "detected. Ticket creation allowed."
                ),

                approval_required=False,

                policy_version=self.VERSION
            )

        # ======================================
        # Validate duplicate context
        # ======================================

        if (
            not context.existing_ticket_id
            or context.match_type == "none"
        ):

            return self._block_invalid_context(
                context
            )

        # ======================================
        # RULE AP002: Exact duplicate
        # ======================================

        if context.match_type == "exact":

            if context.similarity_score != 1.0:

                return self._block_invalid_context(
                    context
                )

            return ApprovalPolicyResult(
                decision=ApprovalDecision.BLOCK,

                reason=ApprovalReason.EXACT_DUPLICATE,

                message=(
                    "An exact unresolved duplicate "
                    "already exists. New ticket "
                    "creation is not allowed."
                ),

                approval_required=False,

                existing_ticket_id=(
                    context.existing_ticket_id
                ),

                similarity_score=(
                    context.similarity_score
                ),

                policy_version=self.VERSION
            )

        # ======================================
        # RULE AP003: Similarity duplicate
        # ======================================

        if context.match_type == "similarity":

            if context.similarity_score <= 0.0:

                return self._block_invalid_context(
                    context
                )

            return ApprovalPolicyResult(
                decision=(
                    ApprovalDecision.REQUIRE_APPROVAL
                ),

                reason=(
                    ApprovalReason.SIMILARITY_DUPLICATE
                ),

                message=(
                    "A potentially matching unresolved "
                    "ticket exists. Human approval "
                    "is required before creating "
                    "a new ticket."
                ),

                approval_required=True,

                approval_type=(
                    ApprovalType.SIMILARITY_DUPLICATE
                ),

                existing_ticket_id=(
                    context.existing_ticket_id
                ),

                similarity_score=(
                    context.similarity_score
                ),

                policy_version=self.VERSION
            )

        # ======================================
        # DEFAULT: Fail closed
        # ======================================

        return self._block_invalid_context(
            context
        )
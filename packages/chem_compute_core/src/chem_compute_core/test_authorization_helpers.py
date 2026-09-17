"""Test helpers for authorization validation.

This module provides utilities for creating test authorization tickets
without requiring a full authorization infrastructure.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    SideEffectLevel,
)
from chem_compute_core.contracts import DomainRef


def create_test_authorization_ticket(
    *,
    authorization_id: str = "test.auth.ticket.001",
    approval_decision_ref: str = "test.approval.001",
    side_effect_level: SideEffectLevel = SideEffectLevel.P5,
    allowed_actions: tuple[str, ...] | list[str] = ("queue.enqueue", "runner.dispatch"),
    allowed_commands: tuple[str, ...] | list[str] = ("vasp", "gaussian", "md"),
    target_environment: str = "development",
    expires_at: datetime | None = None,
) -> AuthorizationTicketModel:
    """Create a test authorization ticket for use in tests.
    
    Args:
        authorization_id: Unique authorization ticket ID
        approval_decision_ref: Reference to approval decision
        side_effect_level: Side effect level (P1-P5)
        allowed_actions: Allowed actions
        allowed_commands: Allowed commands (required for P4+)
        target_environment: Target environment
        expires_at: Expiration timestamp (defaults to 1 day from now)
        
    Returns:
        Test authorization ticket
        
    Example:
        >>> ticket = create_test_authorization_ticket(
        ...     authorization_id="test.auth.001",
        ...     side_effect_level=SideEffectLevel.P4,
        ... )
        >>> # Use ticket in authorization validation
    """
    if expires_at is None:
        # Default to 1 day from now
        expires_at = datetime.now(UTC).replace(microsecond=0) + timedelta(days=1)
    
    return AuthorizationTicketModel(
        authorization_ticket_id=authorization_id,
        approval_decision_ref=approval_decision_ref,
        side_effect_level=side_effect_level,
        allowed_actions=list(allowed_actions),
        allowed_commands=list(allowed_commands),
        target_environment=target_environment,
        expires_at=expires_at,
    )


class InMemoryAuthorizationTicketStore:
    """Simple in-memory authorization ticket store for testing.
    
    This store provides a minimal ticket lookup mechanism for tests
    without requiring a full persistent authorization infrastructure.
    """
    
    def __init__(self) -> None:
        self._tickets: dict[str, AuthorizationTicketModel] = {}
    
    def store_ticket(self, ticket: AuthorizationTicketModel) -> None:
        """Store a ticket by its authorization_ticket_id.
        
        Args:
            ticket: Authorization ticket to store
        """
        self._tickets[ticket.authorization_ticket_id] = ticket
    
    def get_ticket(self, ticket_id: str) -> AuthorizationTicketModel | None:
        """Retrieve a ticket by ID.
        
        Args:
            ticket_id: Authorization ticket ID
            
        Returns:
            Authorization ticket if found, None otherwise
        """
        return self._tickets.get(ticket_id)
    
    def resolve_from_domain_ref(
        self,
        domain_ref: DomainRef,
    ) -> AuthorizationTicketModel | None:
        """Resolve a DomainRef to an authorization ticket.
        
        Args:
            domain_ref: Domain reference with ref_type="authorization"
            
        Returns:
            Authorization ticket if found, None otherwise
        """
        if domain_ref.ref_type != "authorization":
            return None
        return self.get_ticket(domain_ref.ref_id)
    
    def clear(self) -> None:
        """Clear all stored tickets."""
        self._tickets.clear()


# Global test ticket store for convenience
_TEST_TICKET_STORE = InMemoryAuthorizationTicketStore()


def get_test_ticket_store() -> InMemoryAuthorizationTicketStore:
    """Get the global test ticket store.
    
    Returns:
        Global in-memory ticket store
    """
    return _TEST_TICKET_STORE


def setup_test_authorization(
    authorization_id: str = "test.auth.default",
    side_effect_level: SideEffectLevel = SideEffectLevel.P5,
) -> AuthorizationTicketModel:
    """Set up a test authorization ticket in the global store.
    
    Convenience function that creates a ticket and stores it in the
    global test ticket store.
    
    Args:
        authorization_id: Authorization ticket ID
        side_effect_level: Side effect level
        
    Returns:
        Created authorization ticket
        
    Example:
        >>> ticket = setup_test_authorization("test.auth.001")
        >>> # Now tests can use DomainRef with ref_id="test.auth.001"
    """
    ticket = create_test_authorization_ticket(
        authorization_id=authorization_id,
        side_effect_level=side_effect_level,
    )
    _TEST_TICKET_STORE.store_ticket(ticket)
    return ticket

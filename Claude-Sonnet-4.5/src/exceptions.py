"""Custom exceptions for routing service v2"""
from typing import Optional


class RoutingServiceError(Exception):
    """Base exception for routing service"""
    def __init__(self, message: str, code: str = "INTERNAL_ERROR", details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


class ValidationError(RoutingServiceError):
    """Input validation error"""
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message, code="VALIDATION_ERROR", details=details)


class GraphLoadError(RoutingServiceError):
    """Graph loading error"""
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message, code="GRAPH_LOAD_ERROR", details=details)


class NegativeCycleError(RoutingServiceError):
    """Negative cycle detected in graph"""
    def __init__(self, message: str, cycle_nodes: Optional[list] = None, cycle_cost: Optional[float] = None):
        details = {}
        if cycle_nodes:
            details["cycle_nodes"] = cycle_nodes
        if cycle_cost is not None:
            details["cycle_cost"] = cycle_cost
        super().__init__(message, code="NEGATIVE_CYCLE_DETECTED", details=details)


class NoPathFoundError(RoutingServiceError):
    """No path exists between source and destination"""
    def __init__(self, message: str, source: Optional[str] = None, destination: Optional[str] = None):
        details = {}
        if source:
            details["source"] = source
        if destination:
            details["destination"] = destination
        super().__init__(message, code="NO_PATH_FOUND", details=details)


class ComputationTimeoutError(RoutingServiceError):
    """Computation exceeded timeout"""
    def __init__(self, message: str, timeout_ms: Optional[int] = None):
        details = {}
        if timeout_ms:
            details["timeout_ms"] = timeout_ms
        super().__init__(message, code="COMPUTATION_TIMEOUT", details=details)


class CircuitBreakerOpenError(RoutingServiceError):
    """Circuit breaker is open, failing fast"""
    def __init__(self, message: str = "Circuit breaker is open"):
        super().__init__(message, code="CIRCUIT_BREAKER_OPEN")

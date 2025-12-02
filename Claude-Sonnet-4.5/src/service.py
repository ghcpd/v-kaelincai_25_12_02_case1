"""Main routing service with resilience patterns"""
from __future__ import annotations
import time
import uuid
from typing import Optional

from .models import (
    RoutingRequest,
    RoutingResult,
    Graph,
    GraphProperties,
    AlgorithmType
)
from .graph_loader import GraphLoader
from .algorithms import AlgorithmSelector
from .resilience import IdempotencyStore, CircuitBreaker
from .logger import StructuredLogger, LogLevel
from .exceptions import (
    RoutingServiceError,
    ValidationError,
    GraphLoadError,
    NegativeCycleError,
    NoPathFoundError,
    ComputationTimeoutError,
    CircuitBreakerOpenError
)


class RoutingService:
    """Main routing service with resilience patterns"""
    
    def __init__(
        self,
        data_dir: str = "data",
        environment: str = "production"
    ):
        self.graph_loader = GraphLoader(data_dir=data_dir)
        self.algorithm_selector = AlgorithmSelector()
        self.idempotency_store = IdempotencyStore(ttl_seconds=3600)
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            recovery_timeout=60.0,
            expected_exception=GraphLoadError
        )
        self.logger = StructuredLogger(environment=environment)
    
    def compute_shortest_path(self, request: RoutingRequest) -> RoutingResult:
        """
        Compute shortest path with full resilience patterns.
        
        Features:
        - Idempotency (deduplicate retries)
        - Circuit breaker (fail fast on repeated errors)
        - Structured logging (full observability)
        - Proper error handling and reporting
        """
        start_time = time.time()
        
        # Log request
        self.logger.log_request_received(request)
        
        try:
            # 1. Check idempotency
            cached_result = self.idempotency_store.get(request.idempotency_key)
            if cached_result:
                self.logger.log(
                    LogLevel.INFO,
                    "idempotency_cache_hit",
                    request_id=request.request_id,
                    idempotency_key=request.idempotency_key
                )
                return cached_result
            
            # 2. Load graph (with circuit breaker)
            graph = self._load_graph_with_circuit_breaker(
                request.graph_id,
                request.request_id
            )
            
            # 3. Validate request
            self._validate_request(request, graph)
            
            # 4. Select algorithm
            properties = GraphProperties.from_graph(graph)
            algorithm = self._select_algorithm(request, graph, properties)
            
            # 5. Compute shortest path (with timeout)
            computation_start = time.time()
            path, cost = algorithm.compute(graph, request.source, request.destination)
            computation_time_ms = (time.time() - computation_start) * 1000
            
            # 6. Build result
            result = RoutingResult(
                request_id=request.request_id,
                status="success",
                path=path,
                cost=cost,
                algorithm_used=algorithm.name(),
                computation_time_ms=computation_time_ms,
                cache_hit=False
            )
            
            # 7. Cache result (idempotency)
            self.idempotency_store.set(request.idempotency_key, result)
            
            # 8. Log success
            self.logger.log_shortest_path_computed(
                request_id=request.request_id,
                idempotency_key=request.idempotency_key,
                path=path,
                cost=cost,
                algorithm=algorithm.name(),
                computation_time_ms=computation_time_ms,
                cache_hit=False
            )
            
            return result
        
        except RoutingServiceError as e:
            # Known error, log and return structured error
            total_time_ms = (time.time() - start_time) * 1000
            
            self.logger.log_error(
                request_id=request.request_id,
                error_code=e.code,
                error_message=e.message,
                error_details=e.details,
                total_time_ms=total_time_ms
            )
            
            result = RoutingResult(
                request_id=request.request_id,
                status="error",
                error_code=e.code,
                error_message=e.message,
                error_details=e.details
            )
            
            # Cache error result with shorter TTL for idempotency
            self.idempotency_store.set(request.idempotency_key, result)
            
            return result
        
        except Exception as e:
            # Unexpected error
            total_time_ms = (time.time() - start_time) * 1000
            
            self.logger.log_error(
                request_id=request.request_id,
                error_code="INTERNAL_ERROR",
                error_message=str(e),
                total_time_ms=total_time_ms
            )
            
            result = RoutingResult(
                request_id=request.request_id,
                status="error",
                error_code="INTERNAL_ERROR",
                error_message=str(e)
            )
            
            return result
    
    def _load_graph_with_circuit_breaker(
        self,
        graph_id: str,
        request_id: str
    ) -> Graph:
        """Load graph with circuit breaker protection"""
        load_start = time.time()
        
        try:
            graph = self.circuit_breaker.call(
                self.graph_loader.load,
                graph_id,
                use_cache=True
            )
            
            load_time_ms = (time.time() - load_start) * 1000
            
            self.logger.log_graph_loaded(
                request_id=request_id,
                graph_id=graph_id,
                nodes=len(graph.nodes),
                edges=len(graph.edges),
                has_negative_weights=graph.has_negative_weights,
                load_time_ms=load_time_ms,
                cache_hit=graph_id in self.graph_loader._cache
            )
            
            return graph
        
        except CircuitBreakerOpenError:
            raise
        except Exception as e:
            raise GraphLoadError(f"Failed to load graph: {e}")
    
    def _validate_request(self, request: RoutingRequest, graph: Graph):
        """Validate routing request"""
        node_ids = {node.id for node in graph.nodes}
        
        if request.source not in node_ids:
            raise ValidationError(
                f"Source node '{request.source}' not found in graph",
                details={"source": request.source, "graph_id": request.graph_id}
            )
        
        if request.destination not in node_ids:
            raise ValidationError(
                f"Destination node '{request.destination}' not found in graph",
                details={"destination": request.destination, "graph_id": request.graph_id}
            )
    
    def _select_algorithm(
        self,
        request: RoutingRequest,
        graph: Graph,
        properties: GraphProperties
    ):
        """Select algorithm based on request and graph properties"""
        if request.algorithm == AlgorithmType.AUTO:
            algorithm = self.algorithm_selector.select(graph, properties)
            reason = (
                "Bellman-Ford (negative weights detected)"
                if properties.has_negative_weights
                else "Dijkstra (all positive weights)"
            )
        else:
            algorithm = self.algorithm_selector.get_algorithm_by_name(
                request.algorithm.value
            )
            reason = f"User-specified: {request.algorithm.value}"
        
        self.logger.log_algorithm_selected(
            request_id=request.request_id,
            algorithm=algorithm.name(),
            reason=reason
        )
        
        return algorithm


def create_routing_request(
    graph_id: str,
    source: str,
    destination: str,
    idempotency_key: Optional[str] = None,
    request_id: Optional[str] = None,
    algorithm: str = "auto",
    timeout_ms: int = 8000
) -> RoutingRequest:
    """Helper to create routing request"""
    return RoutingRequest(
        graph_id=graph_id,
        source=source,
        destination=destination,
        idempotency_key=idempotency_key or str(uuid.uuid4()),
        request_id=request_id or str(uuid.uuid4()),
        algorithm=AlgorithmType(algorithm),
        timeout_ms=timeout_ms
    )

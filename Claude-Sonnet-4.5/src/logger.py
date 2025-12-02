"""Structured logging for routing service v2"""
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from enum import Enum

from .models import RequestState, RoutingRequest, RoutingResult


class LogLevel(Enum):
    """Log levels"""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARN = "WARN"
    ERROR = "ERROR"


class StructuredLogger:
    """JSON structured logger with sensitive field masking"""
    
    def __init__(
        self,
        service_name: str = "routing-service-v2",
        version: str = "2.0.0",
        environment: str = "production"
    ):
        self.service_name = service_name
        self.version = version
        self.environment = environment
        
        # Configure Python logger
        self.logger = logging.getLogger(service_name)
        self.logger.setLevel(logging.INFO)
        
        # JSON formatter
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter('%(message)s'))
        self.logger.addHandler(handler)
    
    def log(
        self,
        level: LogLevel,
        event: str,
        request_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        **extra_fields
    ):
        """Log structured event"""
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": level.value,
            "service": self.service_name,
            "version": self.version,
            "environment": self.environment,
            "event": event,
        }
        
        if request_id:
            log_entry["request_id"] = request_id
        if idempotency_key:
            log_entry["idempotency_key"] = idempotency_key
        
        # Add extra fields (mask sensitive data)
        for key, value in extra_fields.items():
            if key in ["coordinates", "customer_id", "user_id"]:
                log_entry[key] = "***"  # Masked
            else:
                log_entry[key] = value
        
        # Log as JSON
        log_message = json.dumps(log_entry)
        
        if level == LogLevel.ERROR:
            self.logger.error(log_message)
        elif level == LogLevel.WARN:
            self.logger.warning(log_message)
        elif level == LogLevel.DEBUG:
            self.logger.debug(log_message)
        else:
            self.logger.info(log_message)
    
    def log_request_received(self, request: RoutingRequest):
        """Log incoming request"""
        self.log(
            LogLevel.INFO,
            "request_received",
            request_id=request.request_id,
            idempotency_key=request.idempotency_key,
            state=RequestState.INIT.value,
            graph_id=request.graph_id,
            source=request.source,
            destination=request.destination,
            algorithm=request.algorithm.value
        )
    
    def log_graph_loaded(
        self,
        request_id: str,
        graph_id: str,
        nodes: int,
        edges: int,
        has_negative_weights: bool,
        load_time_ms: float,
        cache_hit: bool
    ):
        """Log graph loading"""
        self.log(
            LogLevel.INFO,
            "graph_loaded",
            request_id=request_id,
            state=RequestState.VALIDATING.value,
            graph_id=graph_id,
            graph_properties={
                "nodes": nodes,
                "edges": edges,
                "has_negative_weights": has_negative_weights
            },
            load_time_ms=load_time_ms,
            cache_hit=cache_hit
        )
    
    def log_algorithm_selected(
        self,
        request_id: str,
        algorithm: str,
        reason: str
    ):
        """Log algorithm selection"""
        self.log(
            LogLevel.INFO,
            "algorithm_selected",
            request_id=request_id,
            algorithm=algorithm,
            reason=reason
        )
    
    def log_shortest_path_computed(
        self,
        request_id: str,
        idempotency_key: str,
        path: list,
        cost: float,
        algorithm: str,
        computation_time_ms: float,
        cache_hit: bool
    ):
        """Log successful computation"""
        self.log(
            LogLevel.INFO,
            "shortest_path_computed",
            request_id=request_id,
            idempotency_key=idempotency_key,
            state=RequestState.SUCCESS.value,
            result={
                "path": path,
                "path_length": len(path),
                "cost": cost
            },
            algorithm=algorithm,
            computation_time_ms=computation_time_ms,
            cache_hit=cache_hit
        )
    
    def log_error(
        self,
        request_id: str,
        error_code: str,
        error_message: str,
        **extra
    ):
        """Log error"""
        self.log(
            LogLevel.ERROR,
            "error_occurred",
            request_id=request_id,
            state=RequestState.FAILED.value,
            error={
                "code": error_code,
                "message": error_message
            },
            **extra
        )

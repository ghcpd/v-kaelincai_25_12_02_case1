"""
Mock /api/v2 REST API Server for Logistics Routing Service

Simulates the production routing API for:
  - Integration testing without full deployment
  - Load testing
  - Development/debugging

Endpoints:
  POST /api/v2/routes         - Compute route
  GET /api/v2/routes/{id}     - Retrieve cached route
  GET /api/v2/health          - Health check
"""

import json
import sys
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import threading
import time

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from v2.routing_service import (
    RoutingService, RouteRequest, Edge, RouteResponse, ErrorResponse
)


class RoutingAPIHandler(BaseHTTPRequestHandler):
    """HTTP request handler for routing API."""

    # Class-level routing service (shared across requests)
    service = RoutingService(cache_size=1000)

    def do_POST(self):
        """Handle POST requests."""
        if self.path == "/api/v2/routes":
            self._handle_route_request()
        else:
            self._error_response(404, "endpoint_not_found", "Endpoint not found")

    def do_GET(self):
        """Handle GET requests."""
        parsed_url = urlparse(self.path)

        if parsed_url.path == "/api/v2/health":
            self._health_check()
        elif parsed_url.path.startswith("/api/v2/routes/"):
            self._get_cached_route(parsed_url.path)
        else:
            self._error_response(404, "endpoint_not_found", "Endpoint not found")

    def _handle_route_request(self):
        """Process POST /api/v2/routes."""
        try:
            # Read request body
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            payload = json.loads(body)

            # Parse request
            edges = [
                Edge(e["source"], e["target"], e["weight"])
                for e in payload.get("edges", [])
            ]
            start = payload.get("start")
            goal = payload.get("goal")
            algorithm = payload.get("algorithm", "auto")
            timeout_ms = payload.get("timeout_ms", 5000)
            idempotency_key = payload.get("idempotency_key")

            request = RouteRequest(
                edges=edges,
                start=start,
                goal=goal,
                algorithm=algorithm,
                timeout_ms=timeout_ms,
                idempotency_key=idempotency_key
            )

            # Process route
            response, error_code = self.service.route(request)

            if error_code is None:
                # Success
                self._json_response(200, response.to_dict())
            else:
                # Error
                status_code = int(error_code)
                self._json_response(status_code, response.to_dict())

        except json.JSONDecodeError:
            self._error_response(400, "invalid_json", "Request body is not valid JSON")
        except Exception as e:
            self._error_response(500, "internal_error", str(e))

    def _get_cached_route(self, path):
        """Process GET /api/v2/routes/{request_id}."""
        # Not fully implemented; just return placeholder
        request_id = path.split("/")[-1]
        self._json_response(200, {
            "request_id": request_id,
            "status": "not_found",
            "message": "Caching of route results not yet implemented"
        })

    def _health_check(self):
        """Process GET /api/v2/health."""
        self._json_response(200, {
            "status": "healthy",
            "version": "2.0.0",
            "timestamp": time.time()
        })

    def _json_response(self, status_code, body):
        """Send JSON response."""
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode("utf-8"))

    def _error_response(self, status_code, error, message):
        """Send error response."""
        self._json_response(status_code, {
            "error": error,
            "details": {"message": message},
            "timestamp": time.time()
        })

    def log_message(self, format, *args):
        """Suppress default logging; use print instead."""
        print(f"[{self.client_address[0]}] {format % args}", file=sys.stderr)


def run_server(host: str = "localhost", port: int = 8081, duration_sec: int = None):
    """
    Start the mock API server.

    Args:
      host: Bind address (default: localhost)
      port: Bind port (default: 8081)
      duration_sec: Stop after N seconds (None = run forever)
    """
    server_address = (host, port)
    httpd = HTTPServer(server_address, RoutingAPIHandler)

    print(f"Mock Routing API Server started on http://{host}:{port}")
    print(f"Endpoints:")
    print(f"  POST http://{host}:{port}/api/v2/routes")
    print(f"  GET  http://{host}:{port}/api/v2/health")

    if duration_sec:
        def shutdown_after_delay():
            time.sleep(duration_sec)
            print(f"\nShutting down after {duration_sec} seconds...")
            httpd.shutdown()

        thread = threading.Thread(target=shutdown_after_delay, daemon=True)
        thread.start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutdown requested by user")
        httpd.shutdown()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Mock Routing API Server")
    parser.add_argument("--host", default="localhost", help="Bind address")
    parser.add_argument("--port", type=int, default=8081, help="Bind port")
    parser.add_argument("--duration", type=int, help="Run for N seconds, then shutdown")
    args = parser.parse_args()

    run_server(host=args.host, port=args.port, duration_sec=args.duration)

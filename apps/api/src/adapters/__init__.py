"""Adapters Package.

Contains concrete physical infrastructure integrations mapping back to the domain abstractions.
Includes databases, vector stores, brokers, caches, and telemetry handlers.
"""

from src.adapters.runtime_ports import register_runtime_ports

register_runtime_ports()

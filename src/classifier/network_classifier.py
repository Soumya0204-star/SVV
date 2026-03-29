"""Classifier for network and connectivity failures."""

from src.classifier.base_classifier import BaseClassifier, compile_patterns


class NetworkClassifier(BaseClassifier):
    """Detect DNS and inter-service networking failures."""

    category = "network_error"
    pattern_map = {
        "dns_resolution_failures": compile_patterns(
            [
                r"temporary failure in name resolution",
                r"cannot resolve",
                r"name or service not known",
            ]
        ),
        "connection_refused": compile_patterns(
            [
                r"connection refused",
                r"ECONNREFUSED",
            ]
        ),
        "host_not_found": compile_patterns(
            [
                r"host not found",
                r"does not exist",
            ]
        ),
        "network_not_created": compile_patterns(
            [
                r"network not found",
                r"could not find network",
            ]
        ),
    }
    subtype_weights = {
        "dns_resolution_failures": 1.4,
        "connection_refused": 1.2,
        "host_not_found": 1.2,
        "network_not_created": 1.1,
    }
    negative_pattern_map = {
        "connection_refused": compile_patterns(
            [
                r"retrying connection refused",
            ]
        ),
    }

"""Explicit TEST provider admission and durable bounded call accounting."""

import os

# LiteLLM runs as an offline library: set before it is imported anywhere.
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

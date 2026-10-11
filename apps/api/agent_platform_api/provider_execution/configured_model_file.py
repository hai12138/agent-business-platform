from .configured_model import ModelExecutionPolicy
from .probe_confirmation import ConnectionProbePolicy
from .probe_policy_file import ConnectionProbePolicyReader


class ModelExecutionPolicyReader(ConnectionProbePolicyReader):
    policy_type: type[ConnectionProbePolicy] = ModelExecutionPolicy

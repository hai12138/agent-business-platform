from agent_platform_api.security_directory.projection import _known_fact_shapes


def test_directory_projection_accepts_the_current_fact_shapes() -> None:
    assert _known_fact_shapes()

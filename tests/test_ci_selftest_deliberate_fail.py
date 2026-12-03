def test_ci_selftest_deliberate_failure():
    assert 1 == 2, "deliberate failure: proves the CI gate is not vacuous (RELEASE-005 AC4)"
